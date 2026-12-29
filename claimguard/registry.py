
"""Immutable per-quarter rules, persistent generations and atomic publication."""
from dataclasses import dataclass, field
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
from threading import Lock
from types import MappingProxyType
from uuid import uuid4

import pandas as pd

from .ingest import sha
from .model import CODE, MUE, PTP, bounds, records


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def write_json(path: Path, value) -> None:
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(value, file, indent=2)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class Rules:
    quarter: str
    version: str
    profile: str
    id: str
    _metadata: str = field(repr=False)
    _ptp: pd.DataFrame = field(repr=False, compare=False)
    _mue: pd.DataFrame = field(repr=False, compare=False)
    _timeline: pd.DataFrame = field(repr=False, compare=False)

    @property
    def ptp(self):
        return self._ptp.copy()

    @property
    def mue(self):
        return self._mue.copy()

    @property
    def metadata(self):
        return json.loads(self._metadata)

    @classmethod
    def create(cls, metadata, ptp, mue, *, trusted_id=None):
        q, version, profile = (metadata.get(key) for key in ("quarter", "version", "profile"))
        if not isinstance(q, str) or not isinstance(version, str) or not version.strip() or profile not in {
            "demo", "cms", "cms-mue"
        }:
            raise ValueError("Rules metadata requires a valid quarter, version and profile")
        start, end = bounds(q)
        if list(ptp.columns) != PTP or list(mue.columns) != MUE:
            raise ValueError("Invalid canonical rule schema")
        ptp = ptp.copy()
        mue = mue.copy()
        for field in ("effective", "deleted"):
            ptp[field] = pd.to_datetime(ptp[field], errors="raise", format="ISO8601")
        for col, frame in (("indicator", ptp), ("limit", mue), ("mai", mue)):
            numeric = pd.to_numeric(frame[col], errors="raise")
            if numeric.isna().any() or numeric.mod(1).ne(0).any():
                raise ValueError(f"Invalid integer column {col}")
            frame[col] = numeric.astype("int64")
        for k in ("code_one", "code_two", "source"):
            ptp[k] = ptp[k].astype("string")
        for k in ("code", "source"):
            mue[k] = mue[k].astype("string")
        ok_ptp = (
            ptp["code_one"].str.fullmatch(CODE) & ptp["code_two"].str.fullmatch(CODE)
            & ptp["code_one"].ne(ptp["code_two"]) & ptp["indicator"].isin([0, 1, 9])
            & ptp["effective"].notna()
            & (ptp["deleted"].isna() | ptp["effective"].le(ptp["deleted"]))
            & ptp["source"].str.len().gt(0)
        ).fillna(False)
        ok_mue = (
            mue["code"].str.fullmatch(CODE) & mue["limit"].between(0, 1_000_000)
            & mue["mai"].isin([1, 2, 3]) & mue["source"].str.len().gt(0)
        ).fillna(False)
        if not ok_ptp.all() or not ok_mue.all():
            raise ValueError(f"Invalid rules: PTP {(~ok_ptp).sum()}, MUE {(~ok_mue).sum()}")
        if profile == "cms" and (ptp.empty or mue.empty):
            raise ValueError("Full CMS profile needs both practitioner tables")
        if profile == "cms-mue" and (not ptp.empty or mue.empty):
            raise ValueError("CMS MUE-only profile needs MUE and an empty PTP table")
        if mue["code"].duplicated().any():
            raise ValueError("Duplicate MUE code in quarter")
        timeline = ptp.loc[
            ptp["indicator"].ne(9) & ptp["effective"].lt(pd.Timestamp(end))
            & (ptp["deleted"].isna() | ptp["deleted"].gt(pd.Timestamp(start)))
            & (ptp["deleted"].isna() | ptp["deleted"].gt(ptp["effective"]))
        ]
        if not timeline.empty:
            pair = ["code_one", "code_two"]
            timeline = timeline.sort_values([*pair, "effective"])
            previous_end = (timeline.assign(end=timeline["deleted"].fillna(pd.Timestamp(end)))
                            .groupby(pair, sort=False)["end"].shift())
            if timeline["effective"].lt(previous_end).any():
                raise ValueError("Overlapping active PTP intervals for a directed pair")
        canonical = json.dumps(metadata, sort_keys=True, ensure_ascii=True)
        if trusted_id is None:
            fingerprint = hashlib.sha256(canonical.encode())
            for table in (ptp, mue):
                fingerprint.update(pd.util.hash_pandas_object(table, index=False).to_numpy().tobytes())
            trusted_id = fingerprint.hexdigest()[:20]
        rules = cls(q, version, profile, trusted_id, canonical, ptp, mue, timeline)
        if len(timeline) > 10_000:
            # Pre-index active PTP rows by column-one code for millisecond batch lookups on full CMS corpora.
            c1 = timeline["code_one"].to_numpy()
            order = pd.Index(c1).argsort(kind="mergesort")
            sorted_c1 = c1[order]
            change = sorted_c1[1:] != sorted_c1[:-1]
            boundaries = [0, *(i + 1 for i in range(len(change)) if change[i]), len(sorted_c1)]
            index_map = {sorted_c1[boundaries[j]]: order[boundaries[j]:boundaries[j + 1]]
                         for j in range(len(boundaries) - 1)}
            object.__setattr__(rules, "_ptp_code_index", index_map)
        return rules

    def save(self, root: Path) -> Path:
        root.mkdir(parents=True, exist_ok=True)
        final = root / f"{self.quarter}-{self.id}"
        if final.exists():
            Rules.load(final)
            return final
        stage = root / f".{uuid4().hex}"
        stage.mkdir()
        try:
            for name, frame in (("ptp", self._ptp), ("mue", self._mue)):
                frame.to_csv(stage / f"{name}.csv.gz", index=False, date_format="%Y-%m-%d")
            manifest = self.metadata | {"id": self.id, "canonical_sha256": {
                f"{name}.csv.gz": sha(stage / f"{name}.csv.gz") for name in ("ptp", "mue")
            }}
            write_json(stage / "manifest.json", manifest)
            stage.rename(final)
        except FileExistsError:
            Rules.load(final)
        finally:
            for name in ("manifest.json", "ptp.csv.gz", "mue.csv.gz"):
                (stage / name).unlink(missing_ok=True)
            if stage.exists():
                stage.rmdir()
        return final

    @classmethod
    def load(cls, path: Path):
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        id_ = manifest.pop("id")
        hashes = manifest.pop("canonical_sha256")
        if path.name != f"{manifest['quarter']}-{id_}" or not isinstance(id_, str) or len(id_) != 20:
            raise ValueError("Rule directory identity mismatch")
        for name in ("ptp.csv.gz", "mue.csv.gz"):
            if sha(path / name) != hashes[name]:
                raise ValueError(f"Checksum mismatch for {name}")
        return cls.create(manifest, pd.read_csv(path / "ptp.csv.gz", dtype="string"),
                          pd.read_csv(path / "mue.csv.gz", dtype="string"), trusted_id=id_)

    def info(self):
        return {"quarter": self.quarter, "version": self.version, "id": self.id, "profile": self.profile,
                "ptp_rows": len(self._ptp), "active_ptp_intervals": len(self._timeline),
                "mue_rows": len(self._mue), "files": self.metadata.get("files", [])}


