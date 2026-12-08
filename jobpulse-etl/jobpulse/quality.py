"""Data-quality gate: split transformed rows into valid and rejected (with reasons)."""

from __future__ import annotations

import logging
from datetime import date

import pandas as pd

log = logging.getLogger(__name__)


class QualityGateError(RuntimeError):
    """Raised when too many rows fail validation to trust the batch."""


def _reason(row: pd.Series, as_of: date) -> str | None:
    if not row["title"]:
        return "missing_title"
    if not row["company_name"]:
        return "missing_company"
    posted = row["posted_date"]
    if posted is None or pd.isna(posted):
        return "invalid_date"
    if posted > as_of:
        return "future_date"
    if (
        row["salary_min_zar"] is not None
        and row["salary_max_zar"] is not None
        and not pd.isna(row["salary_min_zar"])
        and not pd.isna(row["salary_max_zar"])
        and row["salary_min_zar"] > row["salary_max_zar"]
    ):
        return "salary_min_above_max"
    return None


def validate(df: pd.DataFrame, as_of: date, max_reject_ratio: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (valid, rejected). Raise QualityGateError if the reject ratio is too high."""
    if df.empty:
        return df.copy(), df.assign(reject_reason=pd.Series(dtype=str))

    reasons = df.apply(_reason, axis=1, as_of=as_of)
    is_bad = reasons.notna()

    valid = df[~is_bad].reset_index(drop=True)
    rejected = df[is_bad].assign(reject_reason=reasons[is_bad]).reset_index(drop=True)

    ratio = len(rejected) / len(df)
    log.info("Quality gate: %d valid, %d rejected (%.1f%%)", len(valid), len(rejected), ratio * 100)
    if rejected.shape[0]:
        log.info("Reject reasons: %s", rejected["reject_reason"].value_counts().to_dict())

    if ratio > max_reject_ratio:
        raise QualityGateError(
            f"{ratio:.1%} of rows failed validation (limit {max_reject_ratio:.0%}); nothing was loaded."
        )
    return valid, rejected
