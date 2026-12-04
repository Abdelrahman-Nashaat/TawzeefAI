"""Generate fictional, one-page PDF résumés for the local team demo."""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "demo"
NAVY = colors.HexColor("#12243A")
TEAL = colors.HexColor("#087E8B")
INK = colors.HexColor("#26384A")
MUTED = colors.HexColor("#607486")
LINE = colors.HexColor("#D7E1E8")

RESUMES = {
    "candidate-a.pdf": {
        "name": "Demo Candidate A",
        "email": "candidate-a@example.invalid",
        "experience": "Two years of fictional project experience building Python APIs and SQL-backed services.",
        "skills": "Python, SQL, REST API, Docker, automated testing.",
        "projects": "Built a fictional inventory API using Python, REST API, SQL, and automated tests. Packaged the project with Docker.",
        "education": "Fictional Bachelor of Computer Science.",
    },
    "candidate-b.pdf": {
        "name": "Demo Candidate B",
        "email": "candidate-b@example.invalid",
        "experience": "One year of fictional coursework using Python.",
        "skills": "Python and basic SQL.",
        "projects": "Created a small command-line tool that reads a CSV file and reports row counts.",
        "education": "Fictional Diploma in Information Systems.",
    },
}


def make_styles():
    regular = r"C:\Windows\Fonts\segoeui.ttf"
    bold = r"C:\Windows\Fonts\segoeuib.ttf"
    pdfmetrics.registerFont(TTFont("DemoSegoe", regular))
    pdfmetrics.registerFont(TTFont("DemoSegoe-Bold", bold))
    pdfmetrics.registerFontFamily("DemoSegoe", normal="DemoSegoe", bold="DemoSegoe-Bold",
                                  italic="DemoSegoe", boldItalic="DemoSegoe-Bold")
    base = getSampleStyleSheet()
    return {
        "eyebrow": ParagraphStyle("DemoEyebrow", parent=base["Normal"], fontName="DemoSegoe-Bold",
                                   fontSize=8, leading=10, textColor=TEAL, alignment=TA_LEFT),
        "title": ParagraphStyle("DemoTitle", parent=base["Title"], fontName="DemoSegoe-Bold",
                                fontSize=22, leading=26, textColor=NAVY, alignment=TA_LEFT,
                                spaceAfter=4),
        "meta": ParagraphStyle("DemoMeta", parent=base["Normal"], fontName="DemoSegoe",
                               fontSize=9, leading=13, textColor=MUTED),
        "section": ParagraphStyle("DemoSection", parent=base["Heading2"], fontName="DemoSegoe-Bold",
                                   fontSize=10, leading=13, textColor=NAVY, spaceBefore=9, spaceAfter=3),
        "body": ParagraphStyle("DemoBody", parent=base["BodyText"], fontName="DemoSegoe",
                               fontSize=9.5, leading=14, textColor=INK, spaceAfter=2),
        "notice": ParagraphStyle("DemoNotice", parent=base["Normal"], fontName="DemoSegoe-Bold",
                                 fontSize=8, leading=11, textColor=INK),
    }


def build_resume(filename: str, data: dict, styles: dict) -> None:
    path = OUTPUT / filename
    doc = SimpleDocTemplate(str(path), pagesize=letter, rightMargin=0.7 * inch,
                            leftMargin=0.7 * inch, topMargin=0.62 * inch,
                            bottomMargin=0.62 * inch, title="Synthetic TawzeefAI Demo Resume",
                            author="TawzeefAI Project Team",
                            subject="Fictional résumé for local workflow rehearsal")
    identity = Table([[Paragraph(f"<b>{data['name']}</b><br/>{data['email']}<br/>Fictional Sample City",
                                 styles["meta"])]], colWidths=[7.1 * inch])
    identity.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F1F6F7")),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("LINEBEFORE", (0, 0), (0, -1), 3, TEAL),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story = [
        Paragraph("TAWZEEFAI / SYNTHETIC DEMO DATA", styles["eyebrow"]),
        Paragraph("Backend Developer", styles["title"]),
        Paragraph("Fictional résumé for local workflow rehearsal", styles["meta"]),
        Spacer(1, 12), identity,
        Paragraph("Profile", styles["section"]),
        Paragraph("Synthetic candidate profile. All statements are fictional and unverified; this document is not a real application.", styles["body"]),
        Paragraph("Experience", styles["section"]), Paragraph(data["experience"], styles["body"]),
        Paragraph("Skills", styles["section"]), Paragraph(data["skills"], styles["body"]),
        Paragraph("Projects", styles["section"]), Paragraph(data["projects"], styles["body"]),
        Paragraph("Education", styles["section"]), Paragraph(data["education"], styles["body"]),
        Spacer(1, 16),
    ]
    notice = Table([[Paragraph("SYNTHETIC TRAINING FIXTURE - DO NOT USE FOR REAL HIRING", styles["notice"])]],
                   colWidths=[7.1 * inch])
    notice.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF7E8")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#EAD8B4")),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(notice)
    doc.build(story)


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    styles = make_styles()
    for filename, data in RESUMES.items():
        build_resume(filename, data, styles)
        print(f"Created {OUTPUT / filename}")


if __name__ == "__main__":
    main()