@dataclass(frozen=True)
class Snapshot:
    generation: int
    quarters: MappingProxyType


class Registry:
    def __init__(self, root: Path | None = None, profile="demo"):
        self.root, self.profile = root, profile
        self._lock = Lock()
        self._latest = Snapshot(0, MappingProxyType({}))
        self._history = [self._latest]
        self._events = []
        self._journal = []
        if root is not None:
            root.mkdir(parents=True, exist_ok=True)
            self._index = root / f"registry-{profile}.json"
            self._shelf = root / "bundles"
            if self._index.exists():
                self._journal = json.loads(self._index.read_text(encoding="utf-8"))
                cache = {}
                for entry in self._journal:
                    if entry["status"] == "published":
                        live = {}
                        for q, filename in entry["quarters"].items():
                            if filename not in cache:
                                cache[filename] = Rules.load(self._shelf / filename)
                            live[q] = cache[filename]
                        self._latest = Snapshot(entry["generation"], MappingProxyType(live))
                        self._history.append(self._latest)
                    self._events.append(entry)

    def pin(self, generation: int | None = None) -> Snapshot:
        # Reads only capture an immutable pointer, including during bundle validation and disk writes.
        if generation is None:
            return self._latest
        if not isinstance(generation, int) or not 0 <= generation < len(self._history):
            raise ValueError(f"Unknown registry generation {generation}")
        return self._history[generation]

    def events(self):
        with self._lock:
            return [dict(event) for event in self._events]

    def _record(self, event):
        journal = [*self._journal, event]
        if self.root is not None:
            write_json(self._index, journal)
        self._journal = journal
        self._events.append(event)

    def publish(self, candidate: Rules, *, actor="operator", started=None) -> Snapshot:
        started = started or timestamp()
        if candidate.profile != self.profile:
            raise ValueError(f"Bundle profile must match the {self.profile} registry")
        if self.root is not None:
            candidate.save(self._shelf)
        with self._lock:
            live = self._latest
            existing = live.quarters.get(candidate.quarter)
            if existing:
                if existing.id == candidate.id:
                    return live
                raise ValueError(f"{candidate.quarter} already assigned; roll back before replacing it")
            versions = {**live.quarters, candidate.quarter: candidate}
            return self._publish_pointer(versions, actor, "load", started, candidate.quarter)

    def _publish_pointer(self, quarters, actor, action, started, q):
        snapshot = Snapshot(self._latest.generation + 1, MappingProxyType(quarters))
        event = {"generation": snapshot.generation, "action": action, "status": "published",
                 "quarter": q, "actor": actor, "started": started, "time": timestamp(),
                 "quarters": {key: f"{key}-{rules.id}" for key, rules in quarters.items()}}
        self._record(event)
        self._history.append(snapshot)
        self._latest = snapshot
        return snapshot

    def load(self, path: Path, *, actor="operator") -> Snapshot:
        started = timestamp()
        try:
            return self.publish(Rules.load(path), actor=actor, started=started)
        except (ValueError, OSError, KeyError, TypeError, pd.errors.ParserError) as exc:
            self.reject(str(exc), actor, started)
            raise ValueError(str(exc)) from exc

    def reject(self, reason, actor="operator", started=None):
        with self._lock:
            self._record({"generation": self._latest.generation, "action": "load", "status": "rejected",
                          "actor": actor, "started": started or timestamp(), "time": timestamp(),
                          "reason": reason})

    def rollback(self, *, actor="operator") -> Snapshot:
        with self._lock:
            if not self._latest.generation:
                raise ValueError("No publication to roll back")
            previous = self._history[self._latest.generation - 1]
            return self._publish_pointer(dict(previous.quarters), actor, "rollback", timestamp(), None)


