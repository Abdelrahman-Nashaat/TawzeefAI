"""HR creation of local jobs, with validation and an atomic audit event."""

import hashlib
import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.admin_users import authorize_content_manager, require_content_manager
from app.auth import User
from app.db import connect

router = APIRouter(prefix='/api')
ContentManager = Annotated[User, Depends(require_content_manager)]


def initialize_jobs_admin(path: str | Path) -> None:
    with connect(path) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS job_audit_events (
            id INTEGER PRIMARY KEY,
            job_id TEXT NOT NULL REFERENCES jobs(id),
            actor_id INTEGER NOT NULL REFERENCES users(id),
            action TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )''')


def _clean_item(value: str, *, limit: int = 200) -> str:
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError('Control characters are not allowed')
    cleaned = ' '.join(value.split())
    if not cleaned or len(cleaned) > limit:
        raise ValueError('Value must be non-empty and within the length limit')
    return cleaned


class JobCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')

    id: str = Field(min_length=1, max_length=64, pattern=r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
    title: str = Field(min_length=1, max_length=200)
    location: str = Field(min_length=1, max_length=200)
    required_skills: list[str] = Field(min_length=1, max_length=50)
    preferred_skills: list[str] = Field(max_length=50)
    responsibilities: list[str] = Field(min_length=1, max_length=50)

    @field_validator('title', 'location')
    @classmethod
    def clean_text(cls, value: str) -> str:
        return _clean_item(value)

    @field_validator('required_skills', 'preferred_skills', 'responsibilities')
    @classmethod
    def clean_entries(cls, value: list[str]) -> list[str]:
        return [_clean_item(item) for item in value]


class JobUpdate(JobCreate):
    expected_revision: str = Field(pattern=r'^[0-9a-f]{64}$')


def job_data(row) -> dict:
    result = dict(row)
    for key in ('required_skills', 'preferred_skills', 'responsibilities'):
        result[key] = json.loads(result[key])
    return result


def job_revision(job: dict) -> str:
    serialized = json.dumps(job, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(serialized.encode('utf-8')).hexdigest()


@router.post('/jobs', status_code=201)
def create_job(payload: JobCreate, request: Request, user: ContentManager):
    with connect(request.app.state.database_path) as db:
        # Serialize the conflict check with insertion and the audit event.
        db.execute('BEGIN IMMEDIATE')
        authorize_content_manager(db, request, user)
        if db.execute('SELECT 1 FROM jobs WHERE id = ?', (payload.id,)).fetchone():
            raise HTTPException(status_code=409, detail='Job identifier already exists')
        db.execute(
            '''INSERT INTO jobs (id, title, location, required_skills, preferred_skills, responsibilities)
               VALUES (?, ?, ?, ?, ?, ?)''',
            (payload.id, payload.title, payload.location,
             json.dumps(payload.required_skills, ensure_ascii=False),
             json.dumps(payload.preferred_skills, ensure_ascii=False),
             json.dumps(payload.responsibilities, ensure_ascii=False)),
        )
        db.execute(
            "INSERT INTO job_audit_events (job_id, actor_id, action) VALUES (?, ?, 'created')",
            (payload.id, user.id),
        )
        return payload.model_dump()


@router.get('/jobs/managed')
def list_managed_jobs(request: Request, user: ContentManager):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN')
        authorize_content_manager(db, request, user)
        rows = db.execute('SELECT * FROM jobs ORDER BY title,id').fetchall()
        result = []
        for row in rows:
            job = job_data(row)
            result.append({**job, 'revision': job_revision(job)})
        return result


@router.put('/jobs/{job_id}')
def update_job(job_id: str, payload: JobUpdate, request: Request, user: ContentManager):
    if job_id != payload.id:
        raise HTTPException(status_code=422, detail='Job ID does not match')
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN IMMEDIATE')
        authorize_content_manager(db, request, user)
        current = db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail='Job not found')
        current_data = job_data(current)
        if job_revision(current_data) != payload.expected_revision:
            raise HTTPException(status_code=409, detail='Job changed; reload before editing')
        if db.execute('SELECT 1 FROM applications WHERE job_id=? LIMIT 1', (job_id,)).fetchone():
            raise HTTPException(status_code=409, detail='Job has applications; create a new job instead')
        db.execute('''UPDATE jobs SET title=?,location=?,required_skills=?,preferred_skills=?,responsibilities=?
            WHERE id=?''', (payload.title, payload.location, json.dumps(payload.required_skills, ensure_ascii=False),
            json.dumps(payload.preferred_skills, ensure_ascii=False), json.dumps(payload.responsibilities, ensure_ascii=False), job_id))
        db.execute("INSERT INTO job_audit_events (job_id,actor_id,action) VALUES (?,?,'updated')", (job_id, user.id))
        updated = db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
        job = job_data(updated)
        return {**job, 'revision': job_revision(job)}
