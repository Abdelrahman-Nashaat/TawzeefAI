"""Local HR-managed knowledge documents; content is always untrusted data."""

import asyncio
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StrictInt, field_validator

from app.admin_users import authorize_content_manager, require_content_manager
from app.auth import User, require_roles
from app.db import connect
from app.document_text import (
    MAX_FILE_BYTES,
    MAX_TEXT_CHARS,
    OCR_NOTICE,
    DocumentTextError,
    extract_docx_sections,
    extract_pdf_pages,
    extract_pdf_pages_with_ocr,
    require_ocr_enabled,
)

router = APIRouter(prefix="/api/knowledge")
HR = Annotated[User, Depends(require_roles("hr"))]
ContentManager = Annotated[User, Depends(require_content_manager)]
Audience = Literal["public", "staff", "hr"]
Collection = Literal["legacy_unclassified", "handbook", "job_description", "past_hire_patterns"]

_PDF_MARKDOWN_HEADING = re.compile(r'^[ \t]{0,3}#{1,6}[ \t]+([^\r\n]{1,200}?)[ \t]*$')
_MAX_PDF_HEADINGS = 1000
_MAX_SELECTED_HEADINGS = 100


def pdf_preview_digest(pages: list[dict], ocr_pages: list[int] | None, content: bytes,
                       language: str | None) -> str:
    raw = json.dumps({'pages': pages, 'ocr_pages': ocr_pages, 'language': language,
                      'file_sha256': hashlib.sha256(content).hexdigest()}, sort_keys=True,
                     ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def annotate_pdf_selected_pages(pages: list[dict], marks: list[dict]) -> list[dict]:
    """Split only at reviewer-selected page/line coordinates in extracted text."""
    if not isinstance(marks, list) or not 1 <= len(marks) <= _MAX_SELECTED_HEADINGS:
        raise ValueError('Select between 1 and 100 heading lines.')
    selected = set()
    for mark in marks:
        if (not isinstance(mark, dict) or set(mark) != {'page', 'line'}
                or type(mark['page']) is not int or type(mark['line']) is not int
                or not 1 <= mark['page'] <= len(pages) or mark['line'] < 0):
            raise ValueError('Invalid heading selection.')
        key = (mark['page'], mark['line'])
        if key in selected:
            raise ValueError('A heading line cannot be selected twice.')
        selected.add(key)
    result, current, found = [], None, set()
    for page in pages:
        text, spans, positions = page['text'], [], []
        start = position = 0
        for line_index, line in enumerate(text.splitlines(keepends=True)):
            key = (page['page'], line_index)
            if key in selected:
                label = line.strip()
                if not label or len(label) > 200 or any(ord(c) < 32 for c in label):
                    raise ValueError('Selected headings must contain 1–200 printable characters.')
                found.add(key)
                positions.append(line_index)
                if position > start:
                    spans.append({'start': start, 'end': position, 'section': current})
                current, start = label, position
            position += len(line)
        if start < len(text):
            spans.append({'start': start, 'end': len(text), 'section': current})
        result.append({'page': page['page'], 'text': text,
                       'selected_headings_v1': positions, 'selected_sections_v1': spans})
    if found != selected:
        raise ValueError('A selected heading line does not exist.')
    return result


def annotate_pdf_markdown_pages(pages: list[dict]) -> list[dict]:
    """Preserve text and mark only literal Markdown heading lines across PDF pages.

    A section carries to the next physical page until a new explicit heading.
    These hints do not infer typography, reading order, or document semantics.
    """
    result = []
    current = None
    headings = 0
    for page in pages:
        text = page['text']
        spans = []
        start = position = 0
        for line in text.splitlines(keepends=True):
            match = _PDF_MARKDOWN_HEADING.fullmatch(line.rstrip('\r\n'))
            title = match.group(1).strip() if match else ''
            if title:
                headings += 1
                if headings > _MAX_PDF_HEADINGS:
                    raise ValueError('PDF contains too many explicit headings')
                if position > start:
                    spans.append({'start': start, 'end': position, 'section': current})
                current, start = title, position
            position += len(line)
        if start < len(text):
            spans.append({'start': start, 'end': len(text), 'section': current})
        result.append({'page': page['page'], 'text': text, 'markdown_sections_v1': spans})
    return result


def initialize_knowledge_documents(path: str | Path, *, include_samples: bool = False) -> None:
    with connect(path) as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS knowledge_documents (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                audience TEXT NOT NULL CHECK (audience IN ('public', 'staff', 'hr')),
                filename TEXT,
                text TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );
            CREATE INDEX IF NOT EXISTS knowledge_documents_audience ON knowledge_documents(audience);
            CREATE TABLE IF NOT EXISTS knowledge_document_audit (
                id INTEGER PRIMARY KEY,
                document_id INTEGER NOT NULL REFERENCES knowledge_documents(id),
                actor_id INTEGER NOT NULL REFERENCES users(id),
                action TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );
            CREATE TABLE IF NOT EXISTS knowledge_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                include_sample_policies INTEGER NOT NULL CHECK (include_sample_policies IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS knowledge_settings_audit (
                id INTEGER PRIMARY KEY,
                actor_id INTEGER NOT NULL REFERENCES users(id),
                include_sample_policies INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );
            """
        )
        columns = {row['name'] for row in db.execute('PRAGMA table_info(knowledge_documents)')}
        if 'active' not in columns:
            db.execute('ALTER TABLE knowledge_documents ADD COLUMN active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))')
        if 'pages_json' not in columns:
            db.execute('ALTER TABLE knowledge_documents ADD COLUMN pages_json TEXT')
        if 'collection' not in columns:
            db.execute("""ALTER TABLE knowledge_documents ADD COLUMN collection TEXT NOT NULL
                DEFAULT 'legacy_unclassified' CHECK (collection IN
                ('legacy_unclassified', 'handbook', 'job_description', 'past_hire_patterns'))""")
        if 'job_id' not in columns:
            db.execute('ALTER TABLE knowledge_documents ADD COLUMN job_id TEXT REFERENCES jobs(id)')
        if 'sections_json' not in columns:
            db.execute('ALTER TABLE knowledge_documents ADD COLUMN sections_json TEXT')
        if 'ocr_pages_json' not in columns:
            db.execute('ALTER TABLE knowledge_documents ADD COLUMN ocr_pages_json TEXT')
        db.execute('INSERT OR IGNORE INTO knowledge_settings (id, include_sample_policies) VALUES (1, ?)', (int(include_samples),))


def clean_title(value: str) -> str:
    title = " ".join(value.split())
    if not title or len(title) > 200 or any(ord(char) < 32 for char in title):
        raise ValueError("Title must contain 1–200 printable characters")
    return title


def clean_filename(value: str) -> str:
    # Store only a basename; never use this value as a filesystem path.
    filename = PurePosixPath(value.replace("\\", "/")).name
    if not filename or len(filename) > 255 or any(ord(char) < 32 for char in filename):
        raise ValueError("Invalid filename")
    return filename


class TextDocument(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    audience: Audience
    collection: Collection = 'legacy_unclassified'
    job_id: str | None = Field(default=None, min_length=1, max_length=64, pattern=r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    page: StrictInt | None = Field(default=None, ge=1, le=100000)
    section: str | None = Field(default=None, max_length=200)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return clean_title(value)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Document text cannot be blank or contain null characters")
        return value.strip()

    @field_validator("section")
    @classmethod
    def validate_section(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value or any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("Section must be a nonempty single-line value")
        return value


def store_document(path: str | Path, user: User, title: str, audience: str, text: str, filename: str | None,
                   pages: list[dict] | None = None, collection: Collection = 'legacy_unclassified',
                   job_id: str | None = None, sections: list[dict] | None = None,
                   ocr_pages: list[int] | None = None, authorize=None) -> dict:
    if collection not in ('legacy_unclassified', 'handbook', 'job_description', 'past_hire_patterns'):
        raise ValueError('Unsupported knowledge collection')
    # Historical hire patterns must never become public through their audience.
    if collection == 'past_hire_patterns':
        audience = 'hr'
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        if authorize is not None:
            authorize(db)
        if job_id is not None and not db.execute('SELECT 1 FROM jobs WHERE id = ?', (job_id,)).fetchone():
            raise HTTPException(status_code=422, detail='Unknown job identifier')
        cursor = db.execute(
            "INSERT INTO knowledge_documents (title,audience,filename,text,created_by,pages_json,collection,job_id,sections_json,ocr_pages_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (title, audience, filename, text, user.id, json.dumps(pages, ensure_ascii=False) if pages is not None else None, collection, job_id, json.dumps(sections, ensure_ascii=False) if sections is not None else None, json.dumps(ocr_pages) if ocr_pages is not None else None),
        )
        db.execute(
            "INSERT INTO knowledge_document_audit (document_id,actor_id,action) VALUES (?,?,'created')",
            (cursor.lastrowid, user.id),
        )
        row = db.execute(
            "SELECT id,title,audience,collection,job_id,filename,created_at FROM knowledge_documents WHERE id=?", (cursor.lastrowid,)
        ).fetchone()
        result = dict(row)
        if pages is not None:
            result.update(page_count=len(pages), pages_with_text=sum(bool(page['text']) for page in pages),
                          notice=OCR_NOTICE if ocr_pages is not None else 'Only extractable text is indexed; blank or scanned pages are not processed with OCR.')
        result['ocr_pages'] = ocr_pages
        if authorize is not None:
            authorize(db)
        return result


def authorized_documents_in_db(db, role: str, *, collection: str | None = None,
                               job_id: str | None = None) -> list[dict]:
    """Apply role and metadata restrictions in the caller's transaction."""
    allowed = {"candidate": ("public",), "employee": ("public", "staff"), "hr": ("public", "staff", "hr")}.get(role, ())
    if not allowed:
        return []
    placeholders = ",".join("?" for _ in allowed)
    rows = db.execute(
        f"""SELECT id,title,audience,text,pages_json,collection,job_id,sections_json,ocr_pages_json FROM knowledge_documents
            WHERE active = 1 AND audience IN ({placeholders}) AND
            (collection IN ('legacy_unclassified','handbook','job_description') OR
             (collection = 'past_hire_patterns' AND ? = 'hr')) AND
            (? IS NULL OR collection = ?) AND (? IS NULL OR job_id = ?) ORDER BY id""",
        (*allowed, role, collection, collection, job_id, job_id),
    ).fetchall()
    return [dict(row) for row in rows]


def fetch_authorized_documents(path: str | Path, role: str, *, collection: str | None = None,
                               job_id: str | None = None) -> list[dict]:
    """Return role-authorized documents matching the optional metadata filters."""
    with connect(path) as db:
        return authorized_documents_in_db(db, role, collection=collection, job_id=job_id)


@router.get("/documents")
def list_documents(request: Request, user: ContentManager):
    with connect(request.app.state.database_path) as db:
        if user.role == 'hr':
            rows = db.execute(
                "SELECT id,title,audience,collection,job_id,filename,created_at,active,ocr_pages_json FROM knowledge_documents ORDER BY id DESC"
            )
        else:
            rows = db.execute("""SELECT id,title,audience,collection,job_id,filename,created_at,active,ocr_pages_json
                FROM knowledge_documents WHERE collection IN ('handbook','job_description') ORDER BY id DESC""")
        return [{**{k: row[k] for k in row.keys() if k != 'ocr_pages_json'}, 'active': bool(row['active']),  # noqa: SIM118
                 'ocr_pages': json.loads(row['ocr_pages_json']) if row['ocr_pages_json'] is not None else None} for row in rows]


@router.post('/documents/{document_id}/deactivate')
def deactivate_document(document_id: int, request: Request, user: ContentManager):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN IMMEDIATE')
        authorize_content_manager(db, request, user)
        row = db.execute('SELECT * FROM knowledge_documents WHERE id = ?', (document_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail='Document not found')
        if user.role != 'hr' and row['collection'] not in ('handbook', 'job_description'):
            raise HTTPException(status_code=404, detail='Document not found')
        if not row['active']:
            raise HTTPException(status_code=409, detail='Document is already inactive')
        db.execute('UPDATE knowledge_documents SET active = 0 WHERE id = ?', (document_id,))
        db.execute(
            "INSERT INTO knowledge_document_audit (document_id,actor_id,action) VALUES (?,?,'deactivated')",
            (document_id, user.id),
        )
        return {'id': row['id'], 'title': row['title'], 'audience': row['audience'], 'collection': row['collection'], 'job_id': row['job_id'],
                'filename': row['filename'], 'created_at': row['created_at'], 'active': False}


def include_sample_policies(path: str | Path) -> bool:
    with connect(path) as db:
        row = db.execute('SELECT include_sample_policies FROM knowledge_settings WHERE id = 1').fetchone()
        return bool(row['include_sample_policies']) if row is not None else False


async def _extract_upload(request: Request, filename: str, ocr: bool, language: str):
    """Bound concurrent knowledge uploads, body buffering and local extraction."""
    if not hasattr(request.app.state, 'knowledge_extract_limiter'):
        request.app.state.knowledge_extract_limiter = asyncio.Semaphore(2)
    limiter = request.app.state.knowledge_extract_limiter
    try:
        await asyncio.wait_for(limiter.acquire(), timeout=15)
    except TimeoutError:
        raise HTTPException(status_code=503, detail='Document extraction is busy; retry shortly.') from None
    try:
        chunks = bytearray()
        async for chunk in request.stream():
            if len(chunks) + len(chunk) > MAX_FILE_BYTES:
                raise HTTPException(status_code=413, detail='File exceeds 5 MiB limit')
            chunks.extend(chunk)
        content = bytes(chunks)
        try:
            if ocr:
                require_ocr_enabled()
                pages, ocr_pages = await run_in_threadpool(extract_pdf_pages_with_ocr, filename, content, language)
                text, sections = '\n'.join(page['text'] for page in pages if page['text']), None
            elif filename.lower().endswith('.pdf'):
                pages = await run_in_threadpool(extract_pdf_pages, filename, content)
                ocr_pages, sections = None, None
                text = '\n'.join(page['text'] for page in pages if page['text'])
            else:
                pages, ocr_pages = None, None
                text, sections = await run_in_threadpool(extract_docx_sections, filename, content)
        except DocumentTextError as exc:
            raise HTTPException(status_code=422, detail={'code': exc.code, 'message': str(exc)}) from exc
        return content, text, pages, sections, ocr_pages
    finally:
        limiter.release()


@router.post('/pdf-section-preview')
async def preview_pdf_sections(request: Request, user: ContentManager, filename: str,
                               ocr: bool = False, ocr_language: Literal['eng', 'eng+ara'] = 'eng'):
    """Preview untrusted PDF text for explicit heading selection without storing it."""
    try:
        filename = clean_filename(filename)
        if not filename.lower().endswith('.pdf'):
            raise ValueError('Only PDF documents support heading preview.')
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    content, _, pages, _, ocr_pages = await _extract_upload(request, filename, ocr, ocr_language)
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN')
        authorize_content_manager(db, request, user)
    display_pages = [{**page, 'lines': page['text'].splitlines()} for page in pages]
    return {'pages': display_pages, 'ocr_pages': ocr_pages,
            'source_sha256': pdf_preview_digest(pages, ocr_pages, content, ocr_language if ocr else None),
            'notice': 'Select headings by page and zero-based line index; extracted text and OCR can be inaccurate.'}


class KnowledgeSettings(BaseModel):
    include_sample_policies: bool = Field(strict=True)


@router.get('/settings')
def get_settings(request: Request, user: HR):
    return {'include_sample_policies': include_sample_policies(request.app.state.database_path)}


@router.post('/settings')
def set_settings(payload: KnowledgeSettings, request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('UPDATE knowledge_settings SET include_sample_policies = ? WHERE id = 1',
                   (int(payload.include_sample_policies),))
        db.execute('INSERT INTO knowledge_settings_audit (actor_id,include_sample_policies) VALUES (?,?)',
                   (user.id, int(payload.include_sample_policies)))
    return {'include_sample_policies': payload.include_sample_policies}


@router.post("/documents/text", status_code=201)
def add_text_document(payload: TextDocument, request: Request, user: ContentManager):
    if user.role != 'hr' and payload.collection not in ('handbook', 'job_description'):
        raise HTTPException(status_code=403, detail='Administrators may manage handbook and job description documents only')
    sections = ([{'section': payload.section, 'text': payload.text, 'page': payload.page, 'heading': False}]
                if payload.section is not None or payload.page is not None else None)
    return store_document(request.app.state.database_path, user, payload.title, payload.audience, payload.text, None,
                          collection=payload.collection, job_id=payload.job_id,
                          sections=sections,
                          authorize=lambda db: authorize_content_manager(db, request, user))


@router.post("/documents", status_code=201)
async def add_document(request: Request, user: ContentManager, title: str, audience: Audience, filename: str,
                       collection: Collection = 'legacy_unclassified',
                       job_id: Annotated[str | None, Query(min_length=1, max_length=64, pattern=r'^[a-z0-9]+(?:-[a-z0-9]+)*$')] = None,
                       ocr: bool = False, ocr_language: Literal['eng', 'eng+ara'] = 'eng',
                       pdf_markdown_sections: bool = False,
                       pdf_selected_headings: Annotated[str | None, Query(max_length=8000)] = None,
                       pdf_preview_sha256: Annotated[str | None, Query(pattern=r'^[a-f0-9]{64}$')] = None):
    if user.role != 'hr' and collection not in ('handbook', 'job_description'):
        raise HTTPException(status_code=403, detail='Administrators may manage handbook and job description documents only')
    try:
        title = clean_title(title)
        filename = clean_filename(filename)
        if pdf_markdown_sections and not filename.lower().endswith('.pdf'):
            raise ValueError('Explicit PDF sections are available only for PDF uploads')
        if bool(pdf_selected_headings) != bool(pdf_preview_sha256):
            raise ValueError('Selected headings and preview fingerprint must be provided together.')
        if pdf_selected_headings and (pdf_markdown_sections or not filename.lower().endswith('.pdf')):
            raise ValueError('Selected headings require a PDF and cannot be combined with Markdown detection.')
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    content, text, pages, sections, ocr_pages = await _extract_upload(request, filename, ocr, ocr_language)
    try:
        if pdf_selected_headings:
            if pdf_preview_sha256 != pdf_preview_digest(pages, ocr_pages, content, ocr_language if ocr else None):
                raise HTTPException(status_code=409, detail='PDF extraction differs from the preview; select headings again.')
            try:
                marks = json.loads(pdf_selected_headings)
                pages = annotate_pdf_selected_pages(pages, marks)
            except (ValueError, TypeError) as exc:
                raise HTTPException(status_code=422, detail='Invalid PDF heading selection.') from exc
        elif pdf_markdown_sections:
            try:
                pages = annotate_pdf_markdown_pages(pages)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DocumentTextError as exc:
        raise HTTPException(status_code=422, detail={"code": exc.code, "message": str(exc)}) from exc
    result = store_document(request.app.state.database_path, user, title, audience, text, filename, pages,
                            collection=collection, job_id=job_id, sections=sections, ocr_pages=ocr_pages,
                            authorize=lambda db: authorize_content_manager(db, request, user))
    if pdf_markdown_sections:
        count = sum(1 for page in pages for line in page['text'].splitlines()
                    if (match := _PDF_MARKDOWN_HEADING.fullmatch(line)) and match.group(1).strip())
        result.update(pdf_markdown_headings=count,
                      section_notice='Only literal Markdown headings were recognized. Section labels carry across '
                                     'pages until another marked heading; unmarked headings are not detected. '
                                     'Check the source and reading order.')
    if pdf_selected_headings:
        result.update(pdf_selected_heading_count=len(marks),
                      section_notice='Headings were selected by HR from extracted text; review source pages and reading order.')
    return result