def compare(a: Rules, b: Rules):
    """Compare adjudication-relevant values active at the start of each quarter."""
    def active(rules):
        start = pd.Timestamp(bounds(rules.quarter)[0])
        timeline = rules._timeline
        return timeline.loc[timeline["effective"].le(start) &
                            (timeline["deleted"].isna() | timeline["deleted"].gt(start)),
                            ["code_one", "code_two", "indicator"]]

    def changes(left, right, keys, values):
        joined = left.merge(right, on=keys, how="outer", indicator=True, suffixes=("", "_after"))
        before = joined["_merge"].eq("left_only")
        after = joined["_merge"].eq("right_only")
        changed = joined["_merge"].eq("both")
        mismatch = pd.Series(False, index=joined.index)
        for key in values:
            mismatch |= joined[key].ne(joined[key+"_after"])
        changed &= mismatch
        return {kind: {"count": int(mask.sum()),
                       "sample": records(joined.loc[mask].drop(columns="_merge").sort_values(keys).head(30))}
                for kind, mask in (("added", after), ("removed", before), ("changed", changed))}

    return {"PTP": changes(active(a), active(b), ["code_one", "code_two"], ["indicator"]),
            "MUE": changes(a.mue.drop(columns="source"), b.mue.drop(columns="source"), ["code"], ["limit", "mai"])}
