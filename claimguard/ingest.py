
"""Download public data and normalize locally acquired CMS archives."""
import argparse
import csv
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import struct
import sys
from tempfile import SpooledTemporaryFile
from urllib.request import Request, urlopen
import zipfile
import zlib

import pandas as pd

from .model import CLAIM, CODE, MUE, PTP, bounds

CMS = "https://www.cms.gov"
NCCI = CMS + "/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/"
PTP_PAGE = NCCI + "medicare-ncci-procedure-procedure-ptp-edits"
MUE_PAGE = NCCI + "medicare-ncci-medically-unlikely-edits-mues"
MUE_ARCHIVE = NCCI + "medicare-ncci-medically-unlikely-edit-mue-archive"
SYNP = CMS + "/data-research/statistics-trends-and-reports/medicare-claims-synthetic-public-use-files/cms-2008-2010-data-entrepreneurs-synthetic-public-use-file-de-synpuf/de10-sample-1"
CARRIER = "https://downloads.cms.gov/files/DE1_0_2008_to_2010_Carrier_Claims_Sample_1A.zip"
RELEASES = {
    "2026Q4": ("v323r0", "medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0",
               "medicare-ncci-2026-q4-practitioner-services-mue-table", MUE_ARCHIVE, "2026-10-01"),
    "2027Q1": ("v330r0", "medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0",
               "medicare-ncci-q1-2027-practitioner-services-mue-table", MUE_PAGE, "2027-01-01_R1"),
}


# Published practitioner shard record totals from the CMS release index.
PTP_COUNTS = {"2026Q4": (675157, 674914, 675035, 612539),
              "2027Q1": (675047, 674880, 675176, 616753)}


def whole_number(value) -> int:
    result = int(value)
    if not isinstance(value, str) and (isinstance(value, bool) or value != result):
        raise ValueError(f"Expected an integer, found {value!r}")
    return result


def sha(path: Path, prefix_bytes=None) -> str:
    remaining = path.stat().st_size if prefix_bytes is None else prefix_bytes
    with path.open("rb") as file:
        result = hashlib.sha256()
        while remaining:
            chunk = file.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError("File changed or source prefix is incomplete")
            result.update(chunk)
            remaining -= len(chunk)
        return result.hexdigest()


def manifest_entry(path: Path, url: str, **details) -> dict:
    return {"filename": path.name, "url": url, "sha256": sha(path),
            "bytes": path.stat().st_size, **details}


def download(url: str, path: Path) -> None:
    if path.is_file():
        try:
            with zipfile.ZipFile(path):
                return
        except zipfile.BadZipFile:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".partial")
    try:
        with urlopen(Request(url, headers={"User-Agent": "ClaimGuardAI/1.0"}), timeout=90) as stream:
            with part.open("wb") as file:
                shutil.copyfileobj(stream, file, 1024 * 1024)
        with zipfile.ZipFile(part):
            pass
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def ptp_licenses(q: str) -> list[tuple[str, str]]:
    prefix = RELEASES[q][1]
    names = [f"{prefix}-f{i}.zip" for i in range(1, 5)]
    return [(name, f"{CMS}/license/ama?file=/files/zip/{name}") for name in names]


def public_urls(root: Path) -> list[tuple[str, Path]]:
    return [(f"{CMS}/files/zip/{release[2]}.zip", root / q / "mue.zip")
            for q, release in RELEASES.items()] + [(CARRIER, root / "synpuf" / CARRIER.rsplit("/", 1)[1])]


