# backend/routes/export.py
# Generates a downloadable PDF of the user's saved roadmap, styled to mirror
# the Roadmap.jsx page (journey summary card, colour-coded phase headers,
# two-column skills/resources layout, tinted milestone boxes).
#
# Destination: backend/routes/export.py

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import io
import traceback

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)

from utils.database import load_user_roadmap

router = APIRouter()

# Mirrors PHASE_COLORS in Roadmap.jsx (blue / indigo / violet rotation)
PHASE_COLORS = [
    {
        "header":           colors.HexColor("#2563eb"),
        "milestone_bg":      colors.HexColor("#eff6ff"),
        "milestone_text":    colors.HexColor("#1e3a8a"),
        "milestone_border":  colors.HexColor("#bfdbfe"),
    },
    {
        "header":           colors.HexColor("#4338ca"),
        "milestone_bg":      colors.HexColor("#eef2ff"),
        "milestone_text":    colors.HexColor("#312e81"),
        "milestone_border":  colors.HexColor("#c7d2fe"),
    },
    {
        "header":           colors.HexColor("#7c3aed"),
        "milestone_bg":      colors.HexColor("#f5f3ff"),
        "milestone_text":    colors.HexColor("#4c1d95"),
        "milestone_border":  colors.HexColor("#ddd6fe"),
    },
]


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("TitleX", parent=base["Title"], fontSize=18,
                                 textColor=colors.HexColor("#1d4ed8"), spaceAfter=2),
        "subtitle": ParagraphStyle("SubtitleX", parent=base["Normal"], fontSize=9.5,
                                    textColor=colors.HexColor("#6b7280"), spaceAfter=14),
        "card_label": ParagraphStyle("CardLabelX", parent=base["Normal"], fontSize=7.5,
                                      textColor=colors.HexColor("#9ca3af"), alignment=1, leading=11),
        "card_value_white": ParagraphStyle("CardValueWhiteX", parent=base["Normal"], fontSize=10.5,
                                            textColor=colors.white, alignment=1,
                                            fontName="Helvetica-Bold", leading=13),
        "arrow": ParagraphStyle("ArrowX", parent=base["Normal"], fontSize=14,
                                 textColor=colors.HexColor("#9ca3af"), alignment=1),
        "stat_value": ParagraphStyle("StatValueX", parent=base["Normal"], fontSize=12,
                                      textColor=colors.HexColor("#111827"), alignment=1,
                                      fontName="Helvetica-Bold", leading=15),
        "phase_title_white": ParagraphStyle("PhaseTitleWhiteX", parent=base["Normal"], fontSize=11,
                                             textColor=colors.white, fontName="Helvetica-Bold", leading=15),
        "phase_badge_white": ParagraphStyle("PhaseBadgeWhiteX", parent=base["Normal"], fontSize=7.5,
                                             textColor=colors.white, alignment=2),
        "section_label": ParagraphStyle("SectionLabelX", parent=base["Normal"], fontSize=7.5,
                                         textColor=colors.HexColor("#9ca3af"),
                                         fontName="Helvetica-Bold", spaceAfter=5),
        "body": ParagraphStyle("BodyX", parent=base["Normal"], fontSize=9, leading=13.5),
        "small": ParagraphStyle("SmallX", parent=base["Normal"], fontSize=8,
                                 textColor=colors.grey, spaceBefore=14),
    }


