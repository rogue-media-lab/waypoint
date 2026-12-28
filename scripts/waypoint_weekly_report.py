#!/usr/bin/env python3
"""waypoint_weekly_report.py — DB-driven weekly hours report.

Reads completed jobs in the current work week (Mon-Sat, same window as
`vehicle_db.py weekly`) straight from vehicle_data.db, groups them by day,
and renders a clean single-page PDF with reportlab.

Run under the documents env (reportlab lives there):
    PY="$(hermes pm environment documents --extra documents --extra documents-pdf)"
    "$PY" waypoint_weekly_report.py [--out PATH]

No values are hardcoded: vehicles, descriptions, labor hours and the week
window all come from the database / the shared work_week_window() logic.
"""
import sys
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wp_paths import DB_PATH  # noqa: E402

# --- reportlab (available only under the documents env) ---
from reportlab.lib.pagesizes import letter  # noqa: E402
from reportlab.lib.units import inch  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle  # noqa: E402
from reportlab.lib.enums import TA_LEFT  # noqa: E402
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,  # noqa: E402
                                TableStyle, HRFlowable, KeepTogether)

ACCENT = colors.HexColor("#1a3c5e")
LIGHT = colors.HexColor("#f2f5f8")
GREY = colors.HexColor("#666666")
BORDER = colors.HexColor("#d8dfe6")

HOURS_GOAL = 27


def fmt_hours(h):
    """Hours as a decimal string, trailing zeros stripped (0.25 stays 0.25)."""
    s = f"{h:.2f}".rstrip("0").rstrip(".")
    return s or "0"


def work_week_window(anchor=None):
    """Monday-Saturday window for the current work week (Sunday -> previous week).
    Mirrors vehicle_db.work_week_window() so the PDF can never drift from `weekly`.
    Pass `anchor` (a datetime) to render a specific week instead of the current one."""
    now = anchor if anchor is not None else datetime.now()
    dow = now.weekday()          # Mon=0, Sun=6
    days_back = 6 if dow == 6 else dow
    monday = now - timedelta(days=days_back)
    saturday = monday + timedelta(days=5)
    return monday, saturday


def parse_week_arg(args):
    """Optional --week YYYY-MM-DD: render the Mon-Sat week containing that date."""
    if "--week" in args:
        i = args.index("--week")
        return datetime.strptime(args[i + 1], "%Y-%m-%d")
    return None


def parse_out_arg(args):
    if "--out" in args:
        i = args.index("--out")
        return Path(args[i + 1])
    return Path.cwd() / "weekly_hours_report.pdf"


