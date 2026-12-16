import argparse
from pathlib import Path
import random
import pandas as pd

from src.audit_engine import run_audit_rules
from src.etl_normalize import load_into_normalized_sqlite, standardize_raw_csv
from src.profiler import profile_dataframe
from src.report_generator import generate_audit_working_paper


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
SQL_DIR = BASE_DIR / "sql"


def generate_demo_dataset(demo_csv_path: Path) -> Path:
    """
    Generates a realistic synthetic SF Employee Compensation CSV (with embedded H2R
    anomalies across all 5 audit rules) so the pipeline can be tested immediately.
    """
    random.seed(42)
    departments = [
        ("POL", "Police", "Public Protection"),
        ("FIR", "Fire Department", "Public Protection"),
        ("MTA", "Municipal Transportation Agency", "Public Works, Transportation & Commerce"),
        ("DPH", "Public Health", "Community Health"),
        ("PUC", "Public Utilities Commission", "Public Works, Transportation & Commerce"),
        ("AIR", "Airport Commission", "Public Works, Transportation & Commerce"),
    ]
    roles = [
        "Police Officer 3",
        "Firefighter",
        "Transit Operator",
        "Registered Nurse",
        "Senior Engineer",
        "Stationary Engineer",
        "Administrative Analyst",
    ]

    rows = []
    for emp_idx in range(1, 501):
        emp_id = f"SF-{10000 + emp_idx}"
        emp_name = f"Employee_{emp_idx:04d}"
        dept_code, dept_name, org_group = random.choice(departments)
        job_title = random.choice(roles)
        base = round(random.uniform(75000, 165000), 2)

        for yr in [2022, 2023, 2024]:
            ot = round(base * random.uniform(0.02, 0.35), 2)
            other = round(random.uniform(1000, 8000), 2)
            benefits = round(base * 0.28, 2)
            curr_base = round(base * (1.03 ** (yr - 2022)), 2)

            # Inject Rule 1: Overtime Abuse (OT > Base)
            if emp_idx <= 12 and yr == 2024:
                ot = round(curr_base * random.uniform(1.15, 1.65), 2)

            # Inject Rule 2: >40% YoY Salary Spike without title change
            if 13 <= emp_idx <= 22 and yr == 2024:
                other = round(curr_base * 0.55, 2)

            total_comp = round(curr_base + ot + other + benefits, 2)
            rows.append(
                {
                    "Year": yr,
                    "Department Code": dept_code,
                    "Department": dept_name,
                    "Organization Group": org_group,
                    "Job": job_title,
                    "Employee Identifier": emp_id,
                    "Employee Name": emp_name,
                    "Salaries": curr_base,
                    "Overtime": ot,
                    "Other Salaries": other,
                    "Total Benefits": benefits,
                    "Total Compensation": total_comp,
                }
            )

    # Inject Rule 3: Ghost / Anomalous Payroll (Base <= 0 with OT or Benefits)
    for g_idx in range(1, 9):
        rows.append(
            {
                "Year": 2024,
                "Department Code": "DPH",
                "Department": "Public Health",
                "Organization Group": "Community Health",
                "Job": "Per Diem Nurse",
                "Employee Identifier": f"SF-9900{g_idx}",
                "Employee Name": f"Ghost_Record_{g_idx}",
                "Salaries": 0.0,
                "Overtime": round(random.uniform(4500, 18000), 2),
                "Other Salaries": 0.0,
                "Total Benefits": round(random.uniform(3200, 12000), 2),
                "Total Compensation": 0.0,
            }
        )

    # Inject Rule 5: Duplicate Payroll Postings
    rows.extend([dict(rows[0]), dict(rows[15]), dict(rows[40])])

    demo_csv_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(demo_csv_path, index=False)
    return demo_csv_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run H2R Payroll & Overtime Audit Pipeline")
    parser.add_argument(
        "--csv",
        type=Path,
        default=DATA_DIR / "Employee_Compensation.csv",
        help="Path to raw DataSF or Kaggle SF Employee Compensation CSV",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Generate synthetic SF payroll sample data with injected anomalies and run pipeline",
    )
    args = parser.parse_args()

    csv_path: Path = args.csv
    if args.demo or not csv_path.exists():
        if not args.demo:
            print(f"[INFO] CSV not found at {csv_path}. Running in --demo mode with sample data...")
        csv_path = generate_demo_dataset(DATA_DIR / "demo_sf_compensation.csv")

    db_path = DATA_DIR / "h2r_payroll_audit.db"
    profile_csv_path = OUTPUT_DIR / "data_completeness_profile.csv"
    working_paper_path = OUTPUT_DIR / "H2R_Payroll_Audit_Working_Paper.xlsx"

    print(f"1. Standardizing raw payroll dataset: {csv_path.name}")
    standardized_df = standardize_raw_csv(csv_path)

    print("2. Running data completeness & sanity profiling...")
    profile_df = profile_dataframe(standardized_df, output_csv_path=profile_csv_path)

    print(f"3. Loading normalized 3NF tables into SQLite: {db_path.name}")
    table_counts = load_into_normalized_sqlite(
        standardized_df,
        db_path=db_path,
        schema_sql_path=SQL_DIR / "schema.sql",
    )
    print(f"   -> Loaded: {table_counts}")

    print("4. Executing 5 SQL H2R audit rules...")
    audit_results, kpis = run_audit_rules(
        db_path=db_path,
        audit_sql_path=SQL_DIR / "audit_queries.sql",
    )
    for item in kpis["rule_breakdown"]:
        print(
            f"   -> [{item['Rule ID']}] {item['Audit Rule']}: "
            f"{item['Flagged Records']} flags (${item['Dollar Exposure ($)']:,.2f})"
        )

    print(f"5. Exporting formatted Excel Audit Working Paper: {working_paper_path}")
    generate_audit_working_paper(
        output_xlsx_path=working_paper_path,
        kpis=kpis,
        audit_results=audit_results,
        profile_df=profile_df,
    )
    print("Pipeline complete.")


if __name__ == "__main__":
    main()