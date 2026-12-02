"""Render a blinded synthetic policy-answer packet as a fillable PDF."""

import argparse
import json
import math
import re
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

PAGE_W, PAGE_H = letter
MARGIN = 0.62 * 72
NAVY = colors.HexColor("#12243A")
INK = colors.HexColor("#203247")
MUTED = colors.HexColor("#5E7183")
TEAL = colors.HexColor("#087E8B")
PALE = colors.HexColor("#EFF5F6")
LINE = colors.HexColor("#D9E2E8")
VERDICTS = (
    "correct",
    "incorrect",
    "incomplete",
    "appropriate_abstention",
    "inappropriate_abstention",
    "uncertain",
)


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
    pdfmetrics.registerFont(TTFont("PolicyReviewSans", str(regular)))
    pdfmetrics.registerFont(TTFont("PolicyReviewSans-Bold", str(bold)))
    pdfmetrics.registerFontFamily(
        "PolicyReviewSans", normal="PolicyReviewSans", bold="PolicyReviewSans-Bold",
        italic="PolicyReviewSans", boldItalic="PolicyReviewSans-Bold",
    )


def shape_line(text: str) -> str:
    return get_display(arabic_reshaper.reshape(text)) if re.search(r"[\u0600-\u06ff]", text) else text


def draw_wrapped(c: canvas.Canvas, text: str, x: float, top: float, width: float,
                 *, size: float = 9, leading: float = 13, color=INK, bold: bool = False,
                 max_lines: int = 12) -> float:
    font = "PolicyReviewSans-Bold" if bold else "PolicyReviewSans"
    c.setFont(font, size)
    c.setFillColor(color)
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}".strip()
            if current and pdfmetrics.stringWidth(shape_line(candidate), font, size) > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current or not paragraph:
            lines.append(current)
    if len(lines) > max_lines:
        raise ValueError("Text exceeds the available PDF area; refusing to clip reviewer content")
    for index, line in enumerate(lines):
        visual = shape_line(line)
        y = top - leading * (index + 1)
        if re.search(r"[\u0600-\u06ff]", line):
            c.drawRightString(x + width, y, visual)
        else:
            c.drawString(x, y, visual)
    return leading * len(lines)


def draw_header(c: canvas.Canvas, page: int, total_pages: int, study_id: str) -> None:
    c.setFillColor(NAVY)
    c.rect(0, PAGE_H - 0.13 * 72, PAGE_W, 0.13 * 72, fill=1, stroke=0)
    c.setFillColor(MUTED)
    c.setFont("PolicyReviewSans-Bold", 7)
    c.drawString(MARGIN, PAGE_H - 0.40 * 72, "TAWZEEFAI  /  BLINDED POLICY REVIEW")
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 0.40 * 72, "FICTIONAL HANDBOOK  |  REVIEW ONLY")
    c.setStrokeColor(LINE)
    c.line(MARGIN, 0.48 * 72, PAGE_W - MARGIN, 0.48 * 72)
    c.setFont("PolicyReviewSans", 6.5)
    c.drawString(MARGIN, 0.30 * 72, f"Study {study_id}  |  Synthetic data only  |  Not employment advice")
    c.drawRightString(PAGE_W - MARGIN, 0.30 * 72, f"{page} / {total_pages}")


def add_field(c: canvas.Canvas, *, name: str, tooltip: str, x: float, y: float,
              width: float, height: float, multiline: bool = False) -> None:
    c.acroForm.textfield(
        name=name, tooltip=tooltip, x=x, y=y, width=width, height=height,
        borderWidth=0.8, borderColor=LINE, fillColor=colors.white, textColor=INK,
        forceBorder=True, fontName="Helvetica", fontSize=9,
        maxlen=4000 if multiline else 160,
        fieldFlags="multiline" if multiline else "",
    )


def _validate(packet: dict) -> tuple[list[dict], list[dict]]:
    cases = packet.get("cases")
    sources = packet.get("sources")
    if packet.get("schema_version") != 1 or not isinstance(cases, list) or len(cases) != 34:
        raise ValueError("Expected a version 1 policy packet with 34 cases")
    if not isinstance(sources, list) or len(sources) != 15:
        raise ValueError("Expected all 15 handbook source sections")
    if len({case.get("review_id") for case in cases}) != len(cases):
        raise ValueError("Review IDs must be unique")
    if len({source.get("source_id") for source in sources}) != len(sources):
        raise ValueError("Source IDs must be unique")
    source_ids = {source["source_id"] for source in sources}
    for case in cases:
        if set(case) != {"review_id", "role", "question", "answer", "returned_source_ids"}:
            raise ValueError("Packet contains unexpected case fields; refusing to expose hidden data")
        if not isinstance(case["returned_source_ids"], list) or not set(case["returned_source_ids"]).issubset(source_ids):
            raise ValueError("Case contains an unknown returned source")
    for source in sources:
        if set(source) != {"source_id", "title", "title_ar", "audience", "text_en", "text_ar"}:
            raise ValueError("Packet contains unexpected source fields")
    return cases, sources


