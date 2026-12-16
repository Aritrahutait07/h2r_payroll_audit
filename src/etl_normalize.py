import hashlib
from pathlib import Path
import sqlite3
import pandas as pd


# Maps both DataSF official export headers and Kaggle SF Salaries headers to canonical names
COLUMN_ALIASES = {
    "fiscal_year": ["year", "fiscal_year", "fiscal year"],
    "department_code": ["department code", "department_code", "dept_code"],
    "department_name": ["department", "department_name", "agency"],
    "organization_group": ["organization group", "organization_group", "org_group"],
    "union_name": ["union", "union_name"],
    "job_title": ["job", "job title", "jobtitle", "job_title"],
    "employee_id": ["employee identifier", "employee_id", "emp_id", "id"],
    "employee_name": ["employee name", "employeename", "employee_name", "name"],
    "base_salary": ["salaries", "basepay", "base_pay", "base_salary", "base salary"],
    "overtime_pay": ["overtime", "overtimepay", "overtime_pay", "overtime pay"],
    "other_pay": ["other salaries", "otherpay", "other_pay", "other pay"],
    "total_benefits": ["total benefits", "benefits", "total_benefits"],
    "total_compensation": [
        "total compensation",
        "totalpaybenefits",
        "total_pay_benefits",
        "total_compensation",
    ],
}


def standardize_raw_csv(csv_path: Path) -> pd.DataFrame:
    """
    Loads raw DataSF or Kaggle CSV, normalizes column names, cleans text fields,
    and coerces monetary columns safely.
    """
    raw_df = pd.read_csv(csv_path, low_memory=False)
    lower_lookup = {col.strip().lower(): col for col in raw_df.columns}

    mapped = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        found_col = next((lower_lookup[a] for a in aliases if a in lower_lookup), None)
        if found_col is not None:
            mapped[canonical] = raw_df[found_col]
        else:
            mapped[canonical] = pd.Series([None] * len(raw_df))

    df = pd.DataFrame(mapped)

    # Clean text fields
    text_defaults = {
        "department_code": "UNK",
        "department_name": "Unassigned Department",
        "organization_group": "General Government",
        "union_name": "Non-Union / Unspecified",
        "job_title": "Unspecified Role",
        "employee_name": "Anonymized Employee",
    }
    for col, default_val in text_defaults.items():
        df[col] = (
            df[col]
            .fillna(default_val)
            .astype(str)
            .str.strip()
            .str.replace(r"\s+", " ", regex=True)
        )
        df.loc[df[col].isin(["", "nan", "None", "Not Provided"]), col] = default_val

    # Clean fiscal_year
    df["fiscal_year"] = pd.to_numeric(df["fiscal_year"], errors="coerce").fillna(0).astype(int)
    df = df[df["fiscal_year"] > 0].copy()

    # Clean numeric compensation columns
    money_cols = [
        "base_salary",
        "overtime_pay",
        "other_pay",
        "total_benefits",
        "total_compensation",
    ]
    for col in money_cols:
        cleaned = (
            df[col]
            .astype(str)
            .str.replace("$", "", regex=False)
            .str.replace(",", "", regex=False)
            .str.strip()
        )
        df[col] = pd.to_numeric(cleaned, errors="coerce").fillna(0.0)

    # Recompute total_compensation if missing/zero while components exist
    component_sum = df["base_salary"] + df["overtime_pay"] + df["other_pay"] + df["total_benefits"]
    df.loc[df["total_compensation"] == 0, "total_compensation"] = component_sum

    # Ensure deterministic employee_id (supports datasets with or without Employee Identifier)
    raw_emp_id = df["employee_id"].fillna("").astype(str).str.strip()
    missing_id_mask = raw_emp_id.isin(["", "nan", "None", "0"])

    if missing_id_mask.any():
        surrogate_keys = (
            df.loc[missing_id_mask, "employee_name"].str.upper()
            + "|"
            + df.loc[missing_id_mask, "department_name"].str.upper()
        ).apply(lambda s: "EMP-" + hashlib.md5(s.encode("utf-8")).hexdigest()[:10].upper())
        raw_emp_id.loc[missing_id_mask] = surrogate_keys

    df["employee_id"] = raw_emp_id
    return df


def load_into_normalized_sqlite(df: pd.DataFrame, db_path: Path, schema_sql_path: Path) -> dict:
    """
    Splits standardized payroll DataFrame into 3 normalized SQLite tables:
    1. departments
    2. employees
    3. payroll_records
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = schema_sql_path.read_text(encoding="utf-8")

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(schema_sql)

        # 1. Populate departments table
        dept_df = (
            df[["department_code", "department_name", "organization_group"]]
            .drop_duplicates(subset=["department_name"])
            .sort_values("department_name")
            .reset_index(drop=True)
        )
        dept_df.to_sql("departments", conn, if_exists="append", index=False)

        dept_lookup = pd.read_sql_query(
            "SELECT department_id, department_name FROM departments", conn
        )
        dept_map = dict(zip(dept_lookup["department_name"], dept_lookup["department_id"]))

        # 2. Populate employees table (keep latest job_title & union per employee_id)
        emp_df = (
            df.sort_values("fiscal_year")
            .drop_duplicates(subset=["employee_id"], keep="last")[
                ["employee_id", "employee_name", "job_title", "union_name"]
            ]
            .rename(columns={"job_title": "latest_job_title"})
            .reset_index(drop=True)
        )
        emp_df.to_sql("employees", conn, if_exists="append", index=False)

        # 3. Populate payroll_records fact table
        fact_df = df.copy()
        fact_df["department_id"] = fact_df["department_name"].map(dept_map)

        fact_cols = [
            "employee_id",
            "department_id",
            "fiscal_year",
            "job_title",
            "base_salary",
            "overtime_pay",
            "other_pay",
            "total_benefits",
            "total_compensation",
        ]
        fact_df[fact_cols].to_sql("payroll_records", conn, if_exists="append", index=False)
        conn.commit()

        counts = {
            "departments": conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0],
            "employees": conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0],
            "payroll_records": conn.execute("SELECT COUNT(*) FROM payroll_records").fetchone()[0],
        }
        return counts
    finally:
        conn.close()