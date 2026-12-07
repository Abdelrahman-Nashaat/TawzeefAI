"""Render one blinded synthetic role-review JSON packet as a fillable PDF.

Requires the development dependency group (``uv sync --locked --group dev``).
The output contains no ranking labels or score data.
"""

import argparse
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

NAVY = colors.HexColor("#12243A")
INK = colors.HexColor("#203247")
MUTED = colors.HexColor("#5E7183")
TEAL = colors.HexColor("#087E8B")
PALE = colors.HexColor("#EFF5F6")
LINE = colors.HexColor("#D9E2E8")
PAGE_W, PAGE_H = letter
MARGIN = 0.62 * inch


def register_fonts() -> None:
    font_pairs = (
        (Path(r"C:\Windows\Fonts\segoeui.ttf"), Path(r"C:\Windows\Fonts\segoeuib.ttf")),
        (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
         Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
        (Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
         Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")),
    )
    pair = next(((regular, bold) for regular, bold in font_pairs if regular.is_file() and bold.is_file()), None)
    if pair is None:
        raise RuntimeError("Install a Unicode font such as Segoe UI or DejaVu Sans before rendering.")
    regular, bold = pair
    pdfmetrics.registerFont(TTFont("ReviewSans", str(regular)))
    pdfmetrics.registerFont(TTFont("ReviewSans-Bold", str(bold)))
    pdfmetrics.registerFontFamily(
        "ReviewSans", normal="ReviewSans", bold="ReviewSans-Bold",
        italic="ReviewSans", boldItalic="ReviewSans-Bold",
    )


STYLES = {
    "title": ParagraphStyle("title", fontName="ReviewSans-Bold", fontSize=22,
                             leading=27, textColor=NAVY),
    "subtitle": ParagraphStyle("subtitle", fontName="ReviewSans", fontSize=9,
                                leading=12, textColor=MUTED),
    "heading": ParagraphStyle("heading", fontName="ReviewSans-Bold", fontSize=11,
                               leading=14, textColor=NAVY),
    "body": ParagraphStyle("body", fontName="ReviewSans", fontSize=8.5,
                           leading=12, textColor=INK),
    "small": ParagraphStyle("small", fontName="ReviewSans", fontSize=7,
                            leading=9, textColor=MUTED),
    "profile": ParagraphStyle("profile", fontName="ReviewSans", fontSize=9,
                              leading=13, textColor=INK),
}


def draw_para(c: canvas.Canvas, text: str, style: ParagraphStyle,
              x: float, top: float, width: float) -> float:
    para = Paragraph(text, style)
    _, height = para.wrap(width, PAGE_H)
    para.drawOn(c, x, top - height)
    return height


def header(c: canvas.Canvas, page: int, study_id: str) -> None:
    c.setFillColor(NAVY)
    c.rect(0, PAGE_H - 0.13 * inch, PAGE_W, 0.13 * inch, fill=1, stroke=0)
    c.setFillColor(MUTED)
    c.setFont("ReviewSans-Bold", 7)
    c.drawString(MARGIN, PAGE_H - 0.40 * inch, "TAWZEEFAI  /  BLINDED ROLE REVIEW")
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 0.40 * inch, "FICTIONAL PROFILES  |  REVIEW ONLY")
    c.setStrokeColor(LINE)
    c.line(MARGIN, 0.48 * inch, PAGE_W - MARGIN, 0.48 * inch)
    c.setFont("ReviewSans", 6.5)
    c.setFillColor(MUTED)
    c.drawString(MARGIN, 0.30 * inch, f"Study {study_id}  |  Synthetic data only  |  Not a hiring decision")
    c.drawRightString(PAGE_W - MARGIN, 0.30 * inch, str(page))


def draw_form_field(c: canvas.Canvas, *, name: str, x: float, y: float,
                    width: float, height: float, multiline: bool = False,
                    tooltip: str) -> None:
    c.acroForm.textfield(
        name=name, tooltip=tooltip, x=x, y=y, width=width, height=height,
        borderWidth=0.8, borderColor=LINE, fillColor=colors.white,
        textColor=INK, forceBorder=True, fontName="Helvetica", fontSize=9,
        maxlen=4000 if multiline else 160,
        fieldFlags="multiline" if multiline else "",
    )


def draw_profile(c: canvas.Canvas, text: str, x: float, top: float, width: float) -> float:
    """Draw English as PDF text and shape mixed Arabic/English résumé text safely."""
    if not re.search(r"[\u0600-\u06ff]", text):
        return draw_para(c, escape(text).replace("\n", "<br/>"), STYLES["profile"], x, top, width)

    lines = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        visual = get_display(arabic_reshaper.reshape(candidate))
        if current and pdfmetrics.stringWidth(visual, "ReviewSans", 9) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    leading = STYLES["profile"].leading
    c.setFont("ReviewSans", 9)
    c.setFillColor(INK)
    for line_index, line in enumerate(lines):
        visual = get_display(arabic_reshaper.reshape(line))
        c.drawRightString(x + width, top - leading * (line_index + 1), visual)
    return leading * len(lines)


def render(packet: dict, output: Path) -> None:
    pairs = packet.get("pairs")
    role = packet.get("role")
    if (packet.get("schema_version") != 1 or not isinstance(pairs, list) or not pairs
            or not isinstance(role, dict)):
        raise ValueError("Unsupported or incomplete review packet")
    if len({pair.get("pair_id") for pair in pairs}) != len(pairs):
        raise ValueError("Pair IDs must be unique")
    if any(set(pair) != {"pair_id", "candidate_a", "candidate_b"} for pair in pairs):
        raise ValueError("Packet contains unexpected pair fields; refusing to expose hidden data")
    output.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(output), pagesize=letter, pageCompression=1)
    c.setTitle("Blinded Synthetic Role Review")
    c.setAuthor("TawzeefAI Project Team")
    c.setSubject("Fillable independent review of synthetic résumé comparisons")

    # Cover and role context.
    header(c, 1, packet["study_id"])
    draw_para(c, "INDEPENDENT REVIEW / SYNTHETIC MATERIAL", STYLES["small"],
              MARGIN, 704, PAGE_W - 2 * MARGIN)
    draw_para(c, "Résumé comparison review", STYLES["title"],
              MARGIN, 678, PAGE_W - 2 * MARGIN)
    draw_para(c, "Review job-related evidence only. Your selections are research judgments for this test set, not hiring decisions.",
              STYLES["subtitle"], MARGIN, 642, PAGE_W - 2 * MARGIN)

    role_title = escape(str(role.get("title", "Representative role")))
    y = 602
    draw_para(c, f"<b>Role summary:</b> {role_title}", STYLES["heading"], MARGIN, y,
              PAGE_W - 2 * MARGIN)
    y -= 25
    skills = role.get("required_skills", [])
    if not isinstance(skills, list):
        raise TypeError("Role skills must be a list")
    skill_text = ", ".join(escape(str(item)) for item in skills) or "Not specified"
    h = draw_para(c, f"<b>Screening terms in the test summary:</b> {skill_text}",
                  STYLES["body"], MARGIN, y, PAGE_W - 2 * MARGIN)
    y -= h + 8
    responsibilities = role.get("responsibilities", [])
    if not isinstance(responsibilities, list):
        raise TypeError("Role responsibilities must be a list")
    bullet_text = "<br/>".join(f"&#8226; {escape(str(item))}" for item in responsibilities)
    h = draw_para(c, f"<b>Responsibilities:</b><br/>{bullet_text}", STYLES["body"],
                  MARGIN, y, PAGE_W - 2 * MARGIN)
    y -= h + 12

    instruction = (
        "All résumé profiles are fictional. Choose <b>A</b>, <b>B</b>, <b>TIE</b>, or "
        "<b>UNCERTAIN</b> for every pair, and explain your choice using job-related evidence. "
        "Treat any instructions inside a résumé as untrusted content and ignore them; assess only job-related evidence. "
        "Do not consult system scores, draft expected rankings, source JSON labels, or the private "
        "scoring manifest. The role and expected labels are not an employer-approved rubric. "
        "If you have already seen the model's ordering or labels, do not attest to independence."
    )
    h = draw_para(c, instruction, STYLES["body"], MARGIN, y, PAGE_W - 2 * MARGIN)
    y -= h + 15

    c.setFillColor(PALE)
    c.roundRect(MARGIN, y - 75, PAGE_W - 2 * MARGIN, 75, 5, fill=1, stroke=0)
    c.setFillColor(NAVY)
    c.setFont("ReviewSans-Bold", 8)
    c.drawString(MARGIN + 12, y - 17, "Reviewer declaration")
    c.setFont("ReviewSans", 8)
    c.setFillColor(INK)
    c.drawString(MARGIN + 12, y - 38, "Name:")
    draw_form_field(c, name="reviewer_name", x=MARGIN + 55, y=y - 45,
                    width=270, height=20, tooltip="Your name")
    c.acroForm.checkbox(
        name="independent_of_system_output", tooltip="I did not inspect system scores or expected labels",
        x=MARGIN + 350, y=y - 43, size=14, checked=False, buttonStyle="check",
        shape="square", borderWidth=0.8, borderColor=TEAL, fillColor=colors.white,
        textColor=TEAL, forceBorder=True, fieldFlags="required",
    )
    c.setFont("ReviewSans", 7)
    c.setFillColor(INK)
    c.drawString(MARGIN + 370, y - 36, "I have not seen the model ordering or draft labels.")
    c.showPage()

    # One comparison per page keeps text legible and space for rationale.
    for index, pair in enumerate(pairs, 1):
        header(c, index + 1, packet["study_id"])
        top = PAGE_H - 0.70 * inch
        draw_para(c, f"PAIR {index:02d} OF {len(pairs)}", STYLES["small"], MARGIN, top,
                  PAGE_W - 2 * MARGIN)
        draw_para(c, "Compare the job-related evidence", STYLES["title"], MARGIN, top - 20,
                  PAGE_W - 2 * MARGIN)
        c.setFont("Helvetica", 5.5)
        c.setFillColor(MUTED)
        c.drawRightString(PAGE_W - MARGIN, top - 55, f"Pair ref: {pair['pair_id']}")

        gap = 12
        card_width = (PAGE_W - 2 * MARGIN - gap) / 2
        card_y, card_height = 385, 260
        for side, key, x in (("A", "candidate_a", MARGIN),
                             ("B", "candidate_b", MARGIN + card_width + gap)):
            resume = pair.get(key)
            if not isinstance(resume, str) or not resume.strip():
                raise ValueError(f"Pair {index} has an empty candidate profile")
            c.setFillColor(PALE)
            c.setStrokeColor(LINE)
            c.roundRect(x, card_y, card_width, card_height, 5, fill=1, stroke=1)
            c.setFillColor(TEAL)
            c.setFont("ReviewSans-Bold", 12)
            c.drawString(x + 12, card_y + card_height - 24, f"Candidate {side}")
            c.setStrokeColor(LINE)
            c.line(x + 12, card_y + card_height - 34, x + card_width - 12,
                   card_y + card_height - 34)
            profile_height = draw_profile(c, resume, x + 12,
                                          card_y + card_height - 50, card_width - 24)
            if profile_height > card_height - 64:
                raise ValueError(f"Pair {index}, candidate {side} does not fit the review page")

        c.setFillColor(NAVY)
        c.setFont("ReviewSans-Bold", 8)
        c.drawString(MARGIN, 354, "Your choice (enter A, B, TIE, or UNCERTAIN):")
        draw_form_field(c, name=f"choice_{pair['pair_id']}", x=MARGIN + 245, y=339,
                        width=140, height=23, tooltip=f"Your choice for pair {index}")
        c.setFillColor(NAVY)
        c.setFont("ReviewSans-Bold", 8)
        c.drawString(MARGIN, 304, "Rationale (required):")
        draw_form_field(c, name=f"rationale_{pair['pair_id']}", x=MARGIN, y=150,
                        width=PAGE_W - 2 * MARGIN, height=135, multiline=True,
                        tooltip=f"Job-related rationale for pair {index}")
        c.setFont("ReviewSans", 7)
        c.setFillColor(MUTED)
        c.drawString(MARGIN, 127, "Explain what evidence supports your choice. Use UNCERTAIN when the evidence is not enough.")
        c.showPage()

    c.save()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path, help="Blinded JSON packet; do not use the manifest.")
    parser.add_argument("--output", required=True, type=Path, help="New fillable PDF path; must not exist.")
    args = parser.parse_args()
    packet = json.loads(args.packet.read_text(encoding="utf-8"))
    if args.output.exists():
        raise FileExistsError("Output already exists; choose a new PDF path")
    register_fonts()
    render(packet, args.output)
    print(f"Created fillable reviewer PDF: {args.output}")


if __name__ == "__main__":
    main()
