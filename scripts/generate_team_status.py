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
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = (
    ROOT / "output" / "pdf" / "TawzeefAI-Team-Status.pdf",
    ROOT / "output" / "pdf" / "TawzeefAI-Team-Status-2026-12-07.pdf",
)
REPORT_DATE = "07 DEC 2026"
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
        "small": ParagraphStyle("small", parent=base["BodyText"], fontName=font, fontSize=5.9,
                                 leading=6.6, textColor=INK),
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
        title="TawzeefAI Team Status - 7 December 2026",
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
        ("1,624", "tests passed in last completed CI run"),
        ("31 / 31", "synthetic access checks"),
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
        "Policy assistant: Role-aware collection/job/section filters, citations, abstention, and explicit Groq generation. PostgreSQL collection filters retain matching bundled samples while excluding HR-only hire patterns from candidate results; optional local semantic and PostgreSQL/pgvector retrieval.",
        "Scheduling and agent workflow: Local booking, per-HR booking-notice inbox, and HR-reviewed PostgreSQL batch release of candidate-specific slots; resumable reviews, aggregate and per-job dashboards with a 30-day UTC screening chart, account admin, and optional Google integrations. SQLite and PostgreSQL Gmail outboxes retain generation-specific attempts; HR recovery uses a cross-process lock and an audited attestation after Gmail inspection. The SQLite HR browser flow was verified on synthetic data: an uncertain email attempt was attested as not sent and safely marked rejected without sending. A separate authorized synthetic message sent through the connected Gmail service was accepted, but recipient inbox receipt is unverified; this did not exercise the app outbox. No candidate or teammate was emailed. PostgreSQL HR can request a confirmed, read-only Groq review using only job requirements, workflow state, and de-identified skill flags.",
        "Candidate self-service: PostgreSQL candidates can save application-status questions; turns refresh current status, eligible slots, and their own scheduled interview while withholding résumé content, screening scores, and HR notes.",
        "Account-administrator content access: Administrators can manage jobs and handbook/job-description documents in both app modes. Job edits use revision checks and are blocked after submissions; candidate records and HR-only historical-pattern documents remain restricted.",
        "Bilingual interface: Candidate and HR controls, application stages, feedback ranges, safety notices, and interview dates switch between English and Arabic. PostgreSQL HR/candidate pages and the primary SQLite HR overview were checked in both directions; the candidate application-status conversation, selected application, current stage, and application-card status were also verified in a live isolated PostgreSQL browser run. User-provided titles and names stay verbatim.",
        "Bias mitigation brief: The name-associated gender risk, reviewed-mask control, four-pair synthetic counterfactual result, and limits of that evidence are documented.",
        "Dataset due diligence: The suggested public sources are identified and their host metadata reviewed; unlicensed or privacy-sensitive résumé collections remain excluded in favor of synthetic fixtures.",
        "PostgreSQL experiment: Separate synthetic app with HR-reviewed résumé masks, opt-in pgvector retrieval and OCR, exact-span field reviews, atomic reviewed evidence bundles, criterion-level weighted rubric judgments, two audited per-job human-review queues, filtered recruitment and rubric audit timelines, and bounded exact normalized CV duplicate review. Duplicate responses omit résumé text and do not claim fraud detection. Queue summaries omit résumé text; rubric audit metadata covers criteria, evidence, assessments, candidate feedback publication/withdrawal, and threshold changes. The shared rubric UI supports source-bound candidate feedback publication and uncertainty-aware, job-wide assessment comparison. Candidate details stay redacted and access-controlled. An optional local screening worker now uses reviewed-mask gating, fenced leases, bounded retries, stale-input checks, and separate system-worker results; it does not advance or reject candidates. A dedicated regression passed locally against disposable PostgreSQL and in CI: it checks the mask gate, HR requeue, worker attribution, unchanged application status, and superseding a result when the job changes during screening. HR can add project or education criteria before applications arrive; candidate evidence details are opt-in. A 58-table synthetic rehearsal verifies a migrated interview read, attempt history, HR slot creation, candidate booking/cancellation, offer presentation/acceptance, and HR hire recording. Bounded PDF/DOCX knowledge imports retain section/page metadata, source hashes, and audit records; eight focused PostgreSQL integration tests passed locally. The 7 December synthetic PostgreSQL retrieval diagnostic found expected sources first for 30/30 supported questions and abstained on 4/4 unsupported questions. Enabling the pinned local cross-encoder kept the same retrieval counts but raised median hybrid latency from 84.1 to 223.5 ms across 34 synthetic hybrid queries; it showed no retrieval gain on this set. No authorization, filter, citation, or HTTP errors were recorded. Full CI run 47720337411 on dc2f741 passed: 1,624 passed, 13 skipped, and two warnings (OpenTelemetry deprecation and Pydantic job-id alias warning) in 786.32 seconds; Ruff and Docker hardening smoke passed. CodeQL, all three Analyze checks, and GitGuardian passed on the PR commit. PostgreSQL remains experimental and SQLite remains primary.",
        "Decision review binding: The PostgreSQL HR browser flow previews the current masked résumé and job requirements before advancement or rejection. When submitted, its short-lived one-time reference binds the HR actor and session to the source, job, mask revision, and application status; stale or replayed references are rejected.",
        "Rubric-supported advancement: The primary SQLite decision API now accepts an audit event from the latest human assessment. It rechecks the résumé evidence, criteria, and full job fingerprint; old, tampered, or stale reviews cannot authorize advancement.",
        "Reviewed-mask gate: Screening, matching, rubric evidence, and model-proposed evidence are blocked until HR saves a current reviewed mask. Source or mask changes stale prior review and derived approvals; stale updates return a conflict.",
        "Human decision gates: Model suggestions do not make hiring decisions. Demo data is synthetic; the app is not ready for real applicant data or public deployment.",
    ]
    story.append(Table([[para(f"<font color='#087E8B'>•</font> {text}", styles["small"]) ] for text in implemented],
                       colWidths=[7.34 * inch], style=TableStyle([
                           ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 1),
                           ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                       ])))
    rows = [
        ("CHECK", "OBSERVED RESULT", "LIMIT"),
        ("GitHub CI and security", "Full CI run 47720337411 passed on dc2f741: 1,624 passed, 13 skipped, and two warnings (OpenTelemetry deprecation and Pydantic job-id alias warning) in 786.32 seconds. Ruff, Docker hardening smoke, CodeQL, all three Analyze checks, and GitGuardian passed on the PR commit.", "Automated synthetic coverage does not replace independent hiring-quality, fairness, or release review."),
        ("Capstone fixture evaluation", "10/10 synthetic ranking pairs ordered as labeled; 30/30 bilingual policy cases retrieved an expected source at rank 1; 4/4 negative cases abstained.", "Draft labels only; source retrieval is not answer correctness, hiring accuracy, or fairness evidence."),
        ("PostgreSQL hybrid and reranker diagnostic", "Across 30 bilingual supported and 4 unsupported synthetic cases, lexical and hybrid retrieval each found the expected first excerpt in 30/30 and abstained on 4/4. The pinned local cross-encoder preserved these counts; median hybrid latency rose from 84.1 to 223.5 ms across 34 queries.", "Draft labels remain unreviewed; no retrieval gain appeared on this set. Source retrieval does not establish answer correctness; local latency is not production performance."),
        ("PDF citation evaluation", "The 15-page fictional handbook matched expected source and physical page on 30/30 bilingual questions; 4/4 negative cases abstained. No provider calls.", "Synthetic, unreviewed references; correct page mapping does not establish a correct policy answer."),
        ("Role and content permissions", "31/31 primary-SQLite synthetic checks passed. 41 focused access, conversation, and metadata-filter tests passed, including HR-only past-hire denial. PostgreSQL CI also denied candidates HR routes and cross-candidate reads.", "Fixed routes only; not proof of zero leaks across the system or production security."),
        ("Representative role and counterfactual", "13 fictional profiles were compared with a role summary paraphrased from the <link href='https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/' color='#087E8B'>employer's public Cairo listing</link>. Prior smoke: 10/10 draft pair orderings and one identity counterfactual passed.", "Labels are unreviewed; this is not an official employer rubric or independent HR ranking."),
        ("Policy answers and local reranker", "Primary SQLite employee API returned an extractive annual-leave passage cited as [pol-leave] and abstained on an unsupported leave-day count. A separate synthetic Groq smoke returned a cited answer; the local reranker ranked expected sources first on 30/30 authored supported questions and abstained on one negative case.", "Two synthetic API questions do not establish overall answer quality. Generated-answer correctness, provider failure/rate-limit fallbacks, and retrieval labels lack independent human review."),
        ("Mask and stale-review regressions", "Eight focused PostgreSQL checks passed, including the explicit unreviewed-mask block, HR mask revisions, stale graph review recovery, and safe candidate feedback.", "Synthetic cases only; masking may miss identifying information."),
        ("Container and observability", "GitHub Actions smoke reported the Docker demo ready under UID 10001 with a read-only app filesystem, all capabilities dropped, no-new-privileges, and only data/temp writable. Optional OpenTelemetry traces and request metrics are wired for both database modes; a local OTLP receiver accepted exports, with synthetic URL identifiers absent.", "Telemetry is disabled by default. No team collector or dashboard has been configured; request bodies, query strings, headers, and exception messages are omitted."),
        ("Live bilingual interface", "Signed-in PostgreSQL HR and primary SQLite HR overview switched between English/LTR and Arabic/RTL. Candidate application-status conversations, selected-application labels, current-stage answers, and application-card status were checked live in both directions using a fresh disposable PostgreSQL schema. Unrecognized résumé text stayed verbatim.", "This focused audit does not cover every role, page, error state, OCR option, or fallback. User-supplied job titles and names remain verbatim."),
        ("PostgreSQL migration and workflow parity", "The 58-table rehearsal passed a synthetic interview-to-hire journey. Latest OpenAPI inventory: 101 shared contracts (123 SQLite; 154 PostgreSQL). Eight focused PostgreSQL integration tests cover DOCX/PDF import, source hashes, audit records, retrieval, and stale-preview/role checks; full CI run 47720337411 passed. Separate diagnostics measured lexical, hybrid, and pinned cross-encoder retrieval on fictional handbook cases.", "SQLite remains primary; matching contracts, focused tests, and one journey do not prove full parity or production cutover. The small draft set showed no reranker retrieval gain; memory and production performance remain unknown."),
    ]
    table_data = []
    for i, row in enumerate(rows):
        styles_key = "table_header" if i == 0 else "small"
        table_data.append([para(cell, styles[styles_key]) for cell in row])
    col_widths = [1.20 * inch, 3.55 * inch, 2.59 * inch]
    verification = Table(table_data[:-1], colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    verification_tail = Table([table_data[0], table_data[-1]], colWidths=col_widths,
                              repeatRows=1, splitByRow=0, hAlign="LEFT")
    verification_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("BACKGROUND", (0, 1), (-1, -1), WHITE),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 0.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.2),
    ])
    verification.setStyle(verification_style)
    verification_tail.setStyle(verification_style)
    story.extend([para("Verification snapshot", styles["section"]), verification, verification_tail,
        Spacer(1, 3), KeepTogether([
        para("NEXT MILESTONES", styles["eyebrow"]),
        para("What remains", styles["title"]),
        para("Close the evidence gaps with independent review and controlled end-to-end checks before presenting the system as a validated hiring product.", styles["subtitle"]),
    ])])

    milestones = [
        ("Primary data architecture and parity", "Main app remains SQLite. No-demo PostgreSQL startup and administrator bootstrap now work, the synthetic checkpoint converter passes against disposable PostgreSQL, and migrated interview-to-hire steps have a focused runtime regression. Close graph runtime, query, transaction, route, and workflow gaps before any cutover."),
        ("Independent ranking, policy, and fairness review", "Two blinded reviewer packets are ready, with PDF and JSON instructions warning reviewers to treat résumé text as untrusted and ignore embedded commands. Use them to assess held-out rankings, bilingual policy answers, citations, and counterfactual cases; record judgments and limits. No independent findings have been returned."),
        ("Manual screening-time study", "Two isolated apps contain 15 assisted cases each. Each reviewer has a 30-page printable packet, JSON copy, blank CSV, app map, and ZIP handoff. Obtain consent and train both reviewers, then complete 30 trials each (15 manual and 15 assisted) and report paired timing with independent outcome review. No human observations exist yet."),
        ("End-to-end Calendar and Gmail validation", "One private, attendee-free synthetic Calendar create/remove/local-cancel sequence succeeded; another create was uncertain and later returned 404. PostgreSQL confirmation and cancellation email attempts now support locked, audited HR attestation after Gmail inspection. Inbox receipt and live recovery remain unverified; no candidate or teammate email was sent."),
        ("Seven-minute and provider-enabled demo", "The full isolated automated browser sequence took 12m47s and exceeded the target; it is not a human-presenter timing result. The runbook now proposes a shorter route using disclosed, pre-staged synthetic records while keeping the HR decision and candidate booking live; this route has not been rehearsed. Repeat with title-line heading selection and a timed human presenter. Mocked PostgreSQL checks cover typed read-only tools, discarded model decision prose, session revocation, and HTTP 429 handling. A live provider/browser check remains open and should use a rotated key entered only through a local secret prompt."),
        ("Security and release readiness", "The browser regression no longer constructs executable code dynamically; the latest PR CodeQL run reports no new alerts, and GitGuardian reports no secrets. Repository secret/dependency protections and private vulnerability reporting are enabled. Select and configure a trusted team telemetry collector and dashboard; finish application privacy, broader localization, file-format and deployment review, backup/restore, and load/recovery work before any real applicant data."),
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
