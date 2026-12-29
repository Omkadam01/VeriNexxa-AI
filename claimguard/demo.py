
"""Small synthetic rule profiles and repeatable scenario traffic."""
from datetime import date

import numpy as np
import pandas as pd

from .model import CLAIM, MUE, PTP, bounds
from .registry import Registry, Rules

QUARTERS = ("2026Q4", "2027Q1", "2027Q2")


def demo_rules(q: str) -> Rules:
    start, _ = bounds(q)
    base = date(2026, 10, 1)
    cut = date(2026, 11, 15)
    ptp_name, mue_name = "Synthetic fixture PTP", "Synthetic fixture MUE"
    ptp = [
        ("A1001", "A1002", base, None, 1, ptp_name),
        ("A1001", "A1003", base, None, 0, ptp_name),
        ("A1002", "A1009", base, None, 9, ptp_name),
        ("A1001", "A1004", base, cut, 0, ptp_name),
        ("A1001", "A1005", cut, None, 0, ptp_name),
        ("A1007", "99213", base, None, 1, ptp_name),
    ]
    if q == "2027Q2":
        ptp.append(("A1001", "A1008", start, None, 0, ptp_name))
    mue = [("A1002", 2, 1, mue_name), ("A1006", 3, 2, mue_name),
           ("A1007", 4 if q == "2026Q4" else 3, 3, mue_name), ("0001U", 1, 1, mue_name)]
    return Rules.create({"quarter": q, "version": f"Fixture {q}", "profile": "demo",
                         "files": [{"filename": "demo.py", "url": "local synthetic fixture"}]},
                        pd.DataFrame(ptp, columns=PTP), pd.DataFrame(mue, columns=MUE))


def seed(registry: Registry) -> Registry:
    if not registry.pin().generation and registry.profile == "demo":
        for q in QUARTERS[:2]:
            registry.publish(demo_rules(q), actor="fixture seed")
    return registry


def traffic(lines: int, start_at: int = 0, include_next: bool = False) -> pd.DataFrame:
    """Every ten rows form a self-contained provider/beneficiary encounter."""
    if lines < 1 or start_at < 0 or start_at % 10:
        raise ValueError("Use a positive size and a starting offset divisible by ten")
    serial = np.arange(start_at, start_at + lines)
    group, pattern = serial // 10, serial % 10
    codes = np.array(["A1001","A1002","A1003","A1006","A1006","A1007","A1007","A1008","0001U","A1005"])
    units = np.array([1,1,1,2,2,2,2,1,1,1])
    days = ["2026-11-14", "2026-11-15", "2027-01-01", "2027-03-31"]
    if include_next:
        days.append("2027-04-01")
    return pd.DataFrame({
        "claim_id": pd.Series(group.astype(str), dtype="string").str.cat(pd.Series((pattern//5).astype(str)), sep="-"),
        "line_id": serial.astype(str),
        "provider_id": np.char.add("P", (group % 41).astype(str)),
        "beneficiary_id": np.char.add("B", group.astype(str)),
        "service_date": np.array(days)[group % len(days)],
        "code": codes[pattern],
        "units": np.where((pattern==1)&(group%11==0), 4, units[pattern]),
        "modifiers": np.where((pattern==1)&(group%4==0), "59", ""),
        "modifier_documented": (pattern==1)&(group%8==0),
    }, columns=CLAIM)