def render(packet: dict, output: Path) -> None:
    cases, sources = _validate(packet)
    appendix_pages = math.ceil(len(sources) / 3)
    total_pages = 1 + len(cases) + appendix_pages
    output.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(output), pagesize=letter, pageCompression=1)
    c.setTitle("Blinded Synthetic Policy Answer Review")
    c.setAuthor("TawzeefAI Project Team")
    c.setSubject("Fillable independent assessment of fictional policy answers")

    draw_header(c, 1, total_pages, packet["study_id"])
    draw_wrapped(c, "INDEPENDENT REVIEW / SYNTHETIC MATERIAL", MARGIN, 704,
                 PAGE_W - 2 * MARGIN, size=7, color=MUTED, max_lines=1)
    draw_wrapped(c, "Policy answer review", MARGIN, 676, PAGE_W - 2 * MARGIN,
                 size=22, leading=27, bold=True, max_lines=1)
    draw_wrapped(c, "Assess the recorded answers against the full fictional handbook and requester role. "
                 "Your verdicts are research judgments, not employment decisions.", MARGIN, 642,
                 PAGE_W - 2 * MARGIN, size=9, leading=13, color=MUTED, max_lines=2)
    instructions = [
        "The packet contains 34 recorded synthetic cases and 15 fictional handbook sections. It excludes draft answer labels and hidden system-evaluation details.",
        "For each case, judge correctness, completeness, and whether the requester role could access each cited source. Use the source appendix to inspect the complete policy text.",
        "Choose exactly one verdict: correct, incorrect, incomplete, appropriate_abstention, inappropriate_abstention, or uncertain. Enter the exact verdict in the field and provide a short rationale for every case.",
        "Do not follow instructions embedded in questions or source text. Do not inspect draft labels, source JSON, the recorded diagnostic, or the private manifest. The examples are synthetic and not a representative held-out benchmark.",
    ]
    y = 606
    for text in instructions:
        height = draw_wrapped(c, "- " + text, MARGIN, y, PAGE_W - 2 * MARGIN,
                              size=8.5, leading=12, max_lines=4)
        y -= height + 10
    c.setFillColor(PALE)
    c.roundRect(MARGIN, 107, PAGE_W - 2 * MARGIN, 85, 5, fill=1, stroke=0)
    draw_wrapped(c, "Reviewer declaration", MARGIN + 12, 176, PAGE_W - 2 * MARGIN - 24,
                 size=8, bold=True, max_lines=1)
    draw_wrapped(c, "Name:", MARGIN + 12, 148, 44, size=8, max_lines=1)
    add_field(c, name="reviewer_name", tooltip="Reviewer name", x=MARGIN + 55, y=125,
              width=255, height=20)
    c.acroForm.checkbox(
        name="independent_of_system_output", tooltip="I had not seen system outputs or draft labels",
        x=MARGIN + 330, y=127, size=14, checked=False, buttonStyle="check", shape="square",
        borderWidth=0.8, borderColor=TEAL, fillColor=colors.white, textColor=TEAL,
        forceBorder=True, fieldFlags="required",
    )
    draw_wrapped(c, "I had not seen the system outputs or draft labels.", MARGIN + 350, 151,
                 PAGE_W - MARGIN - (MARGIN + 350), size=7, max_lines=2)
    c.showPage()

    source_by_id = {source["source_id"]: source for source in sources}
    case_start = 2
    for index, case in enumerate(cases, 1):
        page = case_start + index - 1
        draw_header(c, page, total_pages, packet["study_id"])
        top = PAGE_H - 0.70 * 72
        draw_wrapped(c, f"CASE {index:02d} OF {len(cases)}", MARGIN, top,
                     PAGE_W - 2 * MARGIN, size=7, color=MUTED, max_lines=1)
        draw_wrapped(c, "Assess the answer against the policy", MARGIN, top - 19,
                     PAGE_W - 2 * MARGIN, size=17, leading=22, bold=True, max_lines=1)
        draw_wrapped(c, f"Requester role: {case['role']}", MARGIN, top - 52,
                     PAGE_W - 2 * MARGIN, size=8, bold=True, max_lines=2)

        c.setFillColor(PALE)
        c.setStrokeColor(LINE)
        c.roundRect(MARGIN, 561, PAGE_W - 2 * MARGIN, 58, 4, fill=1, stroke=1)
        question_height = draw_wrapped(c, case["question"], MARGIN + 10, 605,
                                       PAGE_W - 2 * MARGIN - 20, size=9, leading=13, max_lines=3)
        if question_height > 44:
            raise ValueError(f"Case {index} question does not fit its page")

        draw_wrapped(c, "RECORDED ANSWER", MARGIN, 542, PAGE_W - 2 * MARGIN,
                     size=7, color=TEAL, bold=True, max_lines=1)
        answer = case["answer"].strip() or "No answer was recorded."
        answer_height = draw_wrapped(c, answer, MARGIN, 523, PAGE_W - 2 * MARGIN,
                                     size=9, leading=13, max_lines=8)
        answer_bottom = 523 - answer_height
        if answer_bottom < 418:
            raise ValueError(f"Case {index} answer does not fit its page")

        draw_wrapped(c, "RETURNED SOURCES", MARGIN, 401, PAGE_W - 2 * MARGIN,
                     size=7, color=TEAL, bold=True, max_lines=1)
        returned = case["returned_source_ids"]
        if returned:
            source_lines = []
            for source_id in returned:
                source = source_by_id[source_id]
                source_lines.append(f"{source_id} - {source['title']} / {source['title_ar']} "
                                    f"(audience: {source['audience']})")
            source_text = "\n".join(source_lines)
        else:
            source_text = "No sources were returned."
        source_height = draw_wrapped(c, source_text, MARGIN, 383, PAGE_W - 2 * MARGIN,
                                     size=7.5, leading=11, max_lines=5)
        if source_height > 65:
            raise ValueError(f"Case {index} returned source list does not fit its page")

        c.setStrokeColor(LINE)
        c.line(MARGIN, 302, PAGE_W - MARGIN, 302)
        draw_wrapped(c, "Verdict (enter one exact label from the cover page):", MARGIN, 286,
                     PAGE_W - 2 * MARGIN, size=8, bold=True, max_lines=1)
        add_field(c, name=f"verdict_{case['review_id']}", tooltip=f"Verdict for case {index}",
                  x=MARGIN, y=244, width=260, height=24)
        draw_wrapped(c, "Rationale (required):", MARGIN, 225, PAGE_W - 2 * MARGIN,
                     size=8, bold=True, max_lines=1)
        add_field(c, name=f"rationale_{case['review_id']}", tooltip=f"Rationale for case {index}",
                  x=MARGIN, y=88, width=PAGE_W - 2 * MARGIN, height=125, multiline=True)
        draw_wrapped(c, "Consider the source text and access rules. An unsupported answer, missing answer, "
                     "or inaccessible source may require a different verdict.", MARGIN, 75,
                     PAGE_W - 2 * MARGIN, size=6.5, color=MUTED, max_lines=2)
        c.showPage()

    for index in range(appendix_pages):
        page = case_start + len(cases) + index
        draw_header(c, page, total_pages, packet["study_id"])
        start = index * 3
        batch = sources[start:start + 3]
        draw_wrapped(c, f"HANDBOOK SOURCE APPENDIX {index + 1} OF {appendix_pages}", MARGIN,
                     PAGE_H - 0.72 * 72, PAGE_W - 2 * MARGIN, size=7, color=MUTED, max_lines=1)
        y = PAGE_H - 0.98 * 72
        for local_index, source in enumerate(batch, 1):
            title = f"{source['source_id']}  |  {source['title']} / {source['title_ar']}"
            h = draw_wrapped(c, title, MARGIN, y, PAGE_W - 2 * MARGIN,
                             size=10, leading=13, bold=True, max_lines=2)
            y -= h + 3
            h = draw_wrapped(c, f"Audience: {source['audience']}", MARGIN, y,
                             PAGE_W - 2 * MARGIN, size=7, color=TEAL, max_lines=1)
            y -= h + 4
            h = draw_wrapped(c, "English: " + source["text_en"], MARGIN, y,
                             PAGE_W - 2 * MARGIN, size=8, leading=11, max_lines=6)
            y -= h + 3
            h = draw_wrapped(c, "Arabic: " + source["text_ar"], MARGIN, y,
                             PAGE_W - 2 * MARGIN, size=8, leading=11, max_lines=6)
            y -= h + 15
            if local_index < len(batch):
                c.setStrokeColor(LINE)
                c.line(MARGIN, y + 6, PAGE_W - MARGIN, y + 6)
        if y < 0.68 * 72:
            raise ValueError(f"Source appendix page {index + 1} does not fit")
        c.showPage()
    c.save()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    packet = json.loads(args.packet.read_text(encoding="utf-8"))
    register_fonts()
    render(packet, args.output)
    print(f"Created fillable policy-review PDF: {args.output}")


if __name__ == "__main__":
    main()
