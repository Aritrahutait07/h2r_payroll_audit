from datetime import datetime
from pathlib import Path
import openpyxl
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd


HEADER_FILL = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="2C5282", end_color="2C5282", fill_type="solid")
ZEBRA_FILL = PatternFill(start_color="F4F7FA", end_color="F4F7FA", fill_type="solid")
KPI_ACCENT_FILL = PatternFill(start_color="EBF3FA", end_color="EBF3FA", fill_type="solid")

HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=16, bold=True, color="1B365D")
SECTION_FONT = Font(name="Calibri", size=12, bold=True, color="1B365D")
BODY_FONT = Font(name="Calibri", size=10, color="1A202C")
BOLD_BODY_FONT = Font(name="Calibri", size=10, bold=True, color="1A202C")

THIN_BORDER = Border(
    left=Side(style="thin", color="D1D5DB"),
    right=Side(style="thin", color="D1D5DB"),
    top=Side(style="thin", color="D1D5DB"),
    bottom=Side(style="thin", color="D1D5DB"),
)

CURRENCY_KEYWORDS = (
    "salary",
    "pay",
    "comp",
    "benefits",
    "exposure",
    "increase",
    "payroll",
)
PCT_KEYWORDS = ("pct", "share")


def _auto_fit_columns(ws, max_width: int = 42) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        best_len = 10
        for cell in col:
            val_str = str(cell.value or "")
            if len(val_str) > best_len:
                best_len = len(val_str)
        ws.column_dimensions[col_letter].width = min(best_len + 4, max_width)


