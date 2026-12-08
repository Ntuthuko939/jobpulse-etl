from datetime import date

import pandas as pd
import pytest

from jobpulse.quality import QualityGateError, validate
from jobpulse.transform import transform

AS_OF = date(2026, 12, 7)


def _clean(rows):
    base = {
        "source": "indeed",
        "title": "Junior Data Engineer",
        "company": "DVT",
        "location": "Johannesburg",
        "salary": "R30 000 per month",
        "posted_date": "2026-12-01",
        "job_type": "Full-time",
        "skills": "python",
        "url": "u",
        "source_file": "t.csv",
    }
    frame = pd.DataFrame([{**base, **r} for r in rows])
    return transform(frame)


def test_valid_rows_pass_through():
    df = _clean([{}, {"title": "Data Analyst"}])
    valid, rejected = validate(df, AS_OF, max_reject_ratio=0.5)
    assert len(valid) == 2
    assert rejected.empty


def test_rejects_each_problem_with_a_reason():
    df = _clean(
        [
            {},  # good
            {"title": "Data Analyst", "posted_date": "garbage"},
            {"title": "ETL Developer", "company": "   "},
            {"title": "Data Scientist", "posted_date": "2027-01-15"},
            {"title": "", "company": "EY"},
        ]
    )
    valid, rejected = validate(df, AS_OF, max_reject_ratio=1.0)
    assert len(valid) == 1
    reasons = dict(zip(rejected["title"], rejected["reject_reason"]))
    assert reasons["Data Analyst"] == "invalid_date"
    assert reasons["ETL Developer"] == "missing_company"
    assert reasons["Data Scientist"] == "future_date"
    assert "missing_title" in set(rejected["reject_reason"])


def test_quality_gate_aborts_when_too_many_rows_fail():
    df = _clean([{}, {"title": "A", "posted_date": "bad"}, {"title": "B", "posted_date": "bad"}])
    with pytest.raises(QualityGateError):
        validate(df, AS_OF, max_reject_ratio=0.25)