def _journey_summary(profile, market_data, total_weeks, total_skills, s):
    """Mirrors Roadmap.jsx's 'Journey summary' card: From -> To row, then
    3 stat columns (duration / skills / salary)."""
    from_to = Table(
        [[
            Paragraph(f"FROM<br/><font size=10.5 color='#111827'><b>{profile.get('current_role','—')}</b></font>",
                      s["card_label"]),
            Paragraph("&rarr;", s["arrow"]),
            Paragraph(f"<font color='#bfdbfe' size=7.5>TO</font><br/>"
                      f"<font size=10.5 color='white'><b>{profile.get('target_role','—')}</b></font>",
                      s["card_value_white"]),
        ]],
        colWidths=[2.5*inch, 0.6*inch, 2.5*inch],
    )
    from_to.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,0), colors.HexColor("#f9fafb")),
        ("BACKGROUND", (2,0), (2,0), colors.HexColor("#2563eb")),
        ("BOX", (0,0), (0,0), 0.75, colors.HexColor("#e5e7eb")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
    ]))

    avg_salary = market_data.get("avg_salary_myr") or 0
    stats = Table(
        [[
            Paragraph(f"{total_weeks} weeks<br/><font size=7.5 color='#9ca3af'>Total duration</font>", s["stat_value"]),
            Paragraph(f"{total_skills} skills<br/><font size=7.5 color='#9ca3af'>To learn</font>", s["stat_value"]),
            Paragraph(f"MYR {avg_salary:,}<br/><font size=7.5 color='#9ca3af'>Avg salary</font>", s["stat_value"]),
        ]],
        colWidths=[1.87*inch]*3,
    )
    stats.setStyle(TableStyle([
        ("LINEABOVE", (0,0), (-1,0), 0.75, colors.HexColor("#f3f4f6")),
        ("TOPPADDING", (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ("LEFTPADDING", (0,0), (0,0), 14),
        ("RIGHTPADDING", (2,0), (2,0), 14),
    ]))

    wrapper = Table([[from_to], [stats]], colWidths=[5.6*inch])
    wrapper.setStyle(TableStyle([
        ("BOX", (0,0), (-1,-1), 0.75, colors.HexColor("#e5e7eb")),
        ("LEFTPADDING", (0,0), (-1,-1), 0),
        ("RIGHTPADDING", (0,0), (-1,-1), 0),
        ("TOPPADDING", (0,0), (-1,-1), 12),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
    ]))
    return wrapper


def _phase_header(phase, idx, total_phases, skills_count, s):
    col = PHASE_COLORS[idx % 3]
    header = Table(
        [[
            Paragraph(
                f"Phase {phase.get('phase','')} — <b>{phase.get('phase_name','')}</b><br/>"
                f"<font color='#dbeafe' size=8>{phase.get('estimated_weeks','?')} weeks &middot; {skills_count} skills</font>",
                s["phase_title_white"]
            ),
            Paragraph(
                f"Phase {phase.get('phase','')} of {total_phases}",
                s["phase_badge_white"]
            ),
        ]],
        colWidths=[4.3*inch, 1.3*inch],
    )
    header.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), col["header"]),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN", (1,0), (1,0), "RIGHT"),
        ("TOPPADDING", (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
        ("LEFTPADDING", (0,0), (0,0), 14),
        ("RIGHTPADDING", (1,0), (1,0), 14),
    ]))
    return header, col


def _phase_body(skills, resources, s):
    """Mirrors the two-column 'Skills to Learn' / 'Learning Resources' layout."""
    skills_flow = [Paragraph("SKILLS TO LEARN", s["section_label"])]
    if skills:
        for sk in skills:
            skills_flow.append(Paragraph(f"&bull;&nbsp; {sk}", s["body"]))
    else:
        skills_flow.append(Paragraph("—", s["body"]))

    res_flow = [Paragraph("LEARNING RESOURCES", s["section_label"])]
    if resources:
        for r in resources:
            if isinstance(r, dict):
                name, platform = r.get("name",""), r.get("platform","")
                label = f"{name} <font color='#9ca3af' size=7.5>({platform})</font>" if platform else name
            else:
                label = str(r)
            res_flow.append(Paragraph(f"&bull;&nbsp; {label}", s["body"]))
    else:
        res_flow.append(Paragraph("Search Coursera or Udemy.", s["body"]))

    body = Table([[skills_flow, res_flow]], colWidths=[2.8*inch, 2.8*inch])
    body.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("TOPPADDING", (0,0), (-1,-1), 12),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ("LEFTPADDING", (0,0), (0,0), 14),
        ("RIGHTPADDING", (0,0), (0,0), 10),
        ("LEFTPADDING", (1,0), (1,0), 10),
        ("RIGHTPADDING", (1,0), (1,0), 14),
    ]))
    return body


