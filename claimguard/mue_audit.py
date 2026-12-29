
"""Check raw CMS MUE thresholds and snapshot isolation using synthetic claims."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter
from zipfile import ZipFile

import pandas as pd

from .accuracy import metrics
from .engine import normalize, evaluate
from .ingest import prepare_rules
from .registry import Registry, Rules, write_json

DATES = {"2026Q4": "2026-12-31", "2027Q1": "2027-01-01"}


def source_examples(path):
    selected = {mai: [] for mai in (1, 2, 3)}
    with ZipFile(path) as archive:
        member, = [x for x in archive.namelist() if x.lower().endswith(".csv")]
        with io.TextIOWrapper(archive.open(member), encoding="utf-8-sig", errors="replace", newline="") as lines:
            for row in csv.reader(lines):
                if len(row) < 3 or not row[1].strip().isdigit():
                    continue
                code, limit, label = row[:3]
                mai = int(label.split()[0])
                target = selected[mai]
                if len(target) < 2 and 2 <= int(limit) < 999999:
                    target.append((code, int(limit)))
                if all(len(cases) == 2 for cases in selected.values()):
                    break
    if not all(len(cases) == 2 for cases in selected.values()):
        raise ValueError("The source did not supply two eligible examples per MAI")
    return selected


def cases(raw):
    claims, positive = [], {}
    for q, service_date in DATES.items():
        for mai, examples in source_examples(raw/q/"mue.zip").items():
            for i, (code, limit) in enumerate(examples):
                prefix = f"{q}-{mai}-{i}"
                # Labels are selected by the case specification and the raw source threshold.
                designs = [
                    ("individual-over", [(limit+1, True)]),
                    ("individual-equal", [(limit, False)]),
                    ("daily-over", [(limit-1, mai != 1), (2, mai != 1)]),
                    ("daily-equal", [(limit-1, False), (1, False)]),
                ]
                for label, items in designs:
                    cohort = f"{prefix}-{label}"
                    for j, (units, flag) in enumerate(items):
                        identifier = f"{cohort}-{j}"
                        claims.append((identifier, "0", "P", cohort, service_date, code, units))
                        if flag:
                            positive[identifier] = mai
    return pd.DataFrame(claims, columns=["claim_id", "line_id", "provider_id", "beneficiary_id",
                                        "service_date", "code", "units"]), positive


def run(raw: Path, scratch: Path):
    rows, labels = cases(raw)
    journal = Registry(scratch/"registry", "cms-mue")
    prep, validate, publish, releases = {}, {}, {}, {}
    for q in DATES:
        start = perf_counter()
        staged = prepare_rules(q, raw, scratch/"incoming", mue_only=True)
        prep[q] = perf_counter()-start
        start = perf_counter()
        releases[q] = Rules.load(staged)
        validate[q] = perf_counter()-start
    start = perf_counter()
    old = journal.publish(releases["2026Q4"], actor="independent audit")
    publish["2026Q4"] = perf_counter()-start

    repeats = 1000
    stream = pd.concat([rows.assign(claim_id=rows.claim_id+"-"+str(i),
                                    beneficiary_id=rows.beneficiary_id+"-"+str(i))
                        for i in range(repeats)], ignore_index=True)
    normalized = normalize(stream)
    started = Event()
    def consume():
        pinned = journal.pin()
        begin = perf_counter()
        started.set()
        output = evaluate(normalized, pinned)
        return output, begin, perf_counter()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(consume)
        if not started.wait(10):
            raise RuntimeError("The old batch did not start")
        switching = perf_counter()
        current = journal.publish(releases["2027Q1"], actor="independent audit")
        switched = perf_counter()
        publish["2027Q1"] = switched-switching
        before, batch_start, batch_end = future.result()
    after = evaluate(normalized, current)
    if before.generation != old.generation or after.generation != current.generation:
        raise AssertionError("Batch generation changed during publication")
    expected_ids = set(stream.claim_id)
    reconciliation = {}
    for name, result in (("before", before), ("after", after)):
        result_ids = set(result.lines.claim_id)
        reconciliation[name] = {"dropped_lines": len(expected_ids-result_ids),
                                "duplicate_lines": len(result.lines)-len(result_ids),
                                "unexpected_lines": len(result_ids-expected_ids)}
    checked = evaluate(normalize(rows), current)
    observed = dict(checked.findings[["claim_id","indicator"]].itertuples(index=False,name=None))
    report = {}
    for mai in (1, 2, 3):
        expected = {k for k,v in labels.items() if v == mai}
        actual = {k for k,v in observed.items() if v == mai}
        report[str(mai)] = metrics(len(expected & actual),len(actual-expected),len(expected-actual))
    rejected_before = journal.pin().generation
    try:
        journal.load(scratch/"invalid")
    except ValueError:
        rejected = journal.pin().generation == rejected_before
    else:
        rejected = False
    rolled = journal.rollback()
    replay = evaluate(normalize(rows),journal.pin(old.generation))
    same_replay = replay.lines.status.tolist() == evaluate(normalize(rows),rolled).lines.status.tolist()
    return {"scope":"Two official practitioner MUE releases with source-derived synthetic cases",
            "case_lines":len(rows), "by_mai":report, "source_rows":[r.info() for r in releases.values()],
            "prepare_seconds":prep, "bundle_load_and_validate_seconds":validate,
            "durable_publish_seconds":publish, "publication_overlapped_old_batch":batch_start < switched and batch_end > switching,
            "old_batch_engine_seconds":batch_end-batch_start, "lines_per_batch":len(stream),
            "registry_generations":[old.generation,current.generation,rolled.generation],
            "old_batch_unavailable_quarter_lines":int(before.lines.status.eq("NO_VERSION").sum()),
            "new_batch_unavailable_quarter_lines":int(after.lines.status.eq("NO_VERSION").sum()),
            "identity_reconciliation":reconciliation, "invalid_update_preserved_generation":rejected,
            "rollback_and_pinned_replay_agree":same_replay}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--output", type=Path, default=Path("evidence/audit-mue.json"))
    args = parser.parse_args()
    with TemporaryDirectory(prefix="cg-mue-audit-") as scratch:
        write_json(args.output,run(args.raw,Path(scratch)))


if __name__ == "__main__":
    main()
