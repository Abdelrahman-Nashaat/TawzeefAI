"""Generate the two-page English TawzeefAI team status PDF."""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = (
    ROOT / "output" / "pdf" / "TawzeefAI-Team-Status.pdf",
    ROOT / "output" / "pdf" / "TawzeefAI-Team-Status-2026-12-02.pdf",
)
NAVY = colors.HexColor("#12243A")
INK = colors.HexColor("#203247")
MUTED = colors.HexColor("#5E7183")
TEAL = colors.HexColor("#087E8B")
PALE = colors.HexColor("#EFF5F6")
LINE = colors.HexColor("#D9E2E8")
WHITE = colors.white


def register_fonts() -> str:
    candidates = [
        ("SegoeUI", r"C:\Windows\Fonts\segoeui.ttf"),
        ("SegoeUI-Bold", r"C:\Windows\Fonts\segoeuib.ttf"),
    ]
    for name, filename in candidates:
        pdfmetrics.registerFont(TTFont(name, filename))
    pdfmetrics.registerFontFamily(
        "SegoeUI", normal="SegoeUI", bold="SegoeUI-Bold", italic="SegoeUI", boldItalic="SegoeUI-Bold"
    )
    return "SegoeUI"


def build_styles(font: str) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "eyebrow": ParagraphStyle("eyebrow", parent=base["Normal"], fontName="SegoeUI-Bold", fontSize=7,
                                   leading=9, textColor=TEAL, spaceAfter=5, tracking=0.6),
        "title": ParagraphStyle("title", parent=base["Title"], fontName="SegoeUI-Bold", fontSize=22,
                                 leading=25, textColor=NAVY, alignment=TA_LEFT, spaceAfter=4),
        "subtitle": ParagraphStyle("subtitle", parent=base["Normal"], fontName=font, fontSize=9,
                                    leading=12, textColor=MUTED, spaceAfter=10),
        "section": ParagraphStyle("section", parent=base["Heading2"], fontName="SegoeUI-Bold", fontSize=11,
                                   leading=14, textColor=NAVY, spaceBefore=6, spaceAfter=5),
        "body": ParagraphStyle("body", parent=base["BodyText"], fontName=font, fontSize=8,
                                leading=10.4, textColor=INK, spaceAfter=2),
        "small": ParagraphStyle("small", parent=base["BodyText"], fontName=font, fontSize=7,
                                 leading=8.8, textColor=INK),
        "small_muted": ParagraphStyle("small_muted", parent=base["BodyText"], fontName=font, fontSize=6.8,
                                       leading=8.5, textColor=MUTED),
        "table_header": ParagraphStyle("table_header", parent=base["Normal"], fontName="SegoeUI-Bold", fontSize=6.8,
                                        leading=8, textColor=WHITE),
        "metric": ParagraphStyle("metric", parent=base["Normal"], fontName="SegoeUI-Bold", fontSize=14,
                                  leading=16, textColor=NAVY, alignment=TA_CENTER),
        "metric_label": ParagraphStyle("metric_label", parent=base["Normal"], fontName=font, fontSize=6.6,
                                        leading=8, textColor=MUTED, alignment=TA_CENTER),
        "callout": ParagraphStyle("callout", parent=base["Normal"], fontName=font, fontSize=8,
                                   leading=10, textColor=INK),
        "milestone_title": ParagraphStyle("milestone_title", parent=base["Normal"], fontName="SegoeUI-Bold", fontSize=8,
                                           leading=10, textColor=NAVY),
        "milestone_body": ParagraphStyle("milestone_body", parent=base["Normal"], fontName=font, fontSize=7.3,
                                          leading=9.2, textColor=INK),
    }