def _write_styled_dataframe(ws, df: pd.DataFrame, start_row: int = 1) -> None:
    if df.empty:
        ws.cell(row=start_row, column=1, value="No exceptions flagged for this audit rule.").font = BODY_FONT
        return

    # Headers
    for c_idx, col_name in enumerate(df.columns, start=1):
        pretty_header = col_name.replace("_", " ").title()
        cell = ws.cell(row=start_row, column=c_idx, value=pretty_header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[start_row].height = 26

    # Data Rows
    for r_offset, row_vals in enumerate(df.itertuples(index=False), start=1):
        curr_row = start_row + r_offset
        fill = ZEBRA_FILL if r_offset % 2 == 0 else PatternFill(fill_type=None)

        for c_idx, (col_name, val) in enumerate(zip(df.columns, row_vals), start=1):
            cell = ws.cell(row=curr_row, column=c_idx, value=val)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if fill.fill_type:
                cell.fill = fill

            col_lower = col_name.lower()
            if isinstance(val, (int, float)):
                if any(k in col_lower for k in PCT_KEYWORDS):
                    cell.number_format = '0.00"%"'
                elif any(k in col_lower for k in CURRENCY_KEYWORDS):
                    cell.number_format = "$#,##0.00"
                elif "year" in col_lower or "id" in col_lower or "rank" in col_lower or "count" in col_lower:
                    cell.number_format = "0"
                else:
                    cell.number_format = "#,##0.00"

    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    ws.auto_filter.ref = f"A{start_row}:{get_column_letter(len(df.columns))}{start_row + len(df)}"
    _auto_fit_columns(ws)


def generate_audit_working_paper(
    output_xlsx_path: Path,
    kpis: dict,
    audit_results: dict[str, pd.DataFrame],
    profile_df: pd.DataFrame,
) -> Path:
    """
    Creates an executive-ready Excel Audit Working Paper with:
    - Executive Summary (KPIs, Rule Exposure Matrix, Top Overtime Departments Chart)
    - 5 Dedicated Audit Exception Tabs
    - Data Completeness Profiling Tab
    """
    output_xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()

    # ------------------------------------------------------------------------
    # TAB 1: EXECUTIVE SUMMARY
    # ------------------------------------------------------------------------
    ws_exec = wb.active
    ws_exec.title = "Executive_Summary"
    ws_exec.views.sheetView[0].showGridLines = True

    ws_exec["A1"] = "HIRE-TO-RETIRE (H2R) PAYROLL & OVERTIME AUDIT WORKING PAPER"
    ws_exec["A1"].font = TITLE_FONT
    ws_exec["A2"] = (
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | "
        f"Audit Period: {kpis['fiscal_year_range']} | Source: SF Employee Compensation"
    )
    ws_exec["A2"].font = Font(name="Calibri", size=10, italic=True, color="4A5568")

    # Section A: Key Audit Metrics
    ws_exec["A4"] = "1. AUDIT SCOPE & FINANCIAL EXPOSURE SUMMARY"
    ws_exec["A4"].font = SECTION_FONT

    kpi_rows = [
        ("Total Payroll Records Audited", kpis["total_records_audited"], "#,##0"),
        ("Unique Employees Audited", kpis["unique_employees_audited"], "#,##0"),
        ("Departments Audited", kpis["departments_audited"], "#,##0"),
        ("Total Gross Compensation Audited ($)", kpis["total_payroll_audited"], "$#,##0.00"),
        ("Total Overtime Spend Audited ($)", kpis["total_overtime_audited"], "$#,##0.00"),
        ("Total Audit Exceptions Flagged", kpis["total_anomalies_flagged"], "#,##0"),
        ("Total Financial Exposure at Risk ($)", kpis["total_dollar_exposure"], "$#,##0.00"),
    ]

    for idx, (label, val, num_fmt) in enumerate(kpi_rows, start=5):
        c_lbl = ws_exec.cell(row=idx, column=1, value=label)
        c_val = ws_exec.cell(row=idx, column=2, value=val)
        c_lbl.font = BOLD_BODY_FONT
        c_lbl.fill = KPI_ACCENT_FILL
        c_lbl.border = THIN_BORDER
        c_val.font = BOLD_BODY_FONT
        c_val.number_format = num_fmt
        c_val.alignment = Alignment(horizontal="right")
        c_val.border = THIN_BORDER

    # Section B: Audit Rules Breakdown Table
    ws_exec["A14"] = "2. SQL AUDIT RULES EXCEPTION MATRIX"
    ws_exec["A14"].font = SECTION_FONT

    rules_df = pd.DataFrame(kpis["rule_breakdown"])
    for c_idx, col_name in enumerate(rules_df.columns, start=1):
        cell = ws_exec.cell(row=15, column=c_idx, value=col_name)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = THIN_BORDER

    for r_offset, row_vals in enumerate(rules_df.itertuples(index=False), start=1):
        r_num = 15 + r_offset
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws_exec.cell(row=r_num, column=c_idx, value=val)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c_idx == 3:
                cell.number_format = "#,##0"
            elif c_idx == 4:
                cell.number_format = "$#,##0.00"

    # Section C: Top 10 Departments by Overtime Spend + Embedded Chart
    ws_exec["A23"] = "3. TOP 10 DEPARTMENTS BY OVERTIME SPEND"
    ws_exec["A23"].font = SECTION_FONT

    dept_top10 = kpis["dept_summary"].head(10).copy()
    dept_cols = [
        "department_name",
        "payroll_records",
        "total_base_salary",
        "total_overtime_pay",
        "total_compensation",
        "excess_ot_exposure",
    ]
    dept_top10 = dept_top10[dept_cols]

    for c_idx, col_name in enumerate(dept_top10.columns, start=1):
        cell = ws_exec.cell(row=24, column=c_idx, value=col_name.replace("_", " ").title())
        cell.fill = SUBHEADER_FILL
        cell.font = HEADER_FONT
        cell.border = THIN_BORDER

    for r_offset, row_vals in enumerate(dept_top10.itertuples(index=False), start=1):
        r_num = 24 + r_offset
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws_exec.cell(row=r_num, column=c_idx, value=val)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c_idx == 2:
                cell.number_format = "#,##0"
            elif c_idx >= 3:
                cell.number_format = "$#,##0.00"

    if not dept_top10.empty:
        chart = BarChart()
        chart.type = "col"
        chart.style = 10
        chart.title = "Top Departments by Overtime Spend ($)"
        chart.y_axis.title = "Overtime Pay ($)"
        chart.x_axis.title = "Department"
        data_ref = Reference(ws_exec, min_col=4, min_row=24, max_row=24 + len(dept_top10))
        cats_ref = Reference(ws_exec, min_col=1, min_row=25, max_row=24 + len(dept_top10))
        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        chart.legend = None
        chart.width = 18
        chart.height = 10
        ws_exec.add_chart(chart, "G4")

    _auto_fit_columns(ws_exec, max_width=46)

    # ------------------------------------------------------------------------
    # TABS 2 - 6: INDIVIDUAL SQL AUDIT EXCEPTION WORKSHEETS
    # ------------------------------------------------------------------------
    tab_mapping = [
        ("overtime_abuse", "1_Overtime_Abuse"),
        ("unexplained_salary_spikes", "2_YoY_Salary_Spikes"),
        ("ghost_anomalous_payroll", "3_Ghost_Anomalies"),
        ("top_earners_cost_concentration", "4_Top_Earners_Dept_Share"),
        ("duplicate_payroll_postings", "5_Duplicate_Postings"),
    ]

    for rule_key, tab_title in tab_mapping:
        ws = wb.create_sheet(title=tab_title)
        rule_df = audit_results.get(rule_key, pd.DataFrame())
        _write_styled_dataframe(ws, rule_df, start_row=1)

    # ------------------------------------------------------------------------
    # TAB 7: DATA COMPLETENESS PROFILING
    # ------------------------------------------------------------------------
    ws_prof = wb.create_sheet(title="6_Data_Completeness")
    _write_styled_dataframe(ws_prof, profile_df, start_row=1)

    wb.save(output_xlsx_path)
    return output_xlsx_path