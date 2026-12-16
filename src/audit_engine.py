from pathlib import Path
import re
import sqlite3
import pandas as pd


def parse_named_sql_queries(sql_file_path: Path) -> dict[str, str]:
    """Parses `-- name: <rule_name>` blocks from sql/audit_queries.sql."""
    content = sql_file_path.read_text(encoding="utf-8")
    pattern = re.compile(r"--\s*name:\s*([a-zA-Z0-9_]+)\s*\n(.*?)(?=(?:\n--\s*={10,}|\Z))", re.DOTALL)
    queries = {}
    for match in pattern.finditer(content):
        name = match.group(1).strip()
        sql_text = match.group(2).strip().rstrip(";") + ";"
        queries[name] = sql_text
    return queries


def run_audit_rules(db_path: Path, audit_sql_path: Path) -> tuple[dict[str, pd.DataFrame], dict]:
    """
    Executes all 5 H2R SQL audit queries and computes executive summary KPIs.
    """
    queries = parse_named_sql_queries(audit_sql_path)
    conn = sqlite3.connect(db_path)

    try:
        results: dict[str, pd.DataFrame] = {}
        for rule_name, query in queries.items():
            results[rule_name] = pd.read_sql_query(query, conn)

        # Global audit scope metrics
        scope_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_records_audited,
                COUNT(DISTINCT employee_id) AS unique_employees_audited,
                COUNT(DISTINCT department_id) AS departments_audited,
                MIN(fiscal_year) AS min_year,
                MAX(fiscal_year) AS max_year,
                ROUND(SUM(total_compensation), 2) AS total_payroll_audited,
                ROUND(SUM(overtime_pay), 2) AS total_overtime_audited
            FROM payroll_records
            """
        ).fetchone()

        # Department-level aggregation for Executive Summary & Charts
        dept_summary_df = pd.read_sql_query(
            """
            SELECT
                d.department_name,
                COUNT(p.record_id) AS payroll_records,
                ROUND(SUM(p.base_salary), 2) AS total_base_salary,
                ROUND(SUM(p.overtime_pay), 2) AS total_overtime_pay,
                ROUND(SUM(p.total_benefits), 2) AS total_benefits,
                ROUND(SUM(p.total_compensation), 2) AS total_compensation,
                ROUND(
                    SUM(CASE WHEN p.base_salary > 0 AND p.overtime_pay > p.base_salary
                        THEN (p.overtime_pay - p.base_salary) ELSE 0 END), 2
                ) AS excess_ot_exposure
            FROM payroll_records p
            JOIN departments d ON p.department_id = d.department_id
            GROUP BY d.department_name
            ORDER BY total_overtime_pay DESC
            """,
            conn,
        )

        # Calculate rule-by-rule flag counts and dollar exposure at risk
        ot_df = results.get("overtime_abuse", pd.DataFrame())
        spike_df = results.get("unexplained_salary_spikes", pd.DataFrame())
        ghost_df = results.get("ghost_anomalous_payroll", pd.DataFrame())
        top_df = results.get("top_earners_cost_concentration", pd.DataFrame())
        dup_df = results.get("duplicate_payroll_postings", pd.DataFrame())

        ot_exposure = float(ot_df["excess_overtime_exposure"].sum()) if not ot_df.empty else 0.0
        spike_exposure = float(spike_df["yoy_dollar_increase"].sum()) if not spike_df.empty else 0.0
        ghost_exposure = float(ghost_df["anomalous_payout_exposure"].sum()) if not ghost_df.empty else 0.0
        dup_exposure = float(dup_df["potential_duplicate_exposure"].sum()) if not dup_df.empty else 0.0

        total_anomalies = len(ot_df) + len(spike_df) + len(ghost_df) + len(dup_df)
        total_exposure = round(ot_exposure + spike_exposure + ghost_exposure + dup_exposure, 2)

        kpis = {
            "total_records_audited": scope_row[0],
            "unique_employees_audited": scope_row[1],
            "departments_audited": scope_row[2],
            "fiscal_year_range": f"{scope_row[3]} - {scope_row[4]}",
            "total_payroll_audited": scope_row[5] or 0.0,
            "total_overtime_audited": scope_row[6] or 0.0,
            "total_anomalies_flagged": total_anomalies,
            "total_dollar_exposure": total_exposure,
            "rule_breakdown": [
                {
                    "Rule ID": "H2R-01",
                    "Audit Rule": "Overtime Abuse (OT > Base Salary)",
                    "Flagged Records": len(ot_df),
                    "Dollar Exposure ($)": round(ot_exposure, 2),
                    "Tab Name": "1_Overtime_Abuse",
                },
                {
                    "Rule ID": "H2R-02",
                    "Audit Rule": "Unexplained YoY Salary Spikes (>40%, Same Title)",
                    "Flagged Records": len(spike_df),
                    "Dollar Exposure ($)": round(spike_exposure, 2),
                    "Tab Name": "2_YoY_Salary_Spikes",
                },
                {
                    "Rule ID": "H2R-03",
                    "Audit Rule": "Ghost / Anomalous Payroll (Base <= 0 w/ OT or Benefits)",
                    "Flagged Records": len(ghost_df),
                    "Dollar Exposure ($)": round(ghost_exposure, 2),
                    "Tab Name": "3_Ghost_Anomalies",
                },
                {
                    "Rule ID": "H2R-04",
                    "Audit Rule": "Top 3 Earners & Dept Cost Concentration (Latest FY)",
                    "Flagged Records": len(top_df),
                    "Dollar Exposure ($)": 0.0,
                    "Tab Name": "4_Top_Earners_Dept_Share",
                },
                {
                    "Rule ID": "H2R-05",
                    "Audit Rule": "Duplicate Payroll Postings (Same Emp/Job/Year)",
                    "Flagged Records": len(dup_df),
                    "Dollar Exposure ($)": round(dup_exposure, 2),
                    "Tab Name": "5_Duplicate_Postings",
                },
            ],
            "dept_summary": dept_summary_df,
        }

        return results, kpis
    finally:
        conn.close()