def table_rows(archive: zipfile.ZipFile, member: str):
    with archive.open(member) as binary:
        if member.lower().endswith(".xlsx"):
            from openpyxl import load_workbook

            with SpooledTemporaryFile(max_size=8 * 1024 * 1024) as workbook:
                # XLSX is a nested ZIP. Stage it once so workbook seeks avoid repeated outer decompression.
                shutil.copyfileobj(binary, workbook)
                workbook.seek(0)
                book = load_workbook(workbook, read_only=True, data_only=True)
                try:
                    for sheet in book.worksheets:
                        yield from sheet.values
                finally:
                    book.close()
        else:
            with io.TextIOWrapper(binary, encoding="utf-8-sig", errors="replace", newline="") as text:
                sample = text.read(8192).splitlines()
                delimiter = "\t" if member.lower().endswith(".txt") and any("\t" in line for line in sample) else ","
                text.seek(0)
                yield from csv.reader(text, delimiter=delimiter)


def code(value) -> str:
    # Excel may supply a numeric cell with a display format such as 00000.
    result = str(value).strip().upper()
    if isinstance(value, (int, float)) and float(value).is_integer() and 0 <= value <= 99999:
        result = f"{int(value):05d}"
    if not re.fullmatch(CODE, result):
        raise ValueError(f"Invalid procedure code {value!r}")
    return sys.intern(result)


def day(value, optional=False):
    if value is None or str(value).strip() in {"", "*", "0", "00000000", "N/A"}:
        if optional:
            return None
        raise ValueError("Missing effective date")
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return parse_date(str(value).strip())


@lru_cache(maxsize=8192)
def parse_date(value: str):
    for fmt in ("%Y%m%d", "%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid edit date {value!r}")


def rule_rows(path: Path, kind: str):
    with zipfile.ZipFile(path) as archive:
        files = [x for x in archive.namelist() if not x.endswith("/") and not x.startswith("__MACOSX/")]
        if kind == "PTP":
            # Each shard can contain alternate TXT/XLSX representations.
            pat = re.compile(r"\.(csv|txt|xlsx)$", re.I)
        else:
            pat = re.compile(r"\.(csv|xlsx)$", re.I)
        choices = [x for x in files if pat.search(x) and "readme" not in x.lower()]
        if not choices:
            raise ValueError(f"No supported {kind} table in {path.name}")
        suffixes = (".csv", ".txt", ".xlsx")
        suffix = next(s for s in suffixes if any(x.lower().endswith(s) for x in choices))
        for member in (x for x in choices if x.lower().endswith(suffix)):
            indices = None
            source = f"CMS practitioner {kind} / {member}"
            for number, row in enumerate(table_rows(archive, member), 1):
                if not row or (not row[0] and not any(row)):
                    continue
                try:
                    first = str(row[0]).strip().lower()
                    if indices is None or first.startswith(("column", "col ", "col1", "hcpcs")):
                        names = [re.sub(r"[^a-z0-9]", "", str(x).lower()) for x in row]
                        if kind == "PTP":
                            header = (
                                next((i for i, v in enumerate(names) if v.startswith(("column1", "columnone", "col1"))), None),
                                next((i for i, v in enumerate(names) if v.startswith(("column2", "columntwo", "col2"))), None),
                                next((i for i, v in enumerate(names) if "effectivedate" in v), None),
                                next((i for i, v in enumerate(names) if "deletiondate" in v), None),
                                next((i for i, v in enumerate(names) if "modifier" in v or v == "ccmi"), None),
                            )
                        else:
                            header = (
                                next((i for i, v in enumerate(names) if "hcpc" in v and "code" in v), None),
                                next((i for i, v in enumerate(names) if "muevalue" in v), None),
                                next((i for i, v in enumerate(names) if "adjudicationindicator" in v), None),
                            )
                        if None not in header:
                            indices = header
                            continue
                    if indices is None:
                        continue
                    values = [row[i] for i in indices]
                    if kind == "PTP":
                        one, two, effective, deleted, indicator = values
                        yield (code(one), code(two), day(effective), day(deleted, True), whole_number(indicator), source)
                    else:
                        proc, limit, mai = values
                        if isinstance(mai, str):
                            parsed_mai = re.fullmatch(r"([123])(?:\s+.+)?", mai.strip())
                            if not parsed_mai:
                                raise ValueError(f"Invalid MUE adjudication indicator {mai!r}")
                            mai = parsed_mai[1]
                        yield (code(proc), whole_number(limit), whole_number(mai), source)
                except (ValueError, IndexError, TypeError) as exc:
                    raise ValueError(f"{path.name}/{member}, row {number}: {exc}") from exc
            if indices is None:
                raise ValueError(f"Expected {kind} columns missing in {path.name}/{member}")


