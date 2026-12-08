"""JobPulse dashboard: a browser interface over the warehouse.

    pip install -r requirements-dashboard.txt
    python -m streamlit run dashboard.py

Put .streamlit/config.toml next to this file for the dark indigo theme.
"""

from __future__ import annotations

import html

import altair as alt
import pandas as pd
import streamlit as st
from sqlalchemy import text

from jobpulse import config
from jobpulse.load import get_engine

st.set_page_config(page_title="JobPulse", page_icon="📊", layout="wide")

# ------------------------------------------------------------------------- design tokens
LEVELS = ["Intern", "Graduate", "Junior", "Mid", "Senior", "Unspecified"]
LEVEL_COLORS = ["#38BDF8", "#2EE6A6", "#FFB627", "#A78BFA", "#FF5D73", "#7B76B8"]
LEVEL_COLOR = dict(zip(LEVELS, LEVEL_COLORS))
ENTRY_LEVEL = ["Intern", "Graduate", "Junior"]

PALETTE = ["#FFB627", "#FF5D73", "#2EE6A6", "#38BDF8", "#A78BFA", "#FF8A4C", "#F472B6"]
INK, PANEL, TEXT, MUTED, GRID = "#160F3A", "#221858", "#F3F0FF", "#B3ABE0", "#352A7A"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500..800&family=Figtree:wght@400..700&display=swap');

html, body, .stApp, .stApp p, .stApp label, .stApp input, .stApp button, .stApp li {{ font-family: 'Figtree', system-ui, sans-serif; }}
[data-testid="stIconMaterial"], .material-symbols-rounded, [class*="material-symbols"] {{
  font-family: 'Material Symbols Rounded' !important; }}