def para(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(text, style)


def header_footer(canvas, doc) -> None:
    canvas.saveState()
    width, height = letter
    canvas.setFillColor(NAVY)
    canvas.rect(0, height - 0.12 * inch, width, 0.12 * inch, fill=1, stroke=0)
    canvas.setFont("SegoeUI-Bold", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.58 * inch, height - 0.38 * inch, "TAWZEEFAI  /  TEAM PROJECT UPDATE  /  02 DEC 2026")
    canvas.drawRightString(width - 0.58 * inch, height - 0.38 * inch, "INTERNAL PROJECT BRIEF  |  SYNTHETIC DATA ONLY")
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(0.58 * inch, 0.47 * inch, width - 0.58 * inch, 0.47 * inch)
    canvas.setFont("SegoeUI", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.58 * inch, 0.29 * inch, "Active development  |  Not validated for real applicant data")
    canvas.drawRightString(width - 0.58 * inch, 0.29 * inch, f"{doc.page}  /  2")
    canvas.restoreState()


def make_doc(path: Path, styles: dict[str, ParagraphStyle]) -> None:
    width, height = letter
    doc = BaseDocTemplate(
        str(path), pagesize=letter, leftMargin=0.58 * inch, rightMargin=0.58 * inch,
        topMargin=0.58 * inch, bottomMargin=0.62 * inch,
        title="TawzeefAI Team Status - 2 December 2026",
        author="TawzeefAI Project Team",
        subject="Implemented work, verification evidence, and remaining project milestones",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, width - doc.leftMargin - doc.rightMargin,
                  height - doc.topMargin - doc.bottomMargin, id="normal")
    doc.addPageTemplates([PageTemplate(id="team-status", frames=frame, onPage=header_footer)])

    story = []
    story.extend([
        Spacer(1, 4),
        para("CAPSTONE PROJECT / TEAM STATUS", styles["eyebrow"]),
        para("TawzeefAI", styles["title"]),
        para("What is implemented, what has been verified, and what remains before project outcomes can be demonstrated.",
             styles["subtitle"]),
    ])

    status = Table([[para("<b>ACTIVE DEVELOPMENT</b><br/>The local prototype and substantial automated coverage are in place. Independent validation and release preparation remain.", styles["callout"])]],
                   colWidths=[7.34 * inch])
    status.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE), ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("LINEBEFORE", (0, 0), (0, -1), 3, TEAL), ("LEFTPADDING", (0, 0), (-1, -1), 11),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(status)
    story.append(Spacer(1, 8))

    metrics = [
        ("5-stage", "resumable review graph"),
        ("30 / 30", "expected sources at reranker 0.80"),
        ("10 / 10", "draft Alstom role pairs"),
        ("6 gates", "open completion items"),
    ]
    cells = [[para(value, styles["metric"]) for value, _ in metrics],
             [para(label, styles["metric_label"]) for _, label in metrics]]
    metrics_table = Table(cells, colWidths=[1.835 * inch] * 4, rowHeights=[0.27 * inch, 0.29 * inch])
    metrics_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FAFB")),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.35, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([metrics_table, Spacer(1, 5), para("Implemented", styles["section"])])

    implemented = [
        "Recruitment workspace: Candidate, employee, and HR accounts; jobs, applications, resume handling, conversations, and HR review.",
        "Evidence-led screening: Configurable weighted rubric, cited resume evidence, reviewer decisions and overrides, workflow stages, and audit history.",
        "Policy assistant: Role-aware source access, citations, and abstention; optional local semantic and PostgreSQL/pgvector hybrid retrieval with an opt-in local cross-encoder.",
        "Scheduling and agent workflow: Local interview booking, saved/resumable HR review, dashboards, account administration, and optional Google Calendar/Gmail paths.",
        "PostgreSQL experiment: Separate synthetic app with account administration and HR-selected versioned resume masking wired into screening, evidence review, and graph previews. It remains smaller than the SQLite app.",
        "Human decision gates: Model suggestions do not make hiring decisions. Demo data is synthetic; the app is not ready for real applicant data or public deployment.",
    ]
    story.append(Table([[para(f"<font color='#087E8B'>•</font> {text}", styles["small"]) ] for text in implemented],
                       colWidths=[7.34 * inch], style=TableStyle([
                           ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 1),
                           ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                       ])))
    story.append(para("Verification snapshot", styles["section"]))

    rows = [
        ("CHECK", "OBSERVED RESULT", "LIMIT"),
        ("GitHub Actions", "Run 46962686827 passed Ruff and the full all-extras backend suite on 7b9c003. The disposable PostgreSQL vector database and Docker demo hardening smoke also passed.", "Automated synthetic coverage; this does not replace independent hiring-quality, fairness, or release review."),
        ("Windows all-extras suite", "The current working tree passed 1,279 tests and skipped 286 in 3,045.39 seconds (50m45s) with all declared extras installed.", "The PostgreSQL test service was not configured for this run, so PostgreSQL-service-dependent cases were skipped."),
        ("Alstom Data Analyst role", "13 fictional profiles against a role summary paraphrased from the <link href='https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/' color='#087E8B'>employer's public Cairo listing</link>. Smoke check: 10/10 draft pair orderings, 1/1 identity counterfactual, and 1/1 insufficient-evidence case passed.", "Labels are unreviewed; this is not an official employer rubric, independent HR ranking, or evidence of hiring accuracy."),
        ("Bilingual handbook retrieval and policy chat", "The standalone fixture evaluator found the expected source first and within top 3 for 30/30 questions; PDF source/page checks matched 30/30. In the separate Groq policy-chat diagnostic, an expected source appeared for 24/30 answerable questions (14/15 English, 10/15 Arabic); all 4 negative cases abstained.", "The chat diagnostic recorded provider/tool errors in 13 cases. No answer has independent human correctness review; the two retrieval measures are not interchangeable."),
        ("Groq policy API", "An HR-authenticated application request and a separate transient smoke using the replacement key returned cited answers from fictional policy text.", "Synthetic smoke requests only; generated answer correctness and provider failure/rate-limit fallbacks remain unreviewed in the browser demo."),
        ("Local reranker", "Expected source ranked first for 30/30 authored supported questions; abstained on 1/1 negative employee case at threshold 0.80.", "Synthetic diagnostic only; no independent relevance or policy review."),
        ("PostgreSQL masking", "Nine focused integration tests cover HR-selected, versioned masking across screening and review; Unicode and CRLF selection checks passed.", "Synthetic cases only; masking may miss identifying information."),
        ("Blinded role review", "Separate randomized 10-pair packets include fillable PDFs and a two-reviewer consensus report; 15 focused workflow tests and the full CI suite pass.", "Human judgments have not been returned; manifests stay private and draft system labels remain unverified."),
        ("Policy-answer review", "Two separately randomized handoffs contain fillable PDFs for 34 cases each and the 15-section fictional handbook; PDF import and two-reviewer consensus are implemented.", "No reviewer judgments have been returned; private case mappings and manifests are not shared."),
        ("Docker app isolation", "Both app containers run as UID 10001 with a read-only root filesystem, all capabilities dropped, and no-new-privileges. SQLite writes, PostgreSQL connectivity, and login/logout smoke checks passed.", "Local container hardening only; this is not a complete security audit or production approval."),
        ("Screening-time study", "Reproducible setup creates separate local HR apps with 15 assisted cases each and reviewer-only share folders.", "No reviewer consent, timings, or human judgments collected."),
        ("Calendar / Gmail", "A private Calendar smoke event was created and removed. The Gmail API accepted a labeled synthetic self-test message.", "Inbox receipt and the application's interview outbox/dispatcher end-to-end delivery remain unverified. No candidate or teammate email was sent."),
    ]
    table_data = []
    for i, row in enumerate(rows):
        styles_key = "table_header" if i == 0 else "small"
        table_data.append([para(cell, styles[styles_key]) for cell in row])
    verification = Table(table_data, colWidths=[1.20 * inch, 3.55 * inch, 2.59 * inch], repeatRows=1, hAlign="LEFT")
    verification.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("BACKGROUND", (0, 1), (-1, -1), WHITE),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.extend([verification, PageBreak(), Spacer(1, 3), para("NEXT MILESTONES", styles["eyebrow"]),
                  para("What remains", styles["title"]),
                  para("Close the evidence gaps with independent review and controlled end-to-end checks before presenting the system as a validated hiring product.", styles["subtitle"])])

    milestones = [
        ("Primary data architecture and parity", "Main app remains SQLite. Migrate and close feature gaps before promoting the smaller experimental PostgreSQL app."),
        ("Independent ranking, policy, and fairness review", "Review held-out rankings, bilingual policy answers, citations, and counterfactual cases; approve references and record limits."),
        ("Manual screening-time study", "Packets and isolated assisted apps are prepared. Obtain consent, train both reviewers, complete 30 trials each (15 manual and 15 assisted), and report paired timing with independent outcome review."),
        ("End-to-end Calendar and Gmail validation", "Verify inbox receipt, the full application dispatcher, Calendar event lifecycle, and failure recovery."),
        ("Bilingual, provider-enabled demo", "The isolated browser rehearsal now covers candidate upload, a five-criterion evidence review, and sharing the reviewed score explanation with the candidate (100% rubric coverage on one fictional case). An English toggle with partial translations has been added. Complete the translation catalog, verify both role journeys, finish the seven-minute flow, and demonstrate provider failure/rate-limit fallbacks."),
        ("Security and release readiness", "Finish privacy, security, file-format, deployment, monitoring, backup/restore, and load/recovery work before any real applicant data."),
    ]
    cards = []
    for index, (title, description) in enumerate(milestones, 1):
        content = Table([[para(f"<font color='#087E8B'><b>{index}</b></font>", styles["milestone_title"]),
                          [para(title, styles["milestone_title"]), para(description, styles["milestone_body"])]]],
                        colWidths=[0.35 * inch, 6.99 * inch])
        content.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FAFB")),
            ("BOX", (0, 0), (-1, -1), 0.45, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        cards.append(KeepTogether([content, Spacer(1, 5)]))
    story.extend(cards)

    final = Table([[para("<b>PROJECT STATUS</b><br/>Active development. Automated checks and role smoke results use synthetic data and draft labels. Independent hiring quality, fairness, human timing, inbox receipt, and production readiness remain open.", styles["callout"])]],
                  colWidths=[7.34 * inch])
    final.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE), ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("LINEBEFORE", (0, 0), (0, -1), 3, TEAL), ("LEFTPADDING", (0, 0), (-1, -1), 11),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(Spacer(1, 3))
    story.append(final)
    doc.build(story)


def main() -> None:
    font = register_fonts()
    styles = build_styles(font)
    for destination in OUTPUTS:
        destination.parent.mkdir(parents=True, exist_ok=True)
        make_doc(destination, styles)
        print(f"Created {destination}")


if __name__ == "__main__":
    main()
