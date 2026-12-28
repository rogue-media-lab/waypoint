#!/usr/bin/env python3
"""waypoint_daily_report.py — DB-driven daily job completion report.

Reads jobs completed on a given (or today's) date straight from vehicle_data.db,
groups them by vehicle, and renders a clean single-page PDF with reportlab.

Run under the documents env (reportlab lives there):
    PY="$(hermes pm environment documents --extra documents --extra documents-pdf)"
    "$PY" waypoint_daily_report.py [YYYY-MM-DD] [--out PATH]

No values are hardcoded: vehicles, descriptions, labor hours and notes all come
from the database.
"""
import sys
import sqlite3
from datetime import datetime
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
                                TableStyle, HRFlowable)

ACCENT = colors.HexColor("#1a3c5e")
LIGHT = colors.HexColor("#f2f5f8")
GREY = colors.HexColor("#666666")
BORDER = colors.HexColor("#d8dfe6")


def fmt_hours(h):
    """Hours as a decimal string, trailing zeros stripped (0.25 stays 0.25)."""
    s = f"{h:.2f}".rstrip("0").rstrip(".")
    return s or "0"


def parse_date_arg(args):
    for a in args:
        if a.startswith("--"):
            continue
        try:
            return datetime.strptime(a, "%Y-%m-%d")
        except ValueError:
            sys.exit(f"bad date {a!r}; use YYYY-MM-DD")
    return datetime.now()


def parse_out_arg(args):
    if "--out" in args:
        i = args.index("--out")
        return Path(args[i + 1])
    return Path.cwd() / "daily_completion_report.pdf"


def fetch(date):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.execute("""
        SELECT j.job_number, j.description, j.time_in_minutes, j.labor_type,
               j.notes, j.start_date, j.end_date,
               v.year, v.make, v.model, v.trim, v.engine_size, v.vin, v.mileage_in,
               v.id AS vehicle_id
        FROM jobs j
        JOIN vehicles v ON v.id = j.vehicle_id
        WHERE j.status = 'complete' AND date(j.end_date) = ?
        ORDER BY v.id, j.end_date, j.job_number
    """, (date.strftime("%Y-%m-%d"),))
    rows = cur.fetchall()
    conn.close()
    return rows


def note_lines(raw_notes):
    """Return note lines worth showing: skip the [audit] bracket entries."""
    out = []
    if not raw_notes:
        return out
    for line in str(raw_notes).splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("["):  # audit entry like [2026-12-23: time ...]
            continue
        out.append(line)
    return out


def group_by_vehicle(rows):
    """list of {header, vin, mileage, jobs:[{ref, lines, hours, is_hourly}]}"""
    by_id = {}
    order = []
    for r in rows:
        vid = r["vehicle_id"]
        if vid not in by_id:
            header = " ".join(str(x) for x in (r["year"], r["make"], r["model"]) if x)
            if r["trim"]:
                header += f" ({r['trim']}, {r['engine_size']})"
            elif r["engine_size"]:
                header += f" ({r['engine_size']})"
            by_id[vid] = {
                "header": header,
                "vin": r["vin"],
                "mileage": r["mileage_in"],
                "jobs": [],
            }
            order.append(vid)
        job = {
            "ref": f"#{r['job_number']}",
            "description": r["description"],
            "hours": r["time_in_minutes"] / 60 if r["time_in_minutes"] else 0.0,
            "is_hourly": r["labor_type"] == "own",
            "notes": note_lines(r["notes"]),
        }
        by_id[vid]["jobs"].append(job)
    return [by_id[v] for v in order]


def build(vehicles, out, date):
    styles = getSampleStyleSheet()
    title = ParagraphStyle("title", parent=styles["Title"], fontName="Helvetica-Bold",
                           fontSize=22, textColor=ACCENT, alignment=TA_LEFT,
                           spaceAfter=0, leading=26)
    subtitle = ParagraphStyle("subtitle", parent=styles["Normal"], fontName="Helvetica",
                              fontSize=11, textColor=GREY, spaceAfter=6)
    veh = ParagraphStyle("veh", parent=styles["Normal"], fontName="Helvetica-Bold",
                         fontSize=12, textColor=ACCENT, leading=14, spaceAfter=3)
    vcap = ParagraphStyle("vcap", parent=styles["Normal"], fontName="Helvetica",
                          fontSize=9, textColor=GREY, leading=12)
    rowlabel = ParagraphStyle("rowlabel", parent=styles["Normal"], fontName="Helvetica-Bold",
                              fontSize=9, textColor=GREY, leading=12)
    rowval = ParagraphStyle("rowval", parent=styles["Normal"], fontName="Helvetica",
                            fontSize=10, textColor=colors.black, leading=12)
    svc = ParagraphStyle("svc", parent=styles["Normal"], fontName="Helvetica",
                         fontSize=10, leading=13, spaceAfter=2)
    total = ParagraphStyle("total", parent=styles["Normal"], fontName="Helvetica-Bold",
                           fontSize=12, textColor=ACCENT, leading=15)

    doc = SimpleDocTemplate(str(out), pagesize=letter,
                            leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.7 * inch,
                            title="Daily Job Completion Report")
    story = [Paragraph("DAILY JOB COMPLETION REPORT", title),
             Paragraph(f"{date.strftime('%B %d, %Y')}  &nbsp;|&nbsp;  Technician: Mason Roberts", subtitle),
             HRFlowable(width="100%", thickness=2.2, color=ACCENT, spaceAfter=14)]

    grand_hours = 0.0
    for v in vehicles:
        head = [Paragraph(v["header"], veh)]
        cap = "VIN: " + (v["vin"] or "")
        if v["mileage"]:
            cap += f"  |  Mileage: {v['mileage']:,} mi"
        head.append(Paragraph(cap, vcap))

        rows = []
        for j in v["jobs"]:
            left = [Paragraph(f"<b>{j['ref']}</b>", rowval),
                    Paragraph("&bull;&nbsp;" + j["description"], svc)]
            for n in j["notes"]:
                left.append(Paragraph("&bull;&nbsp;" + n, svc))
            if j["is_hourly"]:
                grand_hours += j["hours"]
                amount = f"{fmt_hours(j['hours'])} hr"
            else:
                amount = "0 hr"
            rt = Table([[Paragraph("<b>Labor</b>", rowlabel)],
                        [Paragraph(amount, rowval)]], colWidths=[0.85 * inch])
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
        story.append(outer)
        story.append(Spacer(1, 8))

    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", thickness=1, color=BORDER, spaceAfter=6))
    story.append(Table([[Paragraph("Total labor", total),
                         Paragraph(f"{fmt_hours(grand_hours)} hours", total)]],
                       colWidths=[5.6 * inch, 0.85 * inch], style=TableStyle([
                           ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)])))

    doc.build(story)
    return grand_hours


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--out")]
    date = parse_date_arg(args)
    out = parse_out_arg(sys.argv[1:])
    rows = fetch(date)
    if not rows:
        sys.exit(f"no completed jobs found for {date.strftime('%Y-%m-%d')}")
    vehicles = group_by_vehicle(rows)
    total = build(vehicles, out, date)
    print(f"wrote {out}  total={total:.1f}hr  vehicles={len(vehicles)}")


if __name__ == "__main__":
    main()