
"""Restricted local policy authoring and append-only approval history."""
from contextlib import closing
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import ai
from .engine import validate
from .model import CODE
from .registry import timestamp


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["line_units", "same_day_pair"]
    code: str = Field(pattern=CODE)
    other_code: str | None = Field(default=None, pattern=CODE)
    limit: int | None = Field(default=None, strict=True, ge=0, le=1_000_000)
    effective: date
    expires: date
    description: str = Field(min_length=8, max_length=400)

    @model_validator(mode="after")
    def check_kind(self):
        if self.effective >= self.expires:
            raise ValueError("Expiration must be after the effective date")
        if self.kind == "line_units" and (self.limit is None or self.other_code is not None):
            raise ValueError("Line-unit rules require a limit and no second code")
        if self.kind == "same_day_pair" and (
            not self.other_code or self.other_code == self.code or self.limit is not None
        ):
            raise ValueError("Pair rules require a distinct second code and no limit")
        return self


UNIT = r"Flag ([A-Z0-9]{5}) above (\d{1,7}) units per line"
PAIR = r"Flag ([A-Z0-9]{5}) with ([A-Z0-9]{5}) on the same day"
DATES = r" from (\d{4}-\d{2}-\d{2}) through (\d{4}-\d{2}-\d{2})\.?"


def offline(prompt: str) -> Draft:
    for kind, pattern in (("line_units", UNIT), ("same_day_pair", PAIR)):
        match = re.fullmatch(pattern + DATES, prompt.strip(), re.IGNORECASE | re.ASCII)
        if match:
            code, value, effective, inclusive = match.groups()
            return Draft(kind=kind, code=code.upper(), effective=effective,
                         expires=date.fromisoformat(inclusive) + timedelta(days=1),
                         limit=int(value) if kind == "line_units" else None,
                         other_code=value.upper() if kind == "same_day_pair" else None,
                         description=prompt.strip())
    raise ValueError("Use a displayed offline template, or submit a structured draft.")


def author(prompt: str, mode="offline") -> tuple[Draft, str]:
    """Generate a schema-validated Draft via offline templates, Gemini, Groq, or failover."""
    return ai.generate_draft(prompt, mode, Draft, offline, opener=urlopen)


def explain(rule: dict, mode="auto") -> tuple[str, str]:
    """Explain a validated local rule draft without exposing claim data or PHI."""
    return ai.explain_rule(rule, mode, opener=urlopen)


def key(rule):
    return (rule["kind"], rule["code"], rule.get("other_code"))


def assessment(candidate, others):
    exact, conflict = [], []
    for existing in others:
        if existing["id"] == candidate.get("id") or key(existing) != key(candidate):
            continue
        if candidate["effective"] >= existing["expires"] or existing["effective"] >= candidate["expires"]:
            continue
        target = exact if existing.get("limit") == candidate.get("limit") else conflict
        target.append(f'{existing["id"]} r{existing["revision"]}')
    return {"duplicates": exact, "conflicts": conflict}


