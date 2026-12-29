
"""Measure a prepared Carrier stream against acquired CMS practitioner tables."""
import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
from time import perf_counter

from .bench import host, memory
from .engine import normalize, read_claims, evaluate
from .registry import Registry, Rules, write_json


def run(claims: Path, bundles: Path, profile: str) -> dict:
    registry = Registry(profile=profile)
    for path in sorted(bundles.iterdir()):
        manifest = path / "manifest.json"
        if manifest.is_file() and json.loads(manifest.read_text(encoding="utf-8"))["profile"] == profile:
            registry.load(path, actor="CMS pilot")
    snapshot = registry.pin()
    if not snapshot.quarters:
        raise ValueError(f"No prepared {profile} quarters in {bundles}")
    provenance = claims.with_suffix(".manifest.json")
    with memory() as mem:
        start = perf_counter()
        raw = read_claims(claims)
        lines = normalize(raw)
        start_engine = perf_counter()
        result = evaluate(lines, snapshot)
        end = perf_counter()
    return {"timestamp": datetime.now(UTC).isoformat(), "profile": profile, "host": host(),
            "source": json.loads(provenance.read_text(encoding="utf-8")) if provenance.is_file() else None,
            "rules": [r.info() for r in snapshot.quarters.values()], **result.counts(),
            "engine_seconds": end-start_engine, "ingestion_and_engine_seconds": end-start, **mem,
            "by_quarter": {str(q): part["status"].value_counts().to_dict() for q, part in
                           result.lines.groupby("quarter", dropna=False)},
            "mue_findings_by_mai": {int(k): int(v) for k, v in result.findings.loc[
                result.findings["category"].eq("MUE"),"indicator"].value_counts().items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims", type=Path, default=Path("data/carrier.csv"))
    parser.add_argument("--bundles", type=Path, default=Path("data/rules"))
    parser.add_argument("--profile", choices=["cms", "cms-mue"], default="cms-mue")
    parser.add_argument("--output", type=Path, default=Path("evidence/cms-pilot.json"))
    args = parser.parse_args()
    report = run(args.claims, args.bundles, args.profile)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
