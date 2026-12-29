
from datetime import date
import re

import pandas as pd

CODE = r"^[A-Z0-9]{5}$"
MODIFIERS = r"^(?:[A-Z0-9]{2})(?:\|[A-Z0-9]{2}){0,3}$"
CLAIM = ["claim_id", "line_id", "provider_id", "beneficiary_id", "service_date", "code",
         "units", "modifiers", "modifier_documented"]
PTP = ["code_one", "code_two", "effective", "deleted", "indicator", "source"]
MUE = ["code", "limit", "mai", "source"]
DAILY = ["provider_id", "beneficiary_id", "service_date"]
FINDINGS = ["row", *CLAIM, "category", "rule_id", "source", "version", "quarter", "related_code",
            "indicator", "observed_units", "unit_limit", "reason", "review_action"]


def quarter(day: date) -> str:
    return f"{day.year:04d}Q{(day.month - 1) // 3 + 1}"


def bounds(value: str) -> tuple[date, date]:
    if not re.fullmatch(r"20\d{2}Q[1-4]", value):
        raise ValueError("Quarter must look like 2026Q4")
    year, q = int(value[:4]), int(value[-1])
    return date(year, q * 3 - 2, 1), date(year + (q == 4), q * 3 % 12 + 1, 1)


def records(frame: pd.DataFrame) -> list[dict]:
    value = frame.astype(object)
    return value.where(value.notna(), None).to_dict("records")
