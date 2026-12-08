from datetime import date

import pandas as pd
import pytest

from jobpulse.transform import (
    classify_role,
    classify_seniority,
    clean_company,
    clean_title,
    normalise_job_type,
    normalise_location,
    parse_date,
    parse_salary,
    split_skills,
    transform,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("R30 000 - R35 000 a month", (30000, 35000, "ok")),
        ("R 25k - R30k per month", (25000, 30000, "ok")),
        ("R450 000 - R600 000 per year", (37500, 50000, "ok")),
        ("R 380 000 per annum", (31667, 31667, "ok")),
        ("R35,000 - R45,000 pm", (35000, 45000, "ok")),
        ("R20 000 per month", (20000, 20000, "ok")),
        ("R420 000", (35000, 35000, "ok")),  # unlabelled large number is treated as annual
        ("Market related", (None, None, "missing")),
        ("", (None, None, "missing")),
        ("R300 000.00 - R450 000.00 Per Month", (None, None, "implausible")),
    ],
)
def test_parse_salary(text, expected):
    assert parse_salary(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2026-11-04", date(2026, 11, 4)),
        ("04/11/2026", date(2026, 11, 4)),
        ("4 Nov 2026", date(2026, 11, 4)),
        ("November 4, 2026", date(2026, 11, 4)),
        ("31/02/2026", None),  # impossible date
        ("not a date", None),
        ("", None),
    ],
)
def test_parse_date(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Johannesburg, Gauteng", ("Johannesburg", "Gauteng")),
        ("JHB", ("Johannesburg", "Gauteng")),
        ("Sandton", ("Johannesburg", "Gauteng")),
        ("Tshwane", ("Pretoria", "Gauteng")),
        ("Centurion, Gauteng", ("Pretoria", "Gauteng")),
        ("Cape Town", ("Cape Town", "Western Cape")),
        ("Remote", ("Remote", "Remote")),
        ("", ("Unknown", "Unknown")),
    ],
)
def test_normalise_location(text, expected):
    assert normalise_location(text) == expected


def test_clean_company_merges_variants():
    assert clean_company("dvt (Pty) Ltd") == ("DVT", "dvt")
    assert clean_company("DVT") == ("DVT", "dvt")
    assert clean_company("standard bank") == ("Standard Bank", "standard bank")
    assert clean_company("  Decision   Inc. ")[1] == "decision"


def test_clean_title_fixes_case_but_keeps_acronyms():
    assert clean_title("  JUNIOR DATA ENGINEER ") == "Junior Data Engineer"
    assert clean_title("etl developer") == "ETL Developer"
    assert clean_title("Junior Data Engineer") == "Junior Data Engineer"


@pytest.mark.parametrize(
    "title, seniority, role",
    [
        ("Junior Data Engineer", "Junior", "Data Engineering"),
        ("Software Engineering Graduate Programme", "Graduate", "Software Development"),
        ("Software Developer Intern", "Intern", "Software Development"),
        ("Senior Java Developer", "Senior", "Software Development"),
        ("Junior to intermediate Software developer", "Junior", "Software Development"),
        ("Data Analyst", "Unspecified", "Data Analytics"),
        ("Technical Lead", "Senior", "Other"),
    ],
)
def test_classify_title(title, seniority, role):
    assert classify_seniority(title) == seniority
    assert classify_role(title) == role


def test_normalise_job_type_falls_back_to_title():
    assert normalise_job_type("FULLTIME") == "Full-time"
    assert normalise_job_type("Permanent") == "Full-time"
    assert normalise_job_type("", "IT Internship Programme 2027") == "Internship"
    assert normalise_job_type("", "Data Engineer") == "Unspecified"


def test_split_skills_maps_aliases_and_dedupes():
    assert split_skills("py, Python; postgres | SQL") == ["Python", "PostgreSQL", "SQL"]
    assert split_skills("") == []


def _raw(**overrides):
    row = {
        "source": "Indeed",
        "title": "Junior Data Engineer",
        "company": "DVT",
        "location": "Johannesburg",
        "salary": "R30 000 per month",
        "posted_date": "2026-12-01",
        "job_type": "Full-time",
        "skills": "python, sql",
        "url": "https://example.com/1",
        "source_file": "t.csv",
    }
    row.update(overrides)
    return row


def test_transform_removes_duplicates_across_formatting_differences():
    raw = pd.DataFrame(
        [
            _raw(),
            _raw(title="  JUNIOR DATA ENGINEER", company="dvt (Pty) Ltd", posted_date="01/12/2026"),
            _raw(title="Data Engineer"),
        ]
    )
    out = transform(raw)
    assert len(out) == 2
    assert set(out["title"]) == {"Junior Data Engineer", "Data Engineer"}
    first = out.iloc[0]
    assert first["company_name"] == "DVT"
    assert first["salary_min_zar"] == 30000
    assert first["skills"] == ["Python", "SQL"]