.stApp {{ background: radial-gradient(1200px 600px at 85% -10%, #3A2A9A 0%, {INK} 55%); }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stToolbar"] {{ display: none; }}
.block-container {{ padding-top: 2rem; max-width: 1280px; }}

[data-testid="stSidebar"] {{ background: #120C2E; border-right: 1px solid {GRID}; }}
.wordmark {{ font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 1.7rem;
  letter-spacing: -0.02em; color: {TEXT}; }}
.wordmark span {{ color: #FFB627; }}
.side-note {{ color: {MUTED}; font-size: .9rem; margin: .15rem 0 1.2rem; }}

.hero {{ background: linear-gradient(135deg, #3B2BA8 0%, #5B2BA8 45%, #B3367A 100%);
  border-radius: 28px; padding: 2.2rem 2.4rem 1.8rem; margin-bottom: 1.1rem; }}
.hero h1 {{ font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 2.35rem;
  line-height: 1.1; letter-spacing: -0.025em; color: #fff; margin: 0 0 .6rem; max-width: 30ch; padding: 0; }}
.hero h1 b {{ color: #FFD166; font-weight: 800; }}
.hero p {{ color: #EDE7FF; font-size: 1.08rem; max-width: 60ch; margin: 0 0 1.4rem; }}

.kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: .9rem; margin-bottom: 1.1rem; }}
@media (max-width: 900px) {{ .kpis {{ grid-template-columns: repeat(2, 1fr); }} .hero h1 {{ font-size: 2rem; }} }}
.kpi {{ background: {PANEL}; border-radius: 16px; padding: 1rem 1.2rem; border-left: 6px solid var(--c); }}
.kpi .v {{ font-family: 'Bricolage Grotesque', sans-serif; font-weight: 700; font-size: 2rem;
  letter-spacing: -0.02em; color: {TEXT}; line-height: 1.1; }}
.kpi .l {{ color: {MUTED}; font-size: .92rem; margin-top: .15rem; }}

[data-testid="stVerticalBlockBorderWrapper"] {{ background: {PANEL}; border: none !important; border-radius: 20px; }}
.ptitle {{ font-family: 'Bricolage Grotesque', sans-serif; font-weight: 700; font-size: 1.25rem;
  color: {TEXT}; letter-spacing: -0.01em; }}
.pnote {{ color: {MUTED}; font-size: .92rem; margin-bottom: .4rem; }}

button[data-baseweb="tab"] {{ font-family: 'Bricolage Grotesque', sans-serif; font-weight: 600; font-size: 1.05rem; }}
[data-baseweb="tab-highlight"] {{ background: #FFB627 !important; height: 3px; }}
[data-baseweb="tab-border"] {{ background: {GRID} !important; }}

.roles {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: .9rem; margin: .4rem 0 1.2rem; }}
.role {{ background: #2B1F6E; border-radius: 14px; padding: 1rem 1.1rem; }}
.role .t {{ font-family: 'Bricolage Grotesque', sans-serif; font-weight: 700; font-size: 1.08rem; color: {TEXT};
  line-height: 1.25; margin-bottom: .25rem; }}
.role .m {{ color: {MUTED}; font-size: .9rem; }}
.role .s {{ color: {TEXT}; font-size: .92rem; margin-top: .5rem; }}
.badge {{ display: inline-block; border-radius: 999px; padding: .12rem .7rem; font-size: .8rem; font-weight: 700;
  color: #1B1240; background: var(--c); margin-bottom: .55rem; }}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ----------------------------------------------------------------------------- data access
@st.cache_data(show_spinner=False)
def read(sql: str, url: str) -> pd.DataFrame:
    with get_engine(url).connect() as conn:
        return pd.read_sql(text(sql), conn)


def load_postings(url: str) -> pd.DataFrame:
    df = read(
        """
        SELECT f.posting_id, f.title, c.company_name AS company, l.city, l.province,
               f.role_family, f.seniority, f.job_type, f.salary_min_zar, f.salary_max_zar,
               f.posted_date, f.source, f.url
        FROM fact_job_posting f
        JOIN dim_company c ON c.company_id = f.company_id
        JOIN dim_location l ON l.location_id = f.location_id
        """,
        url,
    )
    df["posted_date"] = pd.to_datetime(df["posted_date"])
    df["salary_mid"] = (df["salary_min_zar"] + df["salary_max_zar"]) / 2
    return df


def load_skills(url: str) -> pd.DataFrame:
    return read(
        "SELECT b.posting_id, s.skill_name FROM bridge_job_skill b JOIN dim_skill s ON s.skill_id = b.skill_id",
        url,
    )


# --------------------------------------------------------------------------- chart helpers
def themed(chart: alt.Chart | alt.LayerChart) -> alt.Chart | alt.LayerChart:
    return (
        chart.configure(background="transparent")
        .configure_view(strokeWidth=0)
        .configure_axis(
            labelColor=MUTED, titleColor=MUTED, gridColor=GRID, domain=False, tickColor=GRID,
            labelFont="Figtree, system-ui, sans-serif", titleFont="Figtree, system-ui, sans-serif", labelFontSize=12,
        )
        .configure_legend(labelColor=TEXT, titleColor=MUTED, labelFont="Figtree, system-ui, sans-serif", labelFontSize=12, symbolType="circle")
    )


def show(chart) -> None:
    st.altair_chart(themed(chart), width="stretch", theme=None)


def ranked_bars(series: pd.Series, colors: tuple[str, ...], fmt: str = ",.0f", suffix: str = "") -> None:
    """Horizontal bars ordered by value, coloured along a gradient, with the value printed at the end."""
    df = series.rename("value").rename_axis("label").reset_index()
    base = alt.Chart(df).encode(y=alt.Y("label:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)))
    bars = base.mark_bar(cornerRadiusEnd=8, size=20).encode(
        x=alt.X("value:Q", title=None, axis=alt.Axis(grid=False, labels=False)),
        color=alt.Color("value:Q", scale=alt.Scale(range=list(colors)), legend=None),
        tooltip=[alt.Tooltip("label:N", title=""), alt.Tooltip("value:Q", format=fmt, title="")],
    )
    labels = base.mark_text(align="left", dx=6, color=TEXT, fontWeight=600, fontSize=12).encode(
        x="value:Q", text=alt.Text("value:Q", format=fmt)
    )
    show(alt.layer(bars, labels).properties(height=max(60, 30 * len(df))))


def panel(title: str, note: str | None = None):
    box = st.container(border=True)
    box.markdown(
        f'<div class="ptitle">{title}</div>' + (f'<div class="pnote">{note}</div>' if note else ""),
        unsafe_allow_html=True,
    )
    return box


def money(value) -> str:
    return "n/a" if pd.isna(value) else f"R{value:,.0f}".replace(",", " ")


# ------------------------------------------------------------------------------- load data
url = config.DATABASE_URL
try:
    postings = load_postings(url)
except Exception:
    st.error("No warehouse found yet. Run `python -m jobpulse.pipeline --generate-sample` first, then refresh.")
    st.stop()
if postings.empty:
    st.warning("The warehouse is empty. Run the pipeline first.")
    st.stop()
skills = load_skills(url)

# ------------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown('<div class="wordmark">Job<span>Pulse</span></div>', unsafe_allow_html=True)
    st.markdown('<div class="side-note">Filters apply to every chart.</div>', unsafe_allow_html=True)
    provinces = st.multiselect("Province", sorted(postings["province"].unique()))
    roles = st.multiselect("Role family", sorted(postings["role_family"].unique()))
    levels = st.multiselect("Seniority", LEVELS)
    types = st.multiselect("Job type", sorted(postings["job_type"].unique()))
    entry_only = st.toggle("Only roles open to interns, graduates and juniors")
    search = st.text_input("Search title or company")

view = postings
if provinces:
    view = view[view["province"].isin(provinces)]
if roles:
    view = view[view["role_family"].isin(roles)]
if levels:
    view = view[view["seniority"].isin(levels)]
if types:
    view = view[view["job_type"].isin(types)]
if entry_only:
    view = view[view["seniority"].isin(ENTRY_LEVEL)]
if search:
    mask = view["title"].str.contains(search, case=False, na=False) | view["company"].str.contains(
        search, case=False, na=False
    )
    view = view[mask]

if view.empty:
    st.markdown(
        '<div class="hero"><h1>No postings match these filters.</h1>'
        "<p>Clear a filter in the sidebar to see results again.</p></div>",
        unsafe_allow_html=True,
    )
    st.stop()

# ----------------------------------------------------------------------------------- hero
entry_share = view["seniority"].isin(ENTRY_LEVEL).mean() * 100
ids = set(view["posting_id"])
skill_counts = skills[skills["posting_id"].isin(ids)]["skill_name"].value_counts()
top_skill = skill_counts.index[0] if len(skill_counts) else None
top_skill_share = skill_counts.iloc[0] / len(view) * 100 if len(skill_counts) else 0

role_entry = (
    view.assign(entry=view["seniority"].isin(ENTRY_LEVEL))
    .groupby("role_family")
    .agg(n=("entry", "size"), share=("entry", "mean"))
    .query("n >= 10")
    .sort_values("share", ascending=False)
)
best_role = role_entry.index[0] if len(role_entry) else None

sub = []
if top_skill:
    sub.append(f"{html.escape(top_skill)} is the skill to learn first: it appears in {top_skill_share:.0f}% of them.")
if best_role:
    sub.append(f"{html.escape(best_role)} has the highest share of entry-level openings.")

st.markdown(
    f'<div class="hero"><h1><b>{entry_share:.0f}%</b> of these tech postings welcome interns, graduates and juniors.</h1>'
    f'<p>{" ".join(sub)}</p></div>',
    unsafe_allow_html=True,
)

mix = view["seniority"].value_counts().reindex(LEVELS, fill_value=0).rename("n").rename_axis("seniority").reset_index()
mix["order"] = range(len(mix))
mix["pct"] = mix["n"] / mix["n"].sum()
ribbon = (
    alt.Chart(mix[mix["n"] > 0])
    .mark_bar(cornerRadius=10, height=42, stroke="#160F3A", strokeWidth=2)
    .encode(
        x=alt.X("n:Q", stack="normalize", axis=None),
        order=alt.Order("order:Q"),
        color=alt.Color("seniority:N", scale=alt.Scale(domain=LEVELS, range=LEVEL_COLORS), legend=None),
        tooltip=[alt.Tooltip("seniority:N", title="Level"), alt.Tooltip("n:Q", title="Postings"), alt.Tooltip("pct:Q", title="Share", format=".0%")],
    )
    .properties(height=46)
)
legend_html = (
    '<div style="display:flex;flex-wrap:wrap;gap:.4rem 1.3rem;margin:-.2rem 0 1rem">'
    + "".join(
        f'<span style="color:{MUTED};font-size:.92rem"><span style="display:inline-block;width:.7rem;height:.7rem;'
        f'border-radius:50%;background:{LEVEL_COLOR[r.seniority]};margin-right:.4rem"></span>'
        f'{r.seniority} <b style="color:{TEXT}">{r.pct:.0%}</b></span>'
        for r in mix[mix["n"] > 0].itertuples()
    )
    + "</div>"
)
with st.container():
    st.markdown('<div class="pnote" style="margin:-.3rem 0 0">Who is hiring, by level</div>', unsafe_allow_html=True)
    show(ribbon)
    st.markdown(legend_html, unsafe_allow_html=True)

# ------------------------------------------------------------------------------------ KPIs
kpis = [
    (f"{len(view):,}", "postings match your filters", "#FFB627"),
    (f"{view['company'].nunique():,}", "companies hiring", "#FF5D73"),
    (money(view["salary_mid"].mean()), "average monthly salary", "#2EE6A6"),
    (f"{(view['province'] == 'Gauteng').mean() * 100:.0f}%", "of postings are in Gauteng", "#38BDF8"),
]
st.markdown(
    '<div class="kpis">'
    + "".join(f'<div class="kpi" style="--c:{c}"><div class="v">{v}</div><div class="l">{l}</div></div>' for v, l, c in kpis)
    + "</div>",
    unsafe_allow_html=True,
)

tab_market, tab_skills, tab_roles, tab_quality = st.tabs(["Market", "Skills", "Open roles", "Data quality"])

# ------------------------------------------------------------------------------------ market
with tab_market:
    left, right = st.columns(2)
    with left:
        with panel("Where the jobs are", "Share of postings by province"):
            prov = view["province"].value_counts().rename("n").rename_axis("province").reset_index()
            donut = (
                alt.Chart(prov)
                .mark_arc(innerRadius=70, outerRadius=118, stroke=PANEL, strokeWidth=3, cornerRadius=6)
                .encode(
                    theta="n:Q",
                    color=alt.Color(
                        "province:N", scale=alt.Scale(range=PALETTE),
                        legend=alt.Legend(orient="right", title=None, symbolSize=160),
                    ),
                    tooltip=[alt.Tooltip("province:N", title="Province"), alt.Tooltip("n:Q", title="Postings")],
                )
                .properties(height=260)
            )
            show(donut)
    with right:
        with panel("Open to beginners, by role", "Percent of each role's postings that are intern, graduate or junior"):
            share = (
                view.assign(entry=view["seniority"].isin(ENTRY_LEVEL))
                .groupby("role_family")["entry"].mean().mul(100).round(0)
            )
            ranked_bars(share, ("#38BDF8", "#2EE6A6"), fmt=".0f", suffix="")

    left, right = st.columns(2)
    with left:
        with panel("What each level pays", "Average monthly range in rand, only postings that list a salary"):
            sal = (
                view.dropna(subset=["salary_min_zar", "salary_max_zar"])
                .groupby("seniority")
                .agg(lo=("salary_min_zar", "mean"), hi=("salary_max_zar", "mean"), n=("posting_id", "size"))
                .reindex(LEVELS).dropna().reset_index()
            )
            if sal.empty:
                st.info("No salaries listed for these filters.")
            else:
                rng = (
                    alt.Chart(sal)
                    .mark_bar(cornerRadius=9, height=18)
                    .encode(
                        y=alt.Y("seniority:N", sort=LEVELS, title=None),
                        x=alt.X("lo:Q", title=None, scale=alt.Scale(zero=False), axis=alt.Axis(format=",.0f")),
                        x2="hi:Q",
                        color=alt.Color("seniority:N", scale=alt.Scale(domain=LEVELS, range=LEVEL_COLORS), legend=None),
                        tooltip=[
                            alt.Tooltip("seniority:N", title="Level"),
                            alt.Tooltip("lo:Q", title="From", format=",.0f"),
                            alt.Tooltip("hi:Q", title="To", format=",.0f"),
                            alt.Tooltip("n:Q", title="Postings with salary"),
                        ],
                    )
                    .properties(height=240)
                )
                show(rng)
    with right:
        with panel("Postings per week", "Complete weeks only"):
            weekly = view.set_index("posted_date").resample("W").size().rename("n").iloc[:-1].reset_index()
            area = (
                alt.Chart(weekly)
                .mark_area(
                    interpolate="monotone",
                    line={"color": "#FFB627", "strokeWidth": 3},
                    color=alt.Gradient(
                        gradient="linear",
                        stops=[alt.GradientStop(color="rgba(255,182,39,0.55)", offset=0), alt.GradientStop(color="rgba(255,93,115,0.02)", offset=1)],
                        x1=1, x2=1, y1=0, y2=1,
                    ),
                )
                .encode(
                    x=alt.X("posted_date:T", title=None, axis=alt.Axis(format="%d %b", grid=False)),
                    y=alt.Y("n:Q", title=None),
                    tooltip=[alt.Tooltip("posted_date:T", title="Week ending", format="%d %b"), alt.Tooltip("n:Q", title="Postings")],
                )
                .properties(height=240)
            )
            show(area)

    with panel("Who is hiring most", "Companies with the most postings"):
        ranked_bars(view["company"].value_counts().head(8).rename("n"), ("#A78BFA", "#FF5D73"))

# ------------------------------------------------------------------------------------ skills
with tab_skills:
    left, right = st.columns([2, 3])
    with left:
        with panel("Skills employers ask for", "Number of postings that mention each skill"):
            ranked_bars(skill_counts.head(10).rename("n"), ("#38BDF8", "#A78BFA", "#FF5D73"))
    with right:
        with panel("Skills by role", "Darker cells are rare; bright cells show where a skill is in high demand"):
            joined = skills[skills["posting_id"].isin(ids)].merge(view[["posting_id", "role_family"]], on="posting_id")
            keep = skill_counts.head(12).index
            heat = (
                joined[joined["skill_name"].isin(keep)]
                .groupby(["role_family", "skill_name"]).size().rename("n").reset_index()
            )
            base = alt.Chart(heat).encode(
                x=alt.X("skill_name:N", sort=list(keep), title=None, axis=alt.Axis(labelAngle=-40, grid=False)),
                y=alt.Y("role_family:N", title=None, axis=alt.Axis(labelLimit=180, grid=False)),
            )
            cells = base.mark_rect(cornerRadius=6, stroke=PANEL, strokeWidth=3).encode(
                color=alt.Color("n:Q", scale=alt.Scale(range=["#2A1F6B", "#7C5CFF", "#FF5D73", "#FFB627"]), legend=None),
                tooltip=[alt.Tooltip("role_family:N", title="Role"), alt.Tooltip("skill_name:N", title="Skill"), alt.Tooltip("n:Q", title="Postings")],
            )
            nums = base.mark_text(fontSize=11, fontWeight=700).encode(
                text="n:Q", color=alt.condition(alt.datum.n > heat["n"].max() * 0.5, alt.value("#1B1240"), alt.value("#F3F0FF"))
            )
            show(alt.layer(cells, nums).properties(height=300))

# ------------------------------------------------------------------------------------ roles
with tab_roles:
    entry = view[view["seniority"].isin(ENTRY_LEVEL)].sort_values("posted_date", ascending=False)
    st.markdown(
        f'<div class="ptitle" style="margin:.6rem 0 .1rem">Newest roles for beginners</div>'
        f'<div class="pnote">{len(entry):,} postings are open to interns, graduates and juniors. Here are the latest {min(6, len(entry))}.</div>',
        unsafe_allow_html=True,
    )
    cards = []
    for r in entry.head(6).itertuples():
        pay = (
            f"R{int(r.salary_min_zar):,}".replace(",", " ")
            + (f" to R{int(r.salary_max_zar):,}".replace(",", " ") if r.salary_max_zar != r.salary_min_zar else "")
            + " a month"
            if pd.notna(r.salary_min_zar)
            else "Salary not listed"
        )
        cards.append(
            f'<div class="role"><span class="badge" style="--c:{LEVEL_COLOR[r.seniority]}">{html.escape(r.seniority)}</span>'
            f'<div class="t">{html.escape(r.title)}</div>'
            f'<div class="m">{html.escape(r.company)} in {html.escape(r.city)}</div>'
            f'<div class="s">{pay}</div>'
            f'<div class="m" style="margin-top:.35rem">Posted {r.posted_date:%d %b %Y}</div></div>'
        )
    if cards:
        st.markdown('<div class="roles">' + "".join(cards) + "</div>", unsafe_allow_html=True)

    st.markdown(f'<div class="ptitle" style="margin:.4rem 0 .4rem">All {len(view):,} matching postings</div>', unsafe_allow_html=True)
    table = view.sort_values("posted_date", ascending=False)[
        ["posted_date", "title", "company", "city", "role_family", "seniority", "job_type", "salary_min_zar", "salary_max_zar"]
    ].rename(
        columns={
            "posted_date": "Posted", "title": "Title", "company": "Company", "city": "City",
            "role_family": "Role", "seniority": "Level", "job_type": "Type",
            "salary_min_zar": "From (R/month)", "salary_max_zar": "To (R/month)",
        }
    )
    st.dataframe(table, hide_index=True, width="stretch", column_config={"Posted": st.column_config.DateColumn(format="YYYY-MM-DD")})
    st.download_button("Download as CSV", table.to_csv(index=False).encode("utf-8"), "jobpulse_postings.csv", "text/csv")

# ---------------------------------------------------------------------------------- quality
with tab_quality:
    with panel("Pipeline runs", "Every run is logged, including batches that were refused"):
        runs = read(
            "SELECT run_id, started_at, status, rows_extracted, rows_after_dedupe, rows_rejected, "
            "rows_loaded, rows_already_present, message FROM etl_run_log ORDER BY run_id DESC LIMIT 20",
            url,
        )
        st.dataframe(runs, hide_index=True, width="stretch")

    if config.REJECTED_PATH.exists():
        rejected = pd.read_csv(config.REJECTED_PATH)
        left, right = st.columns([2, 3])
        with left:
            with panel("Why rows were rejected", "Rows that failed a quality check in the latest run"):
                ranked_bars(rejected["reject_reason"].value_counts().rename("n"), ("#FFB627", "#FF5D73"))
        with right:
            with panel("Rejected rows", "Kept in data/rejected so nothing disappears silently"):
                st.dataframe(
                    rejected[["reject_reason", "title", "company_name", "posted_date"]],
                    hide_index=True, width="stretch", height=300,
                )
    else:
        st.success("The latest run rejected no rows.")
