"""Generate a deliberately messy, reproducible sample of job postings.

The data is synthetic. It mimics the problems real scraped or exported postings have:
inconsistent casing, mixed date and salary formats, duplicates, missing fields and
implausible values, so the pipeline has real cleaning work to do.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

TITLES = [
    "Junior Software Developer",
    "Graduate Software Developer",
    "Software Engineering Graduate Programme",
    "Junior Full Stack Developer",
    "Intermediate Software Developer",
    "Senior Java Developer",
    "Data Engineer",
    "Junior Data Engineer",
    "Graduate Data Engineer",
    "Big Data Specialist",
    "ETL Developer",
    "Data Analyst",
    "Junior Data Analyst",
    "Data Scientist",
    "IT Internship Programme 2027",
    "Software Developer Intern",
    "Python Back End Developer",
    ".NET Developer",
    "Technical Lead",
    "Business Intelligence Developer",
    "Junior IT Support Technician",
    "DevOps Engineer",
]

COMPANIES = [
    "DVT",
    "dvt (Pty) Ltd",
    "Standard Bank",
    "standard bank",
    "BBD",
    "EY",
    "Decision Inc.",
    "Growthpoint Properties",
    "Network IT",
    "Optimi Group",
    "First Technology",
    "Investec",
    "Discovery Limited",
    "Capitec",
    "Takealot",
    "Clickatell",
]

LOCATIONS = [
    "Johannesburg, Gauteng",
    "JHB",
    "Sandton",
    "Midrand, Gauteng",
    "Pretoria",
    "Tshwane",
    "Centurion, Gauteng",
    "Cape Town",
    "Cape Town, Western Cape",
    "Durban",
    "Remote",
    "Bryanston, Gauteng 2152",
    "",
]

SALARIES = [
    "R30 000 - R35 000 a month",
    "R 25k - R30k per month",
    "R450 000 - R600 000 per year",
    "R 380 000 per annum",
    "R20 000 per month",
    "Market related",
    "",
    "Negotiable",
    "R300 000.00 - R450 000.00 Per Month",  # implausible: nulled by the pipeline
    "R35,000 - R45,000 pm",
]

JOB_TYPES = ["Full-time", "full time", "FULLTIME", "Graduate", "Internship", "Permanent", "Contract", "Part-time", ""]

SKILLS = [
    "python, sql",
    "Python; SQL; Pandas",
    "java,spring,sql",
    "C#, .NET, SQL Server",
    "JavaScript, React, node",
    "py, postgres, docker, aws",
    "spark, pyspark, python, azure",
    "power bi, excel, sql",
    "airflow, python, mysql",
    "git, docker, ci/cd",
    "",
]

SOURCES = ["indeed", "pnet", "careers24", "linkedin"]


def _format_date(d: date, rng: random.Random) -> str:
    style = rng.choice(["iso", "dmy_slash", "dmy_text", "mdy_text"])
    if style == "iso":
        return d.isoformat()
    if style == "dmy_slash":
        return d.strftime("%d/%m/%Y")
    if style == "dmy_text":
        return f"{d.day} {d.strftime('%b %Y')}"
    return d.strftime("%B %d, %Y").replace(" 0", " ")


def generate(rows: int = 400, seed: int = 42, as_of: date | None = None) -> pd.DataFrame:
    """Return a messy DataFrame of `rows` postings (plus injected duplicates and bad rows)."""
    rng = random.Random(seed)
    as_of = as_of or date(2026, 12, 7)
    records: list[dict] = []

    for i in range(rows):
        title = rng.choice(TITLES)
        if rng.random() < 0.2:
            title = rng.choice([title.upper(), title.lower(), f"  {title}  "])
        posted = as_of - timedelta(days=rng.randint(0, 90))
        records.append(
            {
                "source": rng.choice(SOURCES),
                "title": title,
                "company": rng.choice(COMPANIES),
                "location": rng.choice(LOCATIONS),
                "salary": rng.choice(SALARIES),
                "posted_date": _format_date(posted, rng),
                "job_type": rng.choice(JOB_TYPES),
                "skills": rng.choice(SKILLS),
                "url": f"https://example.com/jobs/{i}",
            }
        )

    # Inject problems on top of the base rows.
    n_dupes = max(1, int(rows * 0.08))
    for rec in rng.sample(records, n_dupes):
        records.append(dict(rec))  # exact duplicate
    for rec in rng.sample(records, max(1, int(rows * 0.03))):
        rec["title"] = ""  # missing title
    for rec in rng.sample(records, max(1, int(rows * 0.03))):
        rec["posted_date"] = rng.choice(["31/02/2026", "not a date", "yesterday-ish"])
    for rec in rng.sample(records, max(1, int(rows * 0.02))):
        rec["posted_date"] = (as_of + timedelta(days=30)).isoformat()  # future date
    for rec in rng.sample(records, max(1, int(rows * 0.02))):
        rec["company"] = "   "  # blank company

    rng.shuffle(records)
    return pd.DataFrame(records)


def write_sample(path: Path, rows: int = 400, seed: int = 42) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    generate(rows=rows, seed=seed).to_csv(path, index=False)
    return path
