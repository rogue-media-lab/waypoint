#!/usr/bin/env python3
"""waypoint_job_report.py — DB-driven single-job service completion report.

Pulls one completed job (by #number or id:N) straight from vehicle_data.db and
renders a clean one-page completion report. No values are hardcoded.

Run under the documents env (reportlab lives there):
    PY="$(hermes pm environment documents --extra documents --extra documents-pdf)"
    "$PY" waypoint_job_report.py "#278" [--out PATH]
"""
import sys
import sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wp_paths import DB_PATH  # noqa: E402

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


def resolve_job_ref(ref):
    """Return (job_id, job_number) from '#N' or 'id:N'."""
    if ref.startswith("#"):
        n = ref[1:]
        conn = sqlite3.connect(DB_PATH)
        cur = conn.execute("SELECT id FROM jobs WHERE job_number=?", (n,))
        rows = cur.fetchall()
        conn.close()
        if len(rows) != 1:
            sys.exit(f"job number {n} matched {len(rows)} jobs; use id:<id>")
        return rows[0][0], n
    if ref.startswith("id:"):
        jid = ref[3:]
        conn = sqlite3.connect(DB_PATH)
        cur = conn.execute("SELECT job_number FROM jobs WHERE id=?", (jid,))
        row = cur.fetchone()
        conn.close()
        if not row:
            sys.exit(f"no job with id {jid}")
        return int(jid), row[0]
    sys.exit(f"job ref must be #number or id:N, got {ref!r}")


def fetch(job_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.execute("""
        SELECT j.*, v.year, v.make, v.model, v.trim, v.engine_size, v.vin,
               v.mileage_in
        FROM jobs j JOIN vehicles v ON v.id = j.vehicle_id
        WHERE j.id = ?
    """, (job_id,))
    j = cur.fetchone()
    conn.close()
    if not j:
        sys.exit(f"no job with id {job_id}")
    return j


def work_lines(job):
    """Description split into clean bullets, plus non-audit note lines."""
    lines = []
    desc = (job["description"] or "").strip()
    if desc:
        for part in [p.strip() for p in desc.split(",") if p.strip()]:
            lines.append(part[0].upper() + part[1:] if part else part)
    if job["notes"]:
        for note in str(job["notes"]).splitlines():
            note = note.strip()
            if note and not note.startswith("["):
                lines.append(note)
    return lines


def labor_display(job):
    if job["labor_type"] == "own" and job["time_in_minutes"]:
        return f"{fmt_hours(job['time_in_minutes'] / 60)} hours"
    if job["booked_minutes"]:
        return f"{fmt_hours(job['booked_minutes'] / 60)} hours (booked)"
    return "—"


def build(job, out):
    styles = getSampleStyleSheet()
    title = ParagraphStyle("title", parent=styles["Title"], fontName="Helvetica-Bold",
                           fontSize=22, textColor=ACCENT, alignment=TA_LEFT,
                           spaceAfter=0, leading=26)
    subtitle = ParagraphStyle("subtitle", parent=styles["Normal"], fontName="Helvetica",
                              fontSize=11, textColor=GREY, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName="Helvetica-Bold",
                        fontSize=13, textColor=ACCENT, spaceBefore=14, spaceAfter=6)
    label = ParagraphStyle("label", parent=styles["Normal"], fontName="Helvetica-Bold",
                           fontSize=10, textColor=GREY, leading=14)
    value = ParagraphStyle("value", parent=styles["Normal"], fontName="Helvetica",
                           fontSize=10.5, textColor=colors.black, leading=14)
    svc = ParagraphStyle("svc", parent=styles["Normal"], fontName="Helvetica",
                         fontSize=11, textColor=colors.black, leading=16, spaceAfter=4)

    doc = SimpleDocTemplate(str(out), pagesize=letter,
                            leftMargin=0.85 * inch, rightMargin=0.85 * inch,
                            topMargin=0.75 * inch, bottomMargin=0.7 * inch,
                            title="Service Completion Report")

    end = job["end_date"] or ""
    date_str = end[:10] if end else ""

    story = [Paragraph("SERVICE COMPLETION REPORT", title),
             Paragraph("Vehicle maintenance and repair record", subtitle),
             HRFlowable(width="100%", thickness=2.2, color=ACCENT, spaceAfter=16)]

    meta = Table([
        [Paragraph("<b>Date completed:</b>", label), Paragraph(date_str, value),
         Paragraph("<b>Job:</b>", label), Paragraph(f"#{job['job_number']}", value)],
    ], colWidths=[1.35 * inch, 2.0 * inch, 0.7 * inch, 1.2 * inch])
    meta.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(meta)
    story.append(Spacer(1, 14))

    story.append(Paragraph("Vehicle", h2))
    header = " ".join(str(x) for x in (job["year"], job["make"], job["model"]) if x)
    if job["trim"]:
        header += f" {job['trim']}"
    vdata = [
        [Paragraph("Year / Make / Model", label), Paragraph(header, value)],
        [Paragraph("VIN", label), Paragraph(job["vin"] or "—", value)],
        [Paragraph("Engine", label), Paragraph(job["engine_size"] or "—", value)],
    ]
    mileage = job["mileage_at_service"] or job["mileage_in"]
    if mileage:
        vdata.insert(2, [Paragraph("Mileage", label), Paragraph(f"{mileage:,} mi", value)])
    vtbl = Table(vdata, colWidths=[1.9 * inch, 4.6 * inch])
    vtbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ] + [("LINEBELOW", (0, i), (-1, i), 0.5, BORDER) for i in range(len(vdata) - 1)]))
    story.append(vtbl)

    story.append(Paragraph("Work Performed", h2))
    for line in work_lines(job):
        story.append(Paragraph("&bull;&nbsp;&nbsp;" + line, svc))

    story.append(Paragraph("Labor", h2))
    story.append(Paragraph(labor_display(job), svc))

    story.append(Spacer(1, 28))
    sig = Table([
        [Paragraph("<b>Technician:</b>", label), Paragraph("Mason Roberts", value),
         Paragraph("<b>Signature:</b>", label), Paragraph("", value)],
    ], colWidths=[1.1 * inch, 1.9 * inch, 1.0 * inch, 1.7 * inch])
    sig.setStyle(TableStyle([
        ("LINEBELOW", (1, 0), (1, 0), 0.75, colors.black),
        ("LINEBELOW", (3, 0), (3, 0), 0.75, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
    ]))
    story.append(sig)

    doc.build(story)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--out")]
    if not args:
        sys.exit("usage: waypoint_job_report.py <#number|id:N> [--out PATH]")
    out = Path.cwd() / f"job_{args[0].lstrip('#')}_report.pdf"
    if "--out" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--out") + 1])
    jid, num = resolve_job_ref(args[0])
    job = fetch(jid)
    if job["status"] != "complete":
        sys.exit(f"job #{num} is {job['status']}, not complete")
    build(job, out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()