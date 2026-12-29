
"""Reproduce isolated, CSV end-to-end and concurrent reload workloads."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import platform
import statistics
import tempfile
from threading import Event, Thread
from time import perf_counter

import numpy as np
import pandas as pd
import psutil

from .demo import demo_rules, seed, traffic
from .engine import evaluate, normalize, read_claims, validate
from .export import best_csv_method, write_frame
from .registry import Registry, write_json


def host():
    return {"os": platform.platform(), "machine": platform.machine(),
            "cpu": os.getenv("PROCESSOR_IDENTIFIER") or platform.processor(),
            "physical_cores": psutil.cpu_count(logical=False), "logical_cores": os.cpu_count(),
            "memory_bytes": psutil.virtual_memory().total, "python": platform.python_version(),
            "pandas": pd.__version__, "numpy": np.__version__}


@contextmanager
def memory():
    process = psutil.Process()
    stop = Event()
    sample = {"baseline_rss_bytes": process.memory_info().rss, "peak_rss_bytes": 0}

    def poll():
        while True:
            sample["peak_rss_bytes"] = max(sample["peak_rss_bytes"], process.memory_info().rss)
            if stop.wait(.01):
                return

    thread = Thread(target=poll, daemon=True)
    thread.start()
    try:
        yield sample
    finally:
        stop.set()
        thread.join()
        info = process.memory_info()
        sample["peak_rss_bytes"] = max(info.rss, sample["peak_rss_bytes"])
        # On Windows the kernel also provides the exact process lifetime working-set high water mark.
        if hasattr(info, "peak_wset"):
            sample["process_lifetime_peak_working_set_bytes"] = info.peak_wset


def measure(lines, batch_size, directory, mode, writer="auto"):
    csv_writer = best_csv_method() if writer == "auto" else writer
    registry = seed(Registry())
    engine_seconds = input_seconds = normalize_seconds = export_seconds = 0.0
    findings = 0
    line_count = 0
    kinds = {}
    inputs = []
    setup = perf_counter()
    if mode == "csv":
        for offset in range(0, lines, batch_size):
            path = directory / f"input-{offset}.csv"
            write_frame(traffic(min(batch_size, lines-offset), offset), path, method=csv_writer)
            inputs.append(path)
    setup_seconds = perf_counter() - setup
    origin = perf_counter()
    with memory() as mem:
        for i, offset in enumerate(range(0, lines, batch_size)):
            read_start = perf_counter()
            raw = read_claims(inputs[i]) if mode == "csv" else traffic(min(batch_size, lines-offset), offset)
            normalize_start = perf_counter()
            frame = normalize(raw)
            started = perf_counter()
            input_seconds += normalize_start - read_start
            normalize_seconds += started - normalize_start
            result = evaluate(frame, registry.pin())
            engine_seconds += perf_counter() - started
            findings += len(result.findings)
            line_count += len(result.lines)
            for kind, count in result.findings["category"].value_counts().items():
                kinds[str(kind)] = kinds.get(str(kind), 0) + int(count)
            if mode == "csv":
                export_start = perf_counter()
                write_frame(result.findings, directory / f"findings-{offset}.csv", method=csv_writer)
                write_frame(result.lines, directory / f"outcomes-{offset}.csv", method=csv_writer)
                export_seconds += perf_counter() - export_start
    elapsed = perf_counter() - origin
    return {"seconds": engine_seconds if mode == "engine" else elapsed,
            "csv_writer": csv_writer if mode == "csv" else None,
            "engine_seconds": engine_seconds, "measured_total_seconds": elapsed,
            "input_fixture_setup_seconds": setup_seconds,
            "input_read_or_generate_seconds": input_seconds,
            "normalize_seconds": normalize_seconds, "export_seconds": export_seconds,
            "lines_per_second": line_count / (engine_seconds if mode == "engine" else elapsed),
            "lines": line_count, "findings": findings, "findings_by_category": kinds, **mem}


def concurrent(lines, batch_size, directory):
    if lines <= batch_size:
        raise ValueError("Concurrent reload requires at least two batches")
    registry = seed(Registry(directory / "registry"))
    artifact = demo_rules("2027Q2").save(directory)
    previous = registry.pin().generation
    old_ready = Event()
    active = []
    line_seen = np.zeros(lines, dtype=np.uint32)
    claim_seen = np.zeros((lines + 4) // 5, dtype=np.uint32)
    spans = []
    generation_lines = {}
    no_version = 0
    next_ptp = 0

    def consume(offset):
        frame = normalize(traffic(min(batch_size, lines-offset), offset, include_next=True))
        snapshot = registry.pin()
        start = perf_counter()
        if offset == 0:
            old_ready.set()
        result = evaluate(frame, snapshot)
        end = perf_counter()
        return result, start, end

    def track(result, started, ended):
        nonlocal no_version, next_ptp
        spans.append((started, ended, result.generation))
        output = result.lines
        generation_lines[result.generation] = generation_lines.get(result.generation, 0) + len(output)
        line_id = output["line_id"].astype("int64").to_numpy()
        claims = output["claim_id"].drop_duplicates().str.split("-", expand=True).astype("int64")
        claim_id = (claims[0]*2+claims[1]).to_numpy()
        np.add.at(line_seen, line_id, 1)
        np.add.at(claim_seen, claim_id, 1)
        no_version += int(output["status"].eq("NO_VERSION").sum())
        next_ptp += int((result.findings["quarter"].eq("2027Q2") &
                        result.findings["rule_id"].eq("PTP:A1001:A1008")).sum())

    origin = perf_counter()
    with memory() as mem, ThreadPoolExecutor(max_workers=2) as workers:
        active.append(workers.submit(consume, 0))
        if not old_ready.wait(60):
            active[0].result()
            raise RuntimeError("First batch did not start within 60 seconds")
        reload_start = perf_counter()
        updated = registry.load(artifact, actor="benchmark")
        reload_end = perf_counter()
        for offset in range(batch_size, lines, batch_size):
            active.append(workers.submit(consume, offset))
            if len(active) == 3:
                track(*active.pop(0).result())
        for future in active:
            track(*future.result())
    ended = perf_counter()
    durations = [stop-start for start, stop, _ in spans]
    finish_times = sorted(stop for _, stop, _ in spans)
    overlap = sum(start < reload_end and stop > reload_start for start, stop, _ in spans)
    return {"seconds": ended-origin, "lines_per_second": lines / (ended-origin),
            "reload_seconds": reload_end-reload_start, "batches_overlapping_reload": overlap,
            "publication_mode": "Durable registry journal with atomic snapshot publication",
            "reload_failure_count": 0, "batch_failure_count": 0,
            "max_interval_between_batch_finishes_seconds": max(
                (b - a for a, b in zip(finish_times, finish_times[1:])), default=0),
            "median_batch_engine_seconds": statistics.median(durations),
            "before_generation": previous, "after_generation": updated.generation,
            "lines_by_generation": generation_lines, "unavailable_quarter_lines_before_publication": no_version,
            "new_quarter_rule_flags_after_publication": next_ptp,
            "dropped_lines": int((line_seen == 0).sum()),
            "duplicate_lines": int(np.maximum(line_seen, 1).sum()) - lines,
            "expected_claims": len(claim_seen), "dropped_claims": int((claim_seen == 0).sum()),
            "duplicate_claims_across_batches": int(np.maximum(claim_seen, 1).sum()) - len(claim_seen),
            "rule_counts": [r.info() for r in updated.quarters.values()], **mem}


def run(lines=1_000_000, batch_size=100_000, writer="auto"):
    if lines <= batch_size or batch_size < 10 or batch_size % 10:
        raise ValueError("Use more lines than the batch size, a positive multiple of 10")
    with tempfile.TemporaryDirectory(prefix="claimguard-bench-", dir=os.getenv("CLAIMGUARD_SCRATCH")) as directory:
        location = Path(directory)
        return {"timestamp": datetime.now(UTC).isoformat(), "dataset": "Deterministic synthetic fixture workload",
                "rule_scope": "Synthetic fixture PTP and MUE. CMS corpus performance requires complete licensed input.",
                "host": host(), "lines": lines, "batch_size": batch_size,
                "engine_only": measure(lines, batch_size, location, "engine", writer=writer),
                "end_to_end": measure(lines, batch_size, location, "csv", writer=writer),
                "concurrent_reload": concurrent(lines, batch_size, location)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lines", type=int, default=1_000_000)
    parser.add_argument("--batch-size", type=int, default=100_000)
    parser.add_argument("--writer", choices=["auto", "pyarrow", "buffered", "pandas"], default="auto")
    parser.add_argument("--output", type=Path, default=Path("evidence/benchmark.json"))
    args = parser.parse_args()
    report = run(args.lines, args.batch_size, writer=args.writer)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
