from pathlib import Path
import sqlite3
import pandas as pd
import streamlit as st

from src.audit_engine import run_audit_rules


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "h2r_payroll_audit.db"
AUDIT_SQL_PATH = BASE_DIR / "sql" / "audit_queries.sql"

st.set_page_config(page_title="H2R Payroll & Overtime Audit", layout="wide")
st.title("Hire-to-Retire (H2R) Payroll & Overtime Audit Dashboard")
st.caption("San Francisco Employee Compensation • SQLite 3NF Audit Engine")

if not DB_PATH.exists():
    st.error("SQLite database not found. Run `python main.py --demo` (or pass `--csv`) first.")
    st.stop()


@st.cache_data
def load_audit_data():
    results, kpis = run_audit_rules(DB_PATH, AUDIT_SQL_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        dept_ot_df = pd.read_sql_query(
            """
            SELECT
                p.fiscal_year,
                d.department_name,
                ROUND(SUM(p.base_salary), 2) AS base_salary,
                ROUND(SUM(p.overtime_pay), 2) AS overtime_pay,
                ROUND(SUM(p.total_compensation), 2) AS total_compensation
            FROM payroll_records p
            JOIN departments d ON p.department_id = d.department_id
            GROUP BY p.fiscal_year, d.department_name
            """,
            conn,
        )
    finally:
        conn.close()
    return results, kpis, dept_ot_df


audit_results, kpis, dept_ot_df = load_audit_data()

# Sidebar Filters
st.sidebar.header("Audit Filters")
all_depts = sorted(dept_ot_df["department_name"].unique().tolist())
selected_dept = st.sidebar.selectbox("Department", ["All Departments"] + all_depts)

all_years = sorted(dept_ot_df["fiscal_year"].unique().tolist(), reverse=True)
selected_year = st.sidebar.selectbox("Fiscal Year (Overtime Chart)", ["All Years"] + all_years)

# Top KPI Cards
c1, c2, c3, c4 = st.columns(4)
c1.metric("Records Audited", f"{kpis['total_records_audited']:,}")
c2.metric("Total Payroll Audited", f"${kpis['total_payroll_audited']:,.0f}")
c3.metric("Total Anomalies Flagged", f"{kpis['total_anomalies_flagged']:,}")
c4.metric("Financial Exposure at Risk", f"${kpis['total_dollar_exposure']:,.0f}")

st.divider()

# Chart: Overtime Spend by Department
st.subheader("Overtime Spend by Department")
chart_df = dept_ot_df.copy()
if selected_year != "All Years":
    chart_df = chart_df[chart_df["fiscal_year"] == selected_year]
if selected_dept != "All Departments":
    chart_df = chart_df[chart_df["department_name"] == selected_dept]

agg_chart = (
    chart_df.groupby("department_name", as_index=False)["overtime_pay"]
    .sum()
    .sort_values("overtime_pay", ascending=False)
    .head(15)
)
st.bar_chart(agg_chart.set_index("department_name")["overtime_pay"])

st.divider()

# Interactive Exception Explorer
st.subheader("Flagged High-Risk Employees & Audit Exceptions")
rule_labels = {
    "Rule 1: Overtime Abuse (OT > Base)": "overtime_abuse",
    "Rule 2: Unexplained Salary Spikes (>40% YoY)": "unexplained_salary_spikes",
    "Rule 3: Ghost / Anomalous Payroll": "ghost_anomalous_payroll",
    "Rule 4: Top 3 Earners & Dept Cost Share": "top_earners_cost_concentration",
    "Rule 5: Duplicate Payroll Postings": "duplicate_payroll_postings",
}
chosen_label = st.selectbox("Select Audit Rule", list(rule_labels.keys()))
exception_df = audit_results[rule_labels[chosen_label]].copy()

if selected_dept != "All Departments" and "department_name" in exception_df.columns:
    exception_df = exception_df[exception_df["department_name"] == selected_dept]

st.dataframe(exception_df, use_container_width=True, hide_index=True)