"""Transform: clean, normalise and enrich raw postings.

Each cleaning rule is a small pure function so it can be unit tested on its own.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import date, datetime

import pandas as pd

from .config import SALARY_MAX_PLAUSIBLE, SALARY_MIN_PLAUSIBLE

log = logging.getLogger(__name__)

# --------------------------------------------------------------------------- text


def clean_text(value: str | None) -> str:
    """Trim and collapse whitespace."""
    return re.sub(r"\s+", " ", (value or "")).strip()


_LEGAL_SUFFIX = re.compile(r"\s*\(?\b(pty|proprietary)\b\)?\s*\(?ltd\)?\.?$|\s*\b(ltd|limited|inc|pty)\b\.?$", re.I)


def clean_company(value: str | None) -> tuple[str, str]:
    """Return (display_name, key). The key is lower-case so 'DVT' and 'dvt (Pty) Ltd' merge."""
    name = clean_text(value)
    previous = None
    while previous != name:  # strip stacked suffixes like '(Pty) Ltd'
        previous = name
        name = _LEGAL_SUFFIX.sub("", name).strip(" ,.")
    key = name.lower()
    if name.islower():  # all-lowercase source text: short names are acronyms (dvt -> DVT)
        name = name.upper() if len(name) <= 4 and " " not in name else name.title()
    return name, key


# ------------------------------------------------------------------------- titles

_SENIORITY_RULES = [
    ("Intern", re.compile(r"\b(intern|internship|learnership)\b", re.I)),
    ("Graduate", re.compile(r"\b(graduate|grad)\b", re.I)),
    ("Junior", re.compile(r"\b(junior|jr)\b", re.I)),
    ("Senior", re.compile(r"\b(senior|sr|lead|principal|head|manager|architect)\b", re.I)),
    ("Mid", re.compile(r"\b(intermediate|mid)\b", re.I)),
]

_ROLE_RULES = [
    ("Data Engineering", re.compile(r"data engineer|\betl\b|big data", re.I)),
    ("Data Analytics", re.compile(r"data (analyst|scientist)|business intelligence|\bbi\b", re.I)),
    ("DevOps", re.compile(r"devops", re.I)),
    ("Software Development", re.compile(r"develop|software|full stack|back ?end|front ?end|\.net", re.I)),
    ("IT Support", re.compile(r"support|technician", re.I)),
]


def clean_title(value: str | None) -> str:
    title = clean_text(value)
    # Normalise shouty/lower-case titles but keep short acronyms (ETL, IT, .NET) intact.
    if title.isupper() or title.islower():
        title = " ".join(w.upper() if w.upper() in {"ETL", "IT", ".NET", "BI"} else w.capitalize() for w in title.split())
    return title


def classify_seniority(title: str) -> str:
    for label, pattern in _SENIORITY_RULES:
        if pattern.search(title):
            return label
    return "Unspecified"


def classify_role(title: str) -> str:
    for label, pattern in _ROLE_RULES:
        if pattern.search(title):
            return label
    return "Other"


# ------------------------------------------------------------------------ salary

_AMOUNT = re.compile(r"(\d{1,3}(?:[ , ]\d{3})+|\d+)(?:\.\d+)?\s*(k)?", re.I)


def parse_salary(text: str | None) -> tuple[int | None, int | None, str]:
    """Parse free-text salaries into (min_monthly_zar, max_monthly_zar, flag).

    flag is one of: 'ok', 'missing', 'implausible'.
    Handles 'R30 000 - R35 000 a month', 'R25k - R30k per month' and annual figures.
    """
    raw = clean_text(text).lower()
    if not raw or not re.search(r"\d", raw):
        return None, None, "missing"

    amounts: list[float] = []
    for match in _AMOUNT.finditer(raw):
        number = float(re.sub(r"[ , ]", "", match.group(1)))
        if match.group(2):  # the 'k' suffix
            number *= 1000
        amounts.append(number)
    if not amounts:
        return None, None, "missing"

    low, high = min(amounts), max(amounts)

    if re.search(r"year|annum|annual|\bp\.?a\b", raw):
        divisor = 12
    elif re.search(r"hour|\bph\b", raw):
        low, high, divisor = low * 160, high * 160, 1  # ~160 working hours per month
    elif re.search(r"month|\bpm\b|p/m", raw):
        divisor = 1
    else:
        divisor = 12 if low >= 150_000 else 1  # unlabeled large numbers are annual

    low, high = round(low / divisor), round(high / divisor)

    if low < SALARY_MIN_PLAUSIBLE or high > SALARY_MAX_PLAUSIBLE:
        return None, None, "implausible"
    return int(low), int(high), "ok"


# -------------------------------------------------------------------------- dates

_DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%B %d, %Y", "%b %d, %Y"]


def parse_date(text: str | None) -> date | None:
    """Parse the date formats seen in the sources (day-first), or None if unparseable."""
    raw = clean_text(text)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


# ----------------------------------------------------------------------- location

_LOCATION_RULES = [
    (re.compile(r"johannesburg|\bjhb\b|joburg|sandton|midrand|randburg|bryanston|rosebank|melrose", re.I), ("Johannesburg", "Gauteng")),
    (re.compile(r"pretoria|tshwane|centurion|hatfield", re.I), ("Pretoria", "Gauteng")),
    (re.compile(r"cape town|\bcpt\b|bellville|century city", re.I), ("Cape Town", "Western Cape")),
    (re.compile(r"durban|umhlanga", re.I), ("Durban", "KwaZulu-Natal")),
    (re.compile(r"remote", re.I), ("Remote", "Remote")),
]


def normalise_location(text: str | None) -> tuple[str, str]:
    raw = clean_text(text)
    for pattern, result in _LOCATION_RULES:
        if pattern.search(raw):
            return result
    return ("Unknown", "Unknown")


# --------------------------------------------------------------------- job type

_JOB_TYPE_RULES = [
    ("Internship", re.compile(r"intern", re.I)),
    ("Graduate", re.compile(r"graduate", re.I)),
    ("Part-time", re.compile(r"part", re.I)),
    ("Contract", re.compile(r"contract|temp", re.I)),
    ("Full-time", re.compile(r"full|perm", re.I)),
]


def normalise_job_type(text: str | None, title: str = "") -> str:
    raw = clean_text(text)
    for label, pattern in _JOB_TYPE_RULES:
        if pattern.search(raw):
            return label
    # Fall back to the title when the field is blank (e.g. 'Graduate Programme').
    for label, pattern in _JOB_TYPE_RULES[:2]:
        if pattern.search(title):
            return label
    return "Unspecified"


# ------------------------------------------------------------------------ skills

_SKILL_ALIASES = {
    "py": "Python",
    "python": "Python",
    "pandas": "Pandas",
    "sql": "SQL",
    "t-sql": "SQL",
    "tsql": "SQL",
    "sql server": "SQL Server",
    "mysql": "MySQL",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "java": "Java",
    "spring": "Spring",
    "c#": "C#",
    "csharp": "C#",
    ".net": ".NET",
    "dotnet": ".NET",
    "asp.net": ".NET",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "react": "React",
    "reactjs": "React",
    "node": "Node.js",
    "nodejs": "Node.js",
    "docker": "Docker",
    "git": "Git",
    "aws": "AWS",
    "azure": "Azure",
    "spark": "Spark",
    "pyspark": "Spark",
    "airflow": "Airflow",
    "power bi": "Power BI",
    "powerbi": "Power BI",
    "excel": "Excel",
    "ci/cd": "CI/CD",
}


def split_skills(text: str | None) -> list[str]:
    """Split on commas/semicolons/pipes, map aliases to canonical names, de-duplicate."""
    seen: dict[str, None] = {}
    for part in re.split(r"[;,|]", text or ""):
        token = clean_text(part).lower()
        if not token:
            continue
        seen[_SKILL_ALIASES.get(token, token.title() if len(token) <= 40 else token[:40])] = None
    return list(seen)


# ------------------------------------------------------------------------ dedupe


def posting_key(title: str, company_key: str, city: str, posted: date | None) -> str:
    """Stable natural key: the same job reposted on the same day by the same company is one posting."""
    basis = f"{title.lower()}|{company_key}|{city.lower()}|{posted.isoformat() if posted else ''}"
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------- the entry


def transform(raw: pd.DataFrame) -> pd.DataFrame:
    """Apply all cleaning rules and return one tidy row per posting (duplicates removed)."""
    df = pd.DataFrame(index=raw.index)

    df["source"] = raw["source"].map(clean_text).str.lower()
    df["title"] = raw["title"].map(clean_title)
    df["role_family"] = df["title"].map(classify_role)
    df["seniority"] = df["title"].map(classify_seniority)

    companies = raw["company"].map(clean_company)
    df["company_name"] = companies.map(lambda c: c[0])
    df["company_key"] = companies.map(lambda c: c[1])

    locations = raw["location"].map(normalise_location)
    df["city"] = locations.map(lambda x: x[0])
    df["province"] = locations.map(lambda x: x[1])

    df["job_type"] = [normalise_job_type(j, t) for j, t in zip(raw["job_type"], df["title"])]

    salaries = raw["salary"].map(parse_salary)
    df["salary_min_zar"] = salaries.map(lambda s: s[0])
    df["salary_max_zar"] = salaries.map(lambda s: s[1])
    df["salary_flag"] = salaries.map(lambda s: s[2])

    df["posted_date"] = raw["posted_date"].map(parse_date)
    df["skills"] = raw["skills"].map(split_skills)
    df["url"] = raw["url"].map(clean_text)
    df["source_file"] = raw["source_file"]

    df["posting_key"] = [
        posting_key(t, ck, c, d)
        for t, ck, c, d in zip(df["title"], df["company_key"], df["city"], df["posted_date"])
    ]

    before = len(df)
    df = df.drop_duplicates(subset="posting_key", keep="first")
    log.info("Transformed %d rows; removed %d duplicates", before, before - len(df))
    return df.reset_index(drop=True)