class Studio:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self.connection()) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS revisions(
                  id TEXT NOT NULL, revision INTEGER NOT NULL, draft TEXT NOT NULL,
                  state TEXT NOT NULL, author TEXT NOT NULL, origin TEXT NOT NULL,
                  created TEXT NOT NULL, PRIMARY KEY (id, revision)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS only_one_active ON revisions(id) WHERE state='active';
                CREATE TABLE IF NOT EXISTS audit(
                  sequence INTEGER PRIMARY KEY, id TEXT NOT NULL, revision INT NOT NULL,
                  action TEXT NOT NULL, actor TEXT NOT NULL, time TEXT NOT NULL, detail TEXT NOT NULL
                );
            """)

    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _event(db, rule, action, actor, detail):
        db.execute(
            "INSERT INTO audit(id, revision, action, actor, time, detail) VALUES(?,?,?,?,?,?)",
            (rule["id"], rule["revision"], action, actor, timestamp(), json.dumps(detail)),
        )

    @staticmethod
    def _row(row):
        data = dict(row)
        return json.loads(data.pop("draft")) | data

    def list(self):
        with closing(self.connection()) as db:
            return [self._row(row) for row in db.execute("SELECT * FROM revisions ORDER BY created DESC, revision DESC")]

    def _get(self, db, id_, revision):
        row = db.execute("SELECT * FROM revisions WHERE id=? AND revision=?", (id_, revision)).fetchone()
        if row is None:
            raise ValueError("Unknown draft revision")
        return self._row(row)

    def get(self, id_, revision):
        with closing(self.connection()) as db:
            return self._get(db, id_, revision)

    def _active(self, db):
        return [self._row(row) for row in db.execute("SELECT * FROM revisions WHERE state='active' ORDER BY id")]

    def active(self):
        with closing(self.connection()) as db:
            return self._active(db)

    def audit(self):
        with closing(self.connection()) as db:
            return [dict(row) | {"detail": json.loads(row["detail"])} for row in db.execute(
                "SELECT * FROM audit ORDER BY sequence DESC LIMIT 1000"
            )]

    def draft(self, specification: Draft, actor: str, origin: str, id_=None):
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            revision = 1
            if id_ is None:
                id_ = uuid4().hex[:12]
            else:
                latest = db.execute("SELECT max(revision) FROM revisions WHERE id=?", (id_,)).fetchone()[0]
                if latest is None:
                    raise ValueError("Cannot revise an unknown rule")
                revision = latest + 1
            db.execute("INSERT INTO revisions VALUES(?,?,?,?,?,?,?)", (
                id_, revision, specification.model_dump_json(), "draft", actor, origin, timestamp()
            ))
            result = self._get(db, id_, revision)
            related = [self._row(row) for row in db.execute(
                "SELECT * FROM revisions WHERE state IN ('draft','active')"
            )]
            checks = assessment(result, related)
            self._event(db, result, "drafted", actor, {"origin": origin, **checks})
            return result | {"checks": checks}

    def simulate(self, rule, raw, snapshot, actor, batch_id):
        if rule["state"] != "draft":
            raise ValueError("Simulation requires a draft revision")
        before_rules = self.active()
        after_rules = [r for r in before_rules if r["id"] != rule["id"]] + [rule]
        def run(rules):
            return validate(raw, snapshot, compile_rules(rules))
        before, after = run(before_rules), run(after_rules)
        a = set(before.findings[["row", "rule_id", "reason"]].itertuples(index=False, name=None))
        b = set(after.findings[["row", "rule_id", "reason"]].itertuples(index=False, name=None))
        checks = assessment(rule, before_rules)
        summary = {"batch_id": batch_id, "generation": snapshot.generation, "lines": len(raw),
                   "before": before.counts(), "after": after.counts(), "edits_added": len(b-a),
                   "edits_removed": len(a-b), **checks}
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if self._get(db, rule["id"], rule["revision"])["state"] != "draft":
                raise ValueError("Draft state changed while simulation was running")
            self._event(db, rule, "simulated", actor, summary)
        return summary

    def approve(self, id_, revision, actor):
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rule = self._get(db, id_, revision)
            if rule["state"] != "draft":
                raise ValueError("Only a draft can be approved")
            latest = db.execute("SELECT max(revision) FROM revisions WHERE id=?", (id_,)).fetchone()[0]
            if revision != latest:
                raise ValueError("Approve the latest revision of this rule")
            proof = db.execute(
                "SELECT detail FROM audit WHERE id=? AND revision=? AND action='simulated' ORDER BY sequence DESC LIMIT 1",
                (id_, revision),
            ).fetchone()
            if not proof:
                raise ValueError("Simulate this revision before approval")
            checks = assessment(rule, self._active(db))
            if checks["duplicates"] or checks["conflicts"]:
                raise ValueError(f"Resolve active rule overlap: {checks}")
            previous = db.execute("SELECT * FROM revisions WHERE id=? AND state='active'", (id_,)).fetchone()
            if previous:
                db.execute("UPDATE revisions SET state='superseded' WHERE id=? AND state='active'", (id_,))
                self._event(db, self._row(previous), "superseded", actor, {"replacement": revision})
            db.execute("UPDATE revisions SET state='active' WHERE id=? AND revision=?", (id_, revision))
            self._event(db, rule, "approved", actor, {"simulation": json.loads(proof["detail"])})
            return self._get(db, id_, revision)


def compile_rules(rules):
    return [{**rule, "effective": date.fromisoformat(rule["effective"]),
             "expires": date.fromisoformat(rule["expires"])} for rule in rules]
