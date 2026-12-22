"""Study-plan PDF export tool for the Planning & Scheduling Agent.

Turns a generated plan into a clean, printable one-file PDF the student can
download, keep offline or share. Built with fpdf2 (pure Python, no system deps).
"""

from datetime import date
from typing import Any

from fpdf import FPDF
from fpdf.enums import XPos, YPos

BRAND = (79, 70, 229)  # indigo, matches the web UI
PLANNER = (37, 99, 235)
INK = (16, 24, 40)
MUTED = (102, 112, 133)
SOFT = (232, 240, 255)
LINE = (229, 232, 240)

# The built-in PDF fonts only cover Latin-1; map common LLM punctuation first.
_REPLACE = {
    "\u2014": "-", "\u2013": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2026": "...", "\u2022": "-", "\u00a0": " ", "\u2192": "->", "\u2264": "<=", "\u2265": ">=", "\u00d7": "x",
}


def _t(text: Any) -> str:
    s = str(text or "")
    for a, b in _REPLACE.items():
        s = s.replace(a, b)
    return s.encode("latin-1", errors="replace").decode("latin-1")


class _PlanPDF(FPDF):
    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, _t(f"StudyFlow study plan  -  page {self.page_no()}/{{nb}}"), align="C")


def generate_plan_pdf(plan: dict[str, Any], focus_topics: list[str] | None = None) -> bytes:
    """Render a study plan dict (subject, summary, days[...]) to PDF bytes."""
    days = plan.get("days") or []
    if not days:
        raise ValueError("Cannot create a PDF from an empty study plan.")

    pdf = _PlanPDF(format="A4")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.alias_nb_pages()
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    # Header band
    pdf.set_fill_color(*BRAND)
    pdf.rect(0, 0, pdf.w, 4, style="F")
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(*BRAND)
    pdf.cell(0, 6, "STUDY PLAN", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 10, _t(plan.get("subject") or "Study plan"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    total_hours = sum(float(d.get("duration_hours") or 0) for d in days)
    meta = [f"{len(days)} days", f"{total_hours:g} hours in total", f"Created {date.today():%d %b %Y}"]
    if plan.get("source"):
        meta.append(f"From: {plan['source']}")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(0, 6, _t("   |   ".join(meta)), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    if plan.get("summary"):
        pdf.ln(3)
        pdf.set_font("Helvetica", "", 11)
        pdf.set_text_color(*INK)
        pdf.multi_cell(0, 6, _t(plan["summary"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    if focus_topics:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(180, 35, 24)
        pdf.multi_cell(0, 6, _t("Focus topics: " + ", ".join(focus_topics)), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.ln(4)
    pdf.set_draw_color(*LINE)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + width, pdf.get_y())
    pdf.ln(5)

    # One block per day
    badge = 16
    text_x = pdf.l_margin + badge + 6
    text_w = width - badge - 6
    for d in days:
        objectives = d.get("objectives") or []
        needed = 14 + 6 * max(len(objectives), 1)
        if pdf.get_y() + needed > pdf.h - pdf.b_margin:
            pdf.add_page()
        top = pdf.get_y()

        pdf.set_fill_color(*SOFT)
        pdf.rect(pdf.l_margin, top, badge, badge, style="F", round_corners=True, corner_radius=3)
        pdf.set_xy(pdf.l_margin, top + 2.5)
        pdf.set_font("Helvetica", "B", 6.5)
        pdf.set_text_color(*PLANNER)
        pdf.cell(badge, 3, "DAY", align="C")
        pdf.set_xy(pdf.l_margin, top + 6)
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(badge, 7, str(d.get("day", "")), align="C")

        pdf.set_xy(text_x, top)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(*INK)
        pdf.multi_cell(text_w - 18, 6, _t(d.get("topic")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_xy(pdf.l_margin + width - 18, top)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*MUTED)
        pdf.cell(18, 6, _t(f"{float(d.get('duration_hours') or 0):g} h"), align="R")

        y = max(pdf.get_y(), top + 7)
        pdf.set_font("Helvetica", "", 10.5)
        pdf.set_text_color(52, 64, 84)
        for obj in objectives:
            pdf.set_xy(text_x, y)
            pdf.cell(5, 5.5, "-")
            pdf.multi_cell(text_w - 5, 5.5, _t(obj), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            y = pdf.get_y()
        pdf.set_y(max(y, top + badge) + 6)

    return bytes(pdf.output())