def fetch(week_start, week_end):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT j.job_number, j.description, j.time_in_minutes, j.labor_type,
               DATE(COALESCE(j.end_date, j.start_date)) AS job_date,
               v.year, v.make, v.model, v.vin
        FROM jobs j
        JOIN vehicles v ON v.id = j.vehicle_id
        WHERE j.status = 'complete'
          AND j.time_in_minutes IS NOT NULL
          AND j.time_in_minutes > 0
          AND DATE(COALESCE(j.end_date, j.start_date)) >= ?
          AND DATE(COALESCE(j.end_date, j.start_date)) <= ?
        ORDER BY job_date ASC, j.id ASC
    """, (week_start.strftime("%Y-%m-%d"), week_end.strftime("%Y-%m-%d"))).fetchall()
    conn.close()
    return rows


def group_by_day(rows):
    """list of {date, jobs:[{ref, vehicle, description, hours, is_hourly}], day_hours}"""
    by_day = {}
    order = []
    for r in rows:
        d = r["job_date"]
        if d not in by_day:
            by_day[d] = {"date": d, "jobs": [], "day_hours": 0.0}
            order.append(d)
        hours = (r["time_in_minutes"] or 0) / 60
        is_hourly = r["labor_type"] == "own"
        by_day[d]["jobs"].append({
            "ref": f"#{r['job_number']}",
            "vehicle": " ".join(str(x) for x in (r["year"], r["make"], r["model"]) if x),
            "description": r["description"],
            "hours": hours,
            "is_hourly": is_hourly,
        })
        if is_hourly:
            by_day[d]["day_hours"] += hours
    return [by_day[d] for d in order]


def build(days, out, week_start, week_end):
    styles = getSampleStyleSheet()
    title = ParagraphStyle("title", parent=styles["Title"], fontName="Helvetica-Bold",
                           fontSize=22, textColor=ACCENT, alignment=TA_LEFT,
                           spaceAfter=0, leading=26)
    subtitle = ParagraphStyle("subtitle", parent=styles["Normal"], fontName="Helvetica",
                              fontSize=11, textColor=GREY, spaceAfter=6)
    dayhead = ParagraphStyle("dayhead", parent=styles["Normal"], fontName="Helvetica-Bold",
                             fontSize=12, textColor=ACCENT, leading=14, spaceAfter=3)
    rowval = ParagraphStyle("rowval", parent=styles["Normal"], fontName="Helvetica",
                            fontSize=10, textColor=colors.black, leading=12)
    svc = ParagraphStyle("svc", parent=styles["Normal"], fontName="Helvetica",
                         fontSize=10, leading=13, spaceAfter=2)
    total = ParagraphStyle("total", parent=styles["Normal"], fontName="Helvetica-Bold",
                           fontSize=12, textColor=ACCENT, leading=15)

    doc = SimpleDocTemplate(str(out), pagesize=letter,
                            leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.7 * inch,
                            title="Weekly Hours Report")
    story = [Paragraph("WEEKLY HOURS REPORT", title),
             Paragraph(f"{week_start.strftime('%B %d')} &ndash; {week_end.strftime('%B %d, %Y')}"
                       f"  &nbsp;|&nbsp;  Technician: Mason Roberts", subtitle),
             HRFlowable(width="100%", thickness=2.2, color=ACCENT, spaceAfter=14)]

    grand_hours = 0.0
    for day in days:
        dt = datetime.strptime(day["date"], "%Y-%m-%d")
        head = [Paragraph(dt.strftime("%A, %B %d"), dayhead),
                Paragraph(f"{fmt_hours(day['day_hours'])} hr", dayhead)]
        rows = []
        for j in day["jobs"]:
            left = [Paragraph(f"<b>{j['ref']}</b> &nbsp; {j['vehicle']}", rowval),
                    Paragraph("&bull;&nbsp;" + j["description"], svc)]
            if j["is_hourly"]:
                grand_hours += j["hours"]
                amount = f"{fmt_hours(j['hours'])} hr"
            else:
                amount = "0 hr"
            rt = Table([[Paragraph(amount, rowval)]], colWidths=[0.85 * inch])
            rt.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]))
            rows.append([left, rt])

        jtbl = Table(rows, colWidths=[5.6 * inch, 0.85 * inch])
        jtbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LINEBELOW", (0, 0), (-1, -2), 0.5, BORDER),
        ]))

        outer = Table([[head], [jtbl]], colWidths=[6.5 * inch])
        outer.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
            ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(KeepTogether([outer, Spacer(1, 8)]))

    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", thickness=1, color=BORDER, spaceAfter=6))
    story.append(Table([[Paragraph("Total labor", total),
                         Paragraph(f"{fmt_hours(grand_hours)} hours", total)]],
                       colWidths=[5.6 * inch, 0.85 * inch], style=TableStyle([
                           ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)])))
    story.append(Spacer(1, 2))
    goal_note = (f"Weekly goal: {HOURS_GOAL} hr &nbsp;&mdash;&nbsp; "
                 f"{'met' if grand_hours >= HOURS_GOAL else 'not yet met'}")
    story.append(Paragraph(goal_note, subtitle))

    doc.build(story)
    return grand_hours


def main():
    out = parse_out_arg(sys.argv[1:])
    week_start, week_end = work_week_window(parse_week_arg(sys.argv[1:]))
    rows = fetch(week_start, week_end)
    if not rows:
        sys.exit(f"no completed jobs found for {week_start.strftime('%Y-%m-%d')} "
                 f"to {week_end.strftime('%Y-%m-%d')}")
    days = group_by_day(rows)
    total = build(days, out, week_start, week_end)
    print(f"wrote {out}  total={total:.1f}hr  days={len(days)}")


if __name__ == "__main__":
    main()