def collect_table(paths: list[Path], kind: str, reports=None) -> pd.DataFrame:
    schema = PTP if kind == "PTP" else MUE
    chunks = []
    for path in paths:
        buffer = []
        by_indicator = Counter()
        by_member = Counter()
        effective_min = effective_max = None
        deleted = 0
        for row in rule_rows(path, kind):
            buffer.append(row)
            if reports is not None:
                by_indicator[str(row[-2])] += 1
                by_member[row[-1]] += 1
                if kind == "PTP":
                    effective_min = min(effective_min or row[2], row[2])
                    effective_max = max(effective_max or row[2], row[2])
                    deleted += int(row[3] is not None)
            if len(buffer) == 100_000:
                chunks.append(pd.DataFrame(buffer, columns=schema))
                buffer.clear()
        if buffer:
            chunks.append(pd.DataFrame(buffer, columns=schema))
        if reports is not None:
            counts = {"source_rows": by_indicator.total(), "normalized_rows": by_indicator.total(),
                      "invalid_rows": 0, "by_indicator": dict(by_indicator), "by_member": dict(by_member)}
            if kind == "PTP":
                counts.update(effective_min=effective_min.isoformat() if effective_min else None,
                              effective_max=effective_max.isoformat() if effective_max else None,
                              rows_with_deletion_date=deleted)
            reports.append(counts)
    return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame(columns=schema)


def prepare_rules(q: str, raw: Path, out: Path, mue_only=False) -> Path:
    from .registry import Rules

    # Verify the known archive members before assigning a release label.
    version, _, mue_slug, source_page, mue_release = RELEASES[q]
    local = raw / q
    licenses = ptp_licenses(q)
    ptp_paths = [local / name for name, _ in licenses]
    mue = local / "mue.zip"
    missing = [p for p in [mue, *([] if mue_only else ptp_paths)] if not p.is_file()]
    if missing:
        raise ValueError("Missing CMS archives: " + ", ".join(str(p) for p in missing))
    with zipfile.ZipFile(mue) as archive:
        date_tag = bounds(q)[0].strftime("%m-%d-%Y") + ("_R1" if q == "2027Q1" else "")
        if not any(date_tag in x for x in archive.namelist()):
            raise ValueError(f"{mue} does not match the requested CMS release ({date_tag})")
    entries = [manifest_entry(mue, f"{CMS}/files/zip/{mue_slug}.zip",
                              table="MUE", release=mue_release, index=source_page)]
    if not mue_only:
        entries.extend(manifest_entry(p, url, table="PTP", release=version, index=PTP_PAGE)
                       for p, (_, url) in zip(ptp_paths, licenses, strict=True))
    metadata = {
        "quarter": q, "version": f"CMS {q} {mue_release}" + (" (MUE only)" if mue_only else f" / {version}"),
        "profile": "cms-mue" if mue_only else "cms", "files": entries,
        "transformations": ["Practitioner only", "Procedure codes preserved as strings",
                            "MUE MAI parsed from leading indicator", "PTP dates normalized",
                            "Descriptions and rationale omitted"],
    }
    reports = []
    limits = collect_table([mue], "MUE", reports)
    ptp = collect_table([] if mue_only else ptp_paths, "PTP", reports)
    for entry, report in zip(entries, reports, strict=True):
        entry["validation"] = report
    if not mue_only:
        for entry, expected in zip(entries[1:], PTP_COUNTS[q], strict=True):
            actual = entry["validation"]["source_rows"]
            entry["validation"]["cms_listed_rows"] = expected
            if actual != expected:
                raise ValueError(f"{entry['filename']}: expected {expected:,} published PTP rows, parsed {actual:,}")
    if limits.empty or (not mue_only and ptp.empty):
        raise ValueError("A required CMS table was empty")
    return Rules.create(metadata, ptp, limits).save(out)


