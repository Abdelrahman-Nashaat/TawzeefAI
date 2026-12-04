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
    ROOT / "output" / "pdf" / "TawzeefAI-Team-Status-2026-12-04.pdf",
)
REPORT_DATE = "04 DEC 2026"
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
        "small": ParagraphStyle("small", parent=base["BodyText"], fontName=font, fontSize=6.3,
                                 leading=7.3, textColor=INK),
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
    canvas.drawString(0.58 * inch, height - 0.38 * inch, f"TAWZEEFAI  /  TEAM PROJECT UPDATE  /  {REPORT_DATE}")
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
        title="TawzeefAI Team Status - 4 December 2026",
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
        ("30 / 30", "bilingual source and page checks"),
        ("22 / 22", "synthetic access checks"),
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
        "Scheduling and agent workflow: Local interview booking, HR-reviewed batch release of candidate-specific slots in the PostgreSQL demo, saved/resumable HR review, dashboards, account administration, and optional Google Calendar/Gmail paths.",
        "Bilingual interface: Candidate skill labels and the footer were checked in both languages; the HR workspace loaded in English. Follow-up code changes now cover HR controls, dashboard metrics, notification inboxes, audit filters, and their safety notices in the translation catalog. Post-change browser verification is still open.",
        "Bias mitigation brief: The name-associated gender risk, reviewed-mask control, four-pair synthetic counterfactual result, and limits of that evidence are documented.",
        "Dataset due diligence: The suggested public sources are identified and their host metadata reviewed; unlicensed or privacy-sensitive résumé collections remain excluded in favor of synthetic fixtures.",
        "PostgreSQL experiment: Separate synthetic app with HR-selected versioned resume masking and optional pgvector hybrid retrieval, now launchable in Docker with the pinned local model. It remains smaller than the SQLite app.",
        "Reviewed-mask gate: Screening, matching, rubric evidence, and model-proposed evidence are blocked until HR saves a current reviewed mask. Source or mask changes stale prior review and derived approvals; stale updates return a conflict.",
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
        ("GitHub Actions", "Run 47363544726 passed on commit ada9f4c: Ruff, the full backend suite (1,556 passed, 13 skipped) with PostgreSQL/pgvector, and the Docker hardening smoke.", "Automated synthetic coverage does not replace independent hiring-quality, fairness, or release review."),
        ("Capstone fixture evaluation", "10/10 synthetic ranking pairs ordered as labeled; 30/30 bilingual policy cases retrieved an expected source at rank 1; 4/4 negative cases abstained.", "Draft labels only; source retrieval is not answer correctness, hiring accuracy, or fairness evidence."),
        ("PostgreSQL hybrid diagnostic", "Current local-model run: 19 bilingual cases. Both lexical and hybrid modes returned the expected first excerpt in 9/11 answerable cases; hybrid suggested two more expected pages. All 8 unsupported answers abstained, but one still showed unverified leads. Zero observed access, filter, citation, or HTTP violations.", "Similarities overlap: the unsupported lead scored above two correct suggestions. Retrieval only; not a measure of answer correctness."),
        ("PDF citation evaluation", "The 15-page fictional handbook matched expected source and physical page on 30/30 bilingual questions; 4/4 negative cases abstained. No provider calls.", "Synthetic, unreviewed references; correct page mapping does not establish a correct policy answer."),
        ("API access matrix", "22/22 synthetic route checks passed. A fresh dashboard API smoke returned 200 for HR, 403 for candidate/employee, and 401 anonymously; the targeted dashboard file passed 4/4. Run 47350655877 then passed the full suite on the current commit.", "The smoke and mocked recheck do not exercise concurrent revocation; no finite route set proves zero leaks."),
        ("Representative role and counterfactual", "13 fictional profiles were compared with a role summary paraphrased from the <link href='https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/' color='#087E8B'>employer's public Cairo listing</link>. Prior smoke: 10/10 draft pair orderings and one identity counterfactual passed.", "Labels are unreviewed; this is not an official employer rubric or independent HR ranking."),
        ("Policy Q&A and local reranker", "Primary SQLite employee API returned an extractive annual-leave passage cited as [pol-leave] and abstained on an unsupported leave-day count. A separate synthetic Groq smoke returned a cited answer; the local reranker ranked expected sources first on 30/30 authored supported questions and abstained on one negative case.", "Two synthetic API questions do not establish overall answer quality. Generated-answer correctness, provider failure/rate-limit fallbacks, and retrieval labels lack independent human review."),
        ("Mask and stale-review regressions", "Eight focused PostgreSQL checks passed, including the explicit unreviewed-mask block, HR mask revisions, stale graph review recovery, and safe candidate feedback.", "Synthetic cases only; masking may miss identifying information."),
        ("Container hardening", "GitHub Actions smoke reported the Docker demo ready under UID 10001 with a read-only app filesystem, all capabilities dropped, no-new-privileges, and only data/temp writable.", "Local container configuration checks do not establish production readiness."),
        ("Live bilingual interface", "On 4 Dec, a signed-in SQLite browser check verified candidate skill labels and the footer in Arabic and English, then loaded the HR workspace in English. Follow-up code now adds translations for HR controls, dashboard metrics, notification inboxes, audit filters, safety notices, and relevant statuses.", "The browser could not be reattached after these localization changes under low host memory, so the updated UI remains visually unverified. Full candidate/HR journeys and the seven-minute flow remain outstanding."),
        ("PostgreSQL synthetic rehearsal", "Candidate 2 saw only its own application; HR saw both. Dashboard: two applications, two screens, one advanced, one submitted, zero hires, and no time-to-hire value; one interview is scheduled. Handbook retrieval returned excerpts but no answer; hybrid added an unverified sick-leave lead.", "API only; no full seven-minute browser run. Retrieval suggestions are not answers. Provider-enabled answer quality, Calendar/Gmail delivery, and production readiness remain open."),
        ("Mask-gate counterfactual diagnostic", "Four synthetic identity pairs: all 4/4 unreviewed screening calls were blocked (409), candidate access to HR screening/mask returned 403, and post-reviewed-mask scores and required-skill flags matched in 4/4.", "The runner selects known fictional identity spans to simulate HR review; this is neither independent masking nor evidence of fairness, anonymity, or ranking equivalence."),
        ("Independent review packets", "Randomized, fillable handoffs are prepared for 10 ranking pairs and 34 policy cases, with import and two-reviewer consensus workflows.", "No reviewer judgments have been returned; private manifests and draft system labels remain unverified."),
        ("Screening-time study", "Reproducible setup creates separate local HR apps with 15 assisted cases each and reviewer-only share folders.", "No reviewer consent, timings, or human judgments collected."),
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
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.extend([verification, PageBreak(), Spacer(1, 3), para("NEXT MILESTONES", styles["eyebrow"]),
                  para("What remains", styles["title"]),
                  para("Close the evidence gaps with independent review and controlled end-to-end checks before presenting the system as a validated hiring product.", styles["subtitle"])])

    milestones = [
        ("Primary data architecture and parity", "Main app remains SQLite. Migrate and close feature gaps before promoting the smaller experimental PostgreSQL app."),
        ("Independent ranking, policy, and fairness review", "Review held-out rankings, bilingual policy answers, citations, and counterfactual cases; approve references and record limits."),
        ("Manual screening-time study", "Packets and isolated assisted apps are prepared. Obtain consent, train both reviewers, complete 30 trials each (15 manual and 15 assisted), and report paired timing with independent outcome review."),
        ("End-to-end Calendar and Gmail validation", "One private, attendee-free synthetic Calendar create/remove/local-cancel sequence succeeded; another create was uncertain and later returned 404. Confirm inbox receipt and interrupted-operation recovery; no candidate or teammate email was sent."),
        ("Bilingual, provider-enabled demo", "Candidate language changes and the English HR workspace were checked in a browser. Recheck the expanded HR localization in both languages, complete the seven-minute runbook, and rehearse the provider path with failure and rate-limit fallbacks."),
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
