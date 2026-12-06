"""
SLA performance report (production phase P3): the numbers, and the same numbers as an Excel workbook and a PDF.

Pure Python (openpyxl and reportlab, no Django) so it is unit-tested directly. Input rows are plain dicts:
    code, category, department, ward, wardName, status, created_at, due_at, resolved_at,
    resolution_hours, escalation_level, rating, reopen_count
"""

import io
from collections import defaultdict

FINISHED = {"Resolved", "Closed"}


def _metrics(rows, now):
    total = len(rows)
    resolved = [r for r in rows if r["resolved_at"] is not None or r["status"] in FINISHED]
    on_time = [r for r in resolved if r["resolved_at"] is not None and r["resolved_at"] <= r["due_at"]]
    breached = [r for r in rows if (r["resolved_at"] or now) > r["due_at"]]
    hours = [r["resolution_hours"] for r in resolved if r["resolution_hours"] is not None]
    ratings = [r["rating"] for r in rows if r["rating"]]
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    return {
        "total": total, "resolved": len(resolved), "open": total - len(resolved),
        "onTime": len(on_time), "onTimePct": pct(len(on_time), len(resolved)),
        "breached": len(breached), "breachPct": pct(len(breached), total),
        "avgResolutionHours": round(sum(hours) / len(hours), 1) if hours else None,
        "level2": sum(1 for r in rows if r["escalation_level"] >= 2),
        "level3": sum(1 for r in rows if r["escalation_level"] >= 3),
        "reopened": sum(1 for r in rows if r["reopen_count"]),
        "ratings": len(ratings), "avgRating": round(sum(ratings) / len(ratings), 2) if ratings else None,
    }


def _grouped(rows, key, label, now):
    groups = defaultdict(list)
    for r in rows:
        groups[(r[key], r.get(label, r[key]))].append(r)
    out = [{"id": k, "name": name, **_metrics(g, now)} for (k, name), g in groups.items()]
    return sorted(out, key=lambda m: (-(m["breached"]), str(m["name"])))


def summarise(rows, *, now, start, end, title="SLA performance"):
    rows = [r for r in rows if r["status"] != "Merged"]  # merged reports are counted on their main complaint
    late = []
    for r in rows:
        finish = r["resolved_at"] or now
        if finish > r["due_at"]:
            late.append({"code": r["code"], "category": r.get("categoryName", r["category"]),
                         "department": r.get("departmentName", r["department"]), "ward": r["ward"],
                         "wardName": r.get("wardName", ""), "status": r["status"], "dueAt": r["due_at"].isoformat(),
                         "hoursLate": round((finish - r["due_at"]).total_seconds() / 3600, 1),
                         "level": r["escalation_level"]})
    late.sort(key=lambda b: -b["hoursLate"])
    return {
        "title": title, "from": start.isoformat(), "to": end.isoformat(), "generatedAt": now.isoformat(),
        "overall": _metrics(rows, now),
        "byDepartment": _grouped(rows, "department", "departmentName", now),
        "byCategory": _grouped(rows, "category", "categoryName", now),
        "byWard": _grouped(rows, "ward", "wardName", now),
        "breaches": late[:200],
    }


# ---------------------------------------------------------------- Excel
COLUMNS = [("Name", "name"), ("Complaints", "total"), ("Resolved", "resolved"), ("Open", "open"),
           ("On time", "onTime"), ("On time %", "onTimePct"), ("Breached", "breached"), ("Breach %", "breachPct"),
           ("Avg hours to fix", "avgResolutionHours"), ("Escalated L2+", "level2"), ("Escalated L3", "level3"),
           ("Reopened", "reopened"), ("Avg rating", "avgRating")]


def to_xlsx(report):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1F4E79")

    def sheet(ws, headers, rows):
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill = head, fill
        for row in rows:
            ws.append(row)
        for i, h in enumerate(headers, start=1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = max(12, len(h) + 4)
        ws.freeze_panes = "A2"

    ws = wb.active
    ws.title = "Summary"
    ws.append([report["title"]])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Period {report['from'][:10]} to {report['to'][:10]}", f"Generated {report['generatedAt'][:16]}"])
    ws.append([])
    for label, key in COLUMNS[1:]:
        ws.append([label, report["overall"][key]])
    ws.column_dimensions["A"].width = 28
    for name, key in [("Departments", "byDepartment"), ("Categories", "byCategory"), ("Wards", "byWard")]:
        sheet(wb.create_sheet(name), [c for c, _ in COLUMNS],
              [[m[k] for _, k in COLUMNS] for m in report[key]])
    sheet(wb.create_sheet("Breaches"),
          ["Complaint", "Category", "Department", "Ward", "Ward name", "Status", "Due", "Hours late", "Level"],
          [[b["code"], b["category"], b["department"], b["ward"], b["wardName"], b["status"], b["dueAt"][:16],
            b["hoursLate"], b["level"]] for b in report["breaches"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- PDF
def _fmt(v):
    return "–" if v is None else (f"{v:g}" if isinstance(v, float) else str(v))


def to_pdf(report, organisation="Greater Visakhapatnam Municipal Corporation"):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=report["title"])
    style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BBBBBB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F9")]),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ])

    def table(items, limit=None):
        data = [[c for c, _ in COLUMNS]] + [[_fmt(m[k]) for _, k in COLUMNS] for m in items[:limit]]
        t = Table(data, repeatRows=1)
        t.setStyle(style)
        return t

    o = report["overall"]
    story = [
        Paragraph(organisation, styles["Normal"]),
        Paragraph(report["title"], styles["Title"]),
        Paragraph(f"Period {report['from'][:10]} to {report['to'][:10]} · generated {report['generatedAt'][:16]}",
                  styles["Normal"]),
        Spacer(1, 6 * mm),
        Paragraph(f"{o['total']} complaints · {o['resolved']} resolved · {_fmt(o['onTimePct'])}% on time · "
                  f"{o['breached']} past deadline · {o['level3']} reached the commissioner · "
                  f"average rating {_fmt(o['avgRating'])}", styles["Heading3"]),
        Spacer(1, 4 * mm),
        Paragraph("By department", styles["Heading2"]), table(report["byDepartment"]),
        Spacer(1, 4 * mm),
        Paragraph("Wards with the most breaches (top 15)", styles["Heading2"]), table(report["byWard"], 15),
        Spacer(1, 4 * mm),
        Paragraph("By category", styles["Heading2"]), table(report["byCategory"]),
    ]
    if report["breaches"]:
        rows = [["Complaint", "Category", "Ward", "Status", "Hours late", "Level"]] + [
            [b["code"], b["category"], f"{b['ward']} {b['wardName']}", b["status"], _fmt(b["hoursLate"]),
             str(b["level"])] for b in report["breaches"][:25]]
        t = Table(rows, repeatRows=1)
        t.setStyle(style)
        story += [Spacer(1, 4 * mm), Paragraph("Longest overdue (top 25)", styles["Heading2"]), t]
    doc.build(story)
    return buf.getvalue()