@contextmanager
def carrier_input(source, prefix_bytes):
    if prefix_bytes is None:
        with zipfile.ZipFile(source) as archive:
            members = [m for m in archive.namelist() if m.lower().endswith(".csv")]
            if len(members) != 1:
                raise ValueError("Expected exactly one Carrier CSV")
            with io.TextIOWrapper(archive.open(members[0]), encoding="utf-8-sig", newline="") as text:
                yield members[0], text
        return
    if not 1000 <= prefix_bytes <= source.stat().st_size:
        raise ValueError("Use a contiguous downloaded prefix of at least 1000 bytes")
    with source.open("rb") as binary:
        fields = struct.unpack("<4s5H3I2H", binary.read(30))
        signature, _, flags, method, _, _, _, compressed, _, name_size, extra_size = fields
        member = binary.read(name_size).decode("ascii")
        binary.read(extra_size)
        if (signature != b"PK\x03\x04" or flags != 0 or method != 8 or
                member != "DE1_0_2008_to_2010_Carrier_Claims_Sample_1A.csv"):
            raise ValueError("The prefix is not the supported public Carrier 1A archive")
        take = min(compressed, prefix_bytes - binary.tell())

        def complete_lines():
            pending = b""
            inflater = zlib.decompressobj(-15)
            remaining = take
            while remaining:
                block = binary.read(min(remaining, 256 * 1024))
                if not block:
                    raise ValueError("Carrier prefix changed during preparation")
                remaining -= len(block)
                rows = (pending + inflater.decompress(block)).split(b"\n")
                pending = rows.pop()
                for row in rows:
                    yield row.decode("utf-8") + "\n"
        yield member, complete_lines()