def _milestone_box(milestone, col, s):
    style = ParagraphStyle("MilestoneX", parent=s["body"], textColor=col["milestone_text"])
    label_style = ParagraphStyle("MilestoneLabelX", parent=s["section_label"], textColor=col["milestone_text"])
    box = Table(
        [[ [Paragraph("MILESTONE", label_style), Paragraph(f"<b>{milestone}</b>", style)] ]],
        colWidths=[5.6*inch],
    )
    box.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), col["milestone_bg"]),
        ("BOX", (0,0), (-1,-1), 0.75, col["milestone_border"]),
        ("TOPPADDING", (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
        ("LEFTPADDING", (0,0), (-1,-1), 14),
        ("RIGHTPADDING", (0,0), (-1,-1), 14),
    ]))
    return box


def build_roadmap_pdf(data: dict) -> io.BytesIO:
    profile     = data.get("profile", {}) or {}
    market_data = data.get("market_data", {}) or {}
    phases      = (data.get("roadmap", {}) or {}).get("roadmap", []) or []

    total_weeks_raw  = sum(p.get("estimated_weeks", 0) or 0 for p in phases)
    # Rounded to 1 decimal (trailing ".0" dropped for whole numbers) to
    # avoid floating-point artifacts from summing decimal week values —
    # matches the same formatting used on the Roadmap page.
    _rounded = round(total_weeks_raw * 10) / 10
    total_weeks = str(int(_rounded)) if _rounded == int(_rounded) else f"{_rounded:.1f}"
    total_skills = sum(len(p.get("skills_to_learn", []) or []) for p in phases)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter,
        topMargin=0.55*inch, bottomMargin=0.55*inch,
        leftMargin=0.7*inch, rightMargin=0.7*inch,
    )
    s = _styles()
    story = []

    story.append(Paragraph("Career Roadmap", s["title"]))
    story.append(Paragraph("Your personalised step-by-step learning path · CareerPath AI", s["subtitle"]))

    story.append(_journey_summary(profile, market_data, total_weeks, total_skills, s))
    story.append(Spacer(1, 16))

    if not phases:
        story.append(Paragraph("No roadmap phases were generated for this profile.", s["body"]))

    for idx, phase in enumerate(phases):
        skills    = phase.get("skills_to_learn", []) or []
        resources = phase.get("resources", []) or []

        header, col = _phase_header(phase, idx, len(phases), len(skills), s)
        body = _phase_body(skills, resources, s)
        milestone = phase.get("milestone")

        card_rows = [[header], [body]]
        if milestone:
            card_rows.append([Spacer(1, 4)])
            card_rows.append([_milestone_box(milestone, col, s)])
        else:
            card_rows.append([Spacer(1, 6)])

        card = Table(card_rows, colWidths=[5.6*inch])
        card.setStyle(TableStyle([
            ("BOX", (0,0), (-1,-1), 0.75, colors.HexColor("#e5e7eb")),
            ("LEFTPADDING", (0,0), (-1,-1), 0),
            ("RIGHTPADDING", (0,0), (-1,-1), 0),
            ("TOPPADDING", (0,0), (-1,-1), 0),
            ("BOTTOMPADDING", (0,0), (-1,-1), 0),
        ]))
        story.append(card)
        story.append(Spacer(1, 14))

    story.append(HRFlowable(width="100%", color=colors.HexColor("#e5e7eb"), thickness=1, spaceAfter=8))
    story.append(Paragraph(
        "Generated by CareerPath AI — a multi-agent ICT career pathing system. "
        "Data sources: O*NET occupational data, JobStreet Malaysia job postings.",
        s["small"]
    ))

    doc.build(story)
    buffer.seek(0)
    return buffer


@router.get("/roadmap-pdf/{user_id}")
def export_roadmap_pdf(user_id: str):
    try:
        data = load_user_roadmap(user_id)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Could not load roadmap: {str(e)}")

    if not data or not (data.get("roadmap", {}) or {}).get("roadmap"):
        raise HTTPException(status_code=404, detail="No roadmap found for this user.")

    try:
        buffer = build_roadmap_pdf(data)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")

    target_role = (data.get("profile", {}) or {}).get("target_role", "roadmap")
    safe_name = "".join(c if c.isalnum() else "_" for c in target_role).strip("_") or "roadmap"
    filename = f"CareerPath_Roadmap_{safe_name}.pdf"

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )