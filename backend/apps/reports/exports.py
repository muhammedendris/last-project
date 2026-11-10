"""Small, dependency-light XLSX/PDF exporters for the reports module."""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from textwrap import wrap

import xlsxwriter

from . import services


REPORT_DEFINITIONS = {
    "project-progress": (
        "Project Progress",
        services.project_progress_report,
        (("Code", "code"), ("Project", "name"), ("Status", "status"),
         ("Progress %", "progress_percent"), ("Start", "start_date"), ("End", "end_date")),
    ),
    "budget-variance": (
        "Budget and Expense",
        services.budget_variance_report,
        (("Project", "project"), ("Planned", "planned"), ("Actual", "actual"),
         ("Variance", "variance"), ("Used %", "used_percent")),
    ),
    "workforce-attendance": (
        "Workforce Attendance",
        services.workforce_attendance_report,
        (("Project", "project"), ("Worker", "worker"), ("Days", "total_days"),
         ("Present", "present_days"), ("Absent", "absent_days"),
         ("Late", "late_days"), ("Attendance %", "attendance_rate")),
    ),
    "material-stock": (
        "Material Stock",
        services.material_stock_report,
        (("Material", "name"), ("Unit", "unit"), ("Balance", "balance"),
         ("Minimum", "min_threshold"), ("Issued", "issued_quantity"),
         ("Low Stock", "below_threshold")),
    ),
    "project-performance": (
        "Overall Project Performance",
        services.project_performance_report,
        (("Code", "code"), ("Project", "project"), ("Progress %", "progress_percent"),
         ("Budget Used %", "budget_used_percent"), ("Attendance %", "attendance_rate"),
         ("Milestones Overdue", "milestones_overdue"),
         ("Material Issued", "material_issued"), ("Status", "performance_status")),
    ),
}


def build_report(user, report_type, filters):
    title, service, columns = REPORT_DEFINITIONS[report_type]
    return title, columns, service(user, filters)


def _plain(value):
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return value


def render_xlsx(title, columns, rows):
    output = BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    worksheet = workbook.add_worksheet("Report")
    title_format = workbook.add_format({"bold": True, "font_size": 16, "font_color": "#185FA5"})
    head_format = workbook.add_format({"bold": True, "bg_color": "#EAF2F8", "border": 1})
    worksheet.write(0, 0, title, title_format)
    for column_index, (label, _key) in enumerate(columns):
        worksheet.write(2, column_index, label, head_format)
    for row_index, row in enumerate(rows, start=3):
        for column_index, (_label, key) in enumerate(columns):
            worksheet.write(row_index, column_index, _plain(row.get(key)))
    for column_index, (label, key) in enumerate(columns):
        width = max([len(label)] + [len(str(_plain(row.get(key)))) for row in rows[:100]])
        worksheet.set_column(column_index, column_index, min(max(width + 2, 12), 34))
    worksheet.freeze_panes(3, 0)
    worksheet.autofilter(2, 0, max(2, len(rows) + 2), len(columns) - 1)
    workbook.close()
    return output.getvalue()


def _pdf_escape(value):
    return str(value).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_pdf(title, columns, rows):
    """Render a compact text report as a valid multi-page PDF."""
    lines = [title, "", " | ".join(label for label, _key in columns), "-" * 110]
    for row in rows:
        line = " | ".join(str(_plain(row.get(key))) for _label, key in columns)
        lines.extend(wrap(line, width=110, subsequent_indent="  ") or [""])
    if not rows:
        lines.append("No data available for the selected filters.")

    pages = [lines[index:index + 48] for index in range(0, len(lines), 48)] or [[]]
    objects = [None, None, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    page_refs = []
    for page_lines in pages:
        content = "BT /F1 9 Tf 36 806 Td 13 TL " + " ".join(
            f"({_pdf_escape(line)}) Tj T*" for line in page_lines
        ) + " ET"
        page_number = len(objects) + 1
        content_number = page_number + 1
        page_refs.append(f"{page_number} 0 R")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_number} 0 R >>".encode()
        )
        stream = content.encode("latin-1", errors="replace")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")

    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(page_refs)}] /Count {len(pages)} >>".encode()
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode())
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF".encode()
    )
    return bytes(pdf)