def prepare_claims(source: Path, target: Path, quarters: list[str], max_claims: int | None, prefix_bytes=None) -> dict:
    """Stream carrier rows and rotate whole source calendar dates into selected quarters."""
    if not quarters or len(set(quarters)) != len(quarters) or (max_claims is not None and max_claims < 1):
        raise ValueError("Provide unique target quarters and a positive claim limit")
    intervals = [bounds(q) for q in quarters]
    target.parent.mkdir(parents=True, exist_ok=True)
    if prefix_bytes is None:
        metadata = manifest_entry(source, CARRIER, release="DE-SynPUF v1.0 Sample 1A")
    else:
        metadata = {"filename": source.name, "url": CARRIER, "release": "DE-SynPUF v1.0 Sample 1A",
                    "bytes": prefix_bytes, "sha256": sha(source, prefix_bytes),
                    "archive_status": "Contiguous public download prefix; ZIP CRC not verified"}
    counts = {"source_claims": 0, "lines": 0, "missing_code_or_date": 0, "invalid_code": 0,
              "proxy_provider_lines": 0, "synthetic_units_gt_one": 0}
    dated = {q: 0 for q in quarters}
    temp = target.with_suffix(".partial")
    columns = [*CLAIM, "original_date", "source_member", "source_slot", "units_imputed", "provider_proxy"]
    try:
        with carrier_input(source, prefix_bytes) as (member, file), temp.open(
            "w", encoding="utf-8", newline=""
        ) as output:
            reader = csv.DictReader(file)
            writer = csv.DictWriter(output, fieldnames=columns)
            writer.writeheader()
            if not {"DESYNPUF_ID", "CLM_ID", "CLM_FROM_DT", "HCPCS_CD_1"}.issubset(reader.fieldnames or []):
                raise ValueError("Required DE-SynPUF Carrier fields are missing")
            provider_slots = [k for k in (reader.fieldnames or []) if k.startswith("PRF_PHYSN_NPI_")]
            slots = sorted(int(key.removeprefix("HCPCS_CD_")) for key in reader.fieldnames
                if re.fullmatch(r"HCPCS_CD_\d+", key))
            for number, row in enumerate(reader, 1):
                if max_claims is not None and number > max_claims:
                    break
                counts["source_claims"] += 1
                original = day(row["CLM_FROM_DT"], optional=True)
                for slot in slots:
                    value = (row.get(f"HCPCS_CD_{slot}") or "").strip().upper()
                    if not value:
                        continue
                    if original is None:
                        counts["missing_code_or_date"] += 1
                        continue
                    if not re.fullmatch(CODE, value):
                        counts["invalid_code"] += 1
                        continue
                    original_q = (original.month - 1) // 3
                    offset = (original - date(original.year, 3 * original_q + 1, 1)).days
                    index = ((original.year - 2008) * 4 + original_q) % len(intervals)
                    start, end = intervals[index]
                    mapped = min(start + timedelta(days=offset), end - timedelta(days=1))
                    provider = (row.get(f"PRF_PHYSN_NPI_{slot}") or "").strip()
                    # Use a deterministic slot/claim-scoped proxy when the performing NPI is suppressed.
                    proxy = not provider
                    token = f"{member}:{number}:{slot}".encode()
                    u = int.from_bytes(hashlib.blake2b(token, digest_size=4).digest(), "big")
                    units = 1 if u % 20 else 2 + u % 7
                    writer.writerow({
                        "claim_id": f"{row['CLM_ID']}:{number}", "line_id": str(slot),
                        "provider_id": provider or f"proxy-{number}", "beneficiary_id": row["DESYNPUF_ID"],
                        "service_date": mapped, "code": value, "units": units,
                        "modifiers": "", "modifier_documented": "false", "original_date": original,
                        "source_member": member, "source_slot": slot, "units_imputed": "true",
                        "provider_proxy": str(proxy).lower(),
                    })
                    counts["lines"] += 1
                    counts["proxy_provider_lines"] += int(proxy)
                    counts["synthetic_units_gt_one"] += int(units > 1)
                    dated[quarters[index]] += 1
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    metadata.update(counts, mapped_quarters=dated, performing_provider_slots=len(provider_slots),
                    output=manifest_entry(target, "local transformation"),
                    transformations=["Expand nonempty HCPCS slots", "Use claim-from date (line date unavailable)",
                    "Map each original quarter cyclically with within-quarter offset and end-date clamp",
                    "Preserve original date and code strings", "Use synthetic provider proxy if missing",
                    "Impute units deterministically", "No modifiers inferred"])
    target.with_suffix(".manifest.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("download")
    sub.add_parser("licenses")
    rules = sub.add_parser("rules")
    rules.add_argument("quarter", choices=RELEASES)
    rules.add_argument("--out", type=Path, default=Path("data/rules"))
    rules.add_argument("--mue-only", action="store_true")
    claims = sub.add_parser("claims")
    claims.add_argument("--quarters", nargs="+", default=list(RELEASES), choices=RELEASES)
    claims.add_argument("--out", type=Path, default=Path("data/carrier.csv"))
    claims.add_argument("--max-claims", type=int)
    claims.add_argument("--prefix-bytes", type=int, help="Use an explicitly labeled ZIP prefix pilot")
    args = parser.parse_args()
    try:
        if args.command == "download":
            for url, path in public_urls(args.raw):
                download(url, path)
                print(json.dumps(manifest_entry(path, url)))
        elif args.command == "licenses":
            for q in RELEASES:
                for name, url in ptp_licenses(q):
                    print(f"{args.raw / q / name}  {url}")
        elif args.command == "rules":
            print(prepare_rules(args.quarter, args.raw, args.out, args.mue_only))
        else:
            print(json.dumps(prepare_claims(public_urls(args.raw)[-1][1], args.out, args.quarters,
                                            args.max_claims, args.prefix_bytes), indent=2))
    except (OSError, ValueError, zipfile.BadZipFile, zlib.error, struct.error) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
