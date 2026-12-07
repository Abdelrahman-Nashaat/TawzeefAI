"""Copy a SQLite application snapshot into an isolated PostgreSQL schema.

The default mode is a deliberately partial rehearsal. An explicit application-demo
mode can create a schema for the separate experimental PostgreSQL demo, but does
not make PostgreSQL the primary application or support production data. Copies can
contain password hashes and résumé text; use synthetic data only.
"""

import argparse
import json
import math
import os
import re
import sqlite3
from pathlib import Path

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from psycopg import sql
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row, tuple_row

SCHEMA_PREFIX = "tawzeef_rehearsal_"
_SCHEMA = re.compile(r"^tawzeef_rehearsal_[a-z0-9_]{1,36}$")
_APPLICATION_SCHEMA = re.compile(r"^tawzeef_exp_[a-z0-9]{8,32}$")
TABLE_COLUMNS = {
    "users": ("id", "username", "display_name", "role", "password_hash", "active"),
    "sessions": ("token_hash", "user_id", "expires_at"),
    "jobs": ("id", "title", "location", "required_skills", "preferred_skills", "responsibilities"),
    "applications": (
        "id",
        "candidate_id",
        "job_id",
        "filename",
        "resume_text",
        "status",
        "created_at",
        "updated_at",
        "score_json",
        "extraction_json",
    ),
    "audit_events": ("id", "application_id", "actor_id", "action", "details", "created_at"),
}
INTEGER_COLUMNS = {
    "users": {"id", "active"},
    "sessions": {"user_id", "expires_at"},
    "jobs": set(),
    "applications": {"id", "candidate_id"},
    "audit_events": {"id", "application_id", "actor_id"},
}
NULLABLE_COLUMNS = {"applications": {"score_json", "extraction_json"}}
_PRIMARY_KEYS = {
    "users": "id",
    "sessions": "token_hash",
    "jobs": "id",
    "applications": "id",
    "audit_events": "id",
}
_IDENTITY_TABLES = (
    "users",
    "applications",
    "audit_events",
    "interviews",
    "interview_slots",
    "job_offers",
    "hr_notifications",
    "slot_audit_events",
    "provisional_snapshots",
    "provisional_threshold_history",
    "resume_field_reviews",
    "rubric_assessments",
    "rubric_criteria",
    "rubric_evidence",
    "rubric_audit_events",
    "rubric_triage_audit",
    "candidate_interview_bookings",
    "candidate_interview_cancellations",
    "hr_interview_cancellations",
    "google_deliveries",
    "google_email_attempts",
    "google_rejected_attempts",
    "cancellation_notices",
    "user_admin_audit",
    "conversations",
    "conversation_messages",
    "knowledge_documents",
    "knowledge_document_audit",
    "knowledge_settings_audit",
    "job_audit_events",
)
# This optional extension copies selected lifecycle tables only.
LIFECYCLE_COLUMNS = {
    "interviews": (
        "id",
        "application_id",
        "candidate_id",
        "start_at",
        "end_at",
        "interviewer",
        "interviewer_key",
        "status",
        "created_by",
        "created_at",
    ),
    "candidate_interview_bookings": ("id", "interview_id", "candidate_id", "created_at"),
    "candidate_interview_booking_reads": ("booking_id", "actor_id", "read_at"),
    "candidate_interview_cancellations": ("id", "interview_id", "candidate_id", "created_at"),
    "candidate_interview_cancellation_reads": ("cancellation_id", "actor_id", "read_at"),
    "hr_interview_cancellations": ("id", "interview_id", "candidate_id", "created_at", "read_at"),
    "slot_batches": ("id", "created_by", "payload", "fingerprint", "status"),
    "google_context_revisions": ("interview_id", "revision"),
    "google_deliveries": (
        "id",
        "interview_id",
        "application_id",
        "kind",
        "recipient",
        "event_id",
        "start_at",
        "end_at",
        "state",
        "provider_id",
        "created_by",
        "created_at",
        "updated_at",
        "calendar_binding",
        "calendar_etag",
        "retry_generation",
        "context_changed_during_send",
    ),
    "google_email_attempts": (
        "id",
        "delivery_id",
        "generation",
        "state",
        "provider_id",
        "created_by",
        "resolved_by",
        "created_at",
        "updated_at",
    ),
    "google_calendar_removals": ("delivery_id", "state", "actor_id", "created_at", "updated_at"),
    "google_delivery_context": ("delivery_id", "candidate_id", "revision"),
    "google_rejected_attempts": (
        "id",
        "delivery_id",
        "generation",
        "kind",
        "recipient",
        "event_id",
        "start_at",
        "end_at",
        "rejected_at",
        "reviewed_by",
        "reviewed_at",
    ),
    "cancellation_notices": (
        "id",
        "interview_id",
        "confirmation_id",
        "application_id",
        "recipient",
        "start_at",
        "end_at",
        "state",
        "provider_id",
        "created_by",
        "resolved_by",
        "created_at",
        "updated_at",
    ),
    "hr_review_references": (
        "reference",
        "application_id",
        "actor_id",
        "session_hash",
        "job_id",
        "status",
        "revision",
        "status_revision",
        "expires_at",
    ),
    "hr_review_status_revisions": ("application_id", "revision"),
    "user_admin_audit": ("id", "actor_id", "target_id", "action", "details", "created_at"),
    "user_admins": ("user_id", "granted_by", "granted_at"),
    "interview_completions": ("interview_id", "recorded_by", "recorded_at"),
    "interview_slots": (
        "id",
        "start_at",
        "end_at",
        "interviewer",
        "interviewer_key",
        "created_by",
        "interview_id",
        "withdrawn",
        "created_at",
        "target_application_id",
        "target_candidate_id",
    ),
    "job_offers": (
        "id",
        "application_id",
        "details",
        "status",
        "created_by",
        "created_at",
        "responded_at",
        "recipient_id",
    ),
    "hr_notifications": ("id", "application_id", "submitted_job_id", "created_at"),
    "hr_notification_reads": ("notification_id", "actor_id", "read_at"),
    "slot_audit_events": ("id", "slot_id", "actor_id", "action", "created_at"),
    "screening_history": ("audit_event_id", "score_json"),
    "provisional_job_revisions": ("job_id", "revision"),
    "provisional_application_revisions": ("application_id", "revision"),
    "provisional_snapshots": (
        "id",
        "application_id",
        "job_id",
        "job_revision",
        "assignment_revision",
        "source_context",
        "source_revision",
        "mask_revision",
        "source_review_status",
        "automatic_masked",
        "additional_masked",
        "score",
        "required_mentioned",
        "required_total",
        "snapshot_kind",
        "created_by",
        "created_at",
    ),
    "auto_provisional_backfill": ("singleton", "after_id"),
    "auto_provisional_jobs": (
        "snapshot_id",
        "state",
        "attempts",
        "lease_token",
        "lease_until",
        "job_id",
        "job_revision",
        "assignment_revision",
        "source_revision",
        "mask_revision",
        "source_review_status",
        "automatic_masked",
        "additional_masked",
        "score",
        "required_mentioned",
        "required_total",
        "completed_at",
    ),
    "auto_provisional_workers": ("worker_id", "last_heartbeat"),
    "provisional_thresholds": ("job_id", "threshold", "version"),
    "provisional_threshold_history": (
        "id",
        "job_id",
        "threshold",
        "version",
        "actor_id",
        "created_at",
    ),
    "resume_mask_state": ("application_id", "source_revision", "mask_revision"),
    "resume_masks": (
        "application_id",
        "revision",
        "source_revision",
        "source_sha256",
        "raw_sha256",
        "spans_json",
        "created_by",
        "created_at",
    ),
    "resume_mask_prior_scores": ("application_id", "mask_revision", "score_json"),
    "resume_field_reviews": (
        "id",
        "application_id",
        "version",
        "source_sha256",
        "fields_json",
        "created_by",
        "created_at",
        "source_context",
    ),
    "rubric_assessments": (
        "id",
        "application_id",
        "actor_id",
        "assessment_json",
        "result_json",
        "created_at",
        "criteria_fingerprint",
        "source_fingerprint",
        "source_context",
        "job_fingerprint",
    ),
    "rubric_audit_events": (
        "id",
        "actor_id",
        "action",
        "job_id",
        "application_id",
        "reference_id",
        "created_at",
    ),
    "rubric_criteria": ("id", "job_id", "category", "label", "created_by", "created_at"),
    "rubric_evidence": (
        "id",
        "application_id",
        "start_offset",
        "end_offset",
        "excerpt",
        "created_by",
        "created_at",
        "source_context",
    ),
    "rubric_publication_revisions": ("application_id", "revision"),
    "rubric_publications": ("application_id", "assessment_id", "snapshot_digest", "published_by"),
    "rubric_triage_audit": ("id", "job_id", "actor_id", "threshold", "version", "created_at"),
    "rubric_triage_thresholds": ("job_id", "threshold", "version"),
    "conversations": ("id", "owner_id", "title", "created_at"),
    "conversation_messages": (
        "id",
        "conversation_id",
        "question",
        "answer",
        "sources_json",
        "mode",
        "notice",
        "created_at",
        "context_role",
        "source_scope",
        "status_application_id",
    ),
    "knowledge_documents": (
        "id",
        "title",
        "audience",
        "filename",
        "text",
        "active",
        "created_by",
        "created_at",
        "pages_json",
        "collection",
        "job_id",
        "sections_json",
        "ocr_pages_json",
    ),
    "knowledge_document_audit": ("id", "document_id", "actor_id", "action", "created_at"),
    "knowledge_settings": ("id", "include_sample_policies"),
    "knowledge_settings_audit": ("id", "actor_id", "include_sample_policies", "created_at"),
    "job_audit_events": ("id", "job_id", "actor_id", "action", "created_at"),
    "recruitment_workflows": ("application_id", "last_step", "updated_at"),
    "graph_review_owners": ("thread_id", "application_id", "owner_id"),
    "graph_screen_revisions": ("application_id", "revision"),
    "graph_interview_revisions": ("interview_id", "revision"),
    "graph_offer_drafts": ("thread_id", "application_id", "owner_id", "details", "expires_at"),
    "graph_offer_revisions": ("application_id", "revision"),
    "graph_rejection_drafts": ("thread_id", "application_id", "owner_id", "reason", "expires_at"),
    "graph_rejection_revisions": ("application_id", "revision"),
}
_OPTIONAL_GRAPH_TABLES = frozenset(
    (
        "graph_review_owners",
        "graph_screen_revisions",
        "graph_interview_revisions",
        "graph_offer_drafts",
        "graph_offer_revisions",
        "graph_rejection_drafts",
        "graph_rejection_revisions",
    )
)
_GRAPH_CHECKPOINT_TABLES = frozenset(("checkpoints", "writes"))
LIFECYCLE_KEYS = {
    "interviews": ("id",),
    "interview_completions": ("interview_id",),
    "candidate_interview_bookings": ("id",),
    "candidate_interview_booking_reads": ("booking_id", "actor_id"),
    "candidate_interview_cancellations": ("id",),
    "candidate_interview_cancellation_reads": ("cancellation_id", "actor_id"),
    "hr_interview_cancellations": ("id",),
    "slot_batches": ("id",),
    "google_context_revisions": ("interview_id",),
    "google_deliveries": ("id",),
    "google_email_attempts": ("id",),
    "google_calendar_removals": ("delivery_id",),
    "google_delivery_context": ("delivery_id",),
    "google_rejected_attempts": ("id",),
    "cancellation_notices": ("id",),
    "hr_review_references": ("reference",),
    "hr_review_status_revisions": ("application_id",),
    "user_admin_audit": ("id",),
    "user_admins": ("user_id",),
    "interview_slots": ("id",),
    "job_offers": ("id",),
    "hr_notifications": ("id",),
    "hr_notification_reads": ("notification_id", "actor_id"),
    "slot_audit_events": ("id",),
    "screening_history": ("audit_event_id",),
    "provisional_job_revisions": ("job_id",),
    "provisional_application_revisions": ("application_id",),
    "provisional_snapshots": ("id",),
    "auto_provisional_backfill": ("singleton",),
    "auto_provisional_jobs": ("snapshot_id",),
    "auto_provisional_workers": ("worker_id",),
    "provisional_thresholds": ("job_id",),
    "provisional_threshold_history": ("id",),
    "resume_mask_state": ("application_id",),
    "resume_masks": ("application_id", "revision"),
    "resume_mask_prior_scores": ("application_id", "mask_revision"),
    "resume_field_reviews": ("id",),
    "rubric_assessments": ("id",),
    "rubric_audit_events": ("id",),
    "rubric_criteria": ("id",),
    "rubric_evidence": ("id",),
    "rubric_publication_revisions": ("application_id",),
    "rubric_publications": ("application_id",),
    "rubric_triage_audit": ("id",),
    "rubric_triage_thresholds": ("job_id",),
    "conversations": ("id",),
    "conversation_messages": ("id",),
    "knowledge_documents": ("id",),
    "knowledge_document_audit": ("id",),
    "knowledge_settings": ("id",),
    "knowledge_settings_audit": ("id",),
    "job_audit_events": ("id",),
    "recruitment_workflows": ("application_id",),
    "graph_review_owners": ("thread_id",),
    "graph_screen_revisions": ("application_id",),
    "graph_interview_revisions": ("interview_id",),
    "graph_offer_drafts": ("thread_id",),
    "graph_offer_revisions": ("application_id",),
    "graph_rejection_drafts": ("thread_id",),
    "graph_rejection_revisions": ("application_id",),
}
LIFECYCLE_INTEGERS = {
    "interviews": {"id", "application_id", "candidate_id", "created_by"},
    "candidate_interview_bookings": {"id", "interview_id", "candidate_id"},
    "candidate_interview_booking_reads": {"booking_id", "actor_id"},
    "candidate_interview_cancellations": {"id", "interview_id", "candidate_id"},
    "candidate_interview_cancellation_reads": {"cancellation_id", "actor_id"},
    "hr_interview_cancellations": {"id", "interview_id", "candidate_id"},
    "slot_batches": {"created_by"},
    "google_context_revisions": {"interview_id", "revision"},
    "google_deliveries": {
        "id",
        "interview_id",
        "application_id",
        "created_by",
        "retry_generation",
        "context_changed_during_send",
    },
    "google_email_attempts": {"id", "delivery_id", "generation", "created_by", "resolved_by"},
    "google_calendar_removals": {"delivery_id", "actor_id"},
    "google_delivery_context": {"delivery_id", "candidate_id", "revision"},
    "google_rejected_attempts": {"id", "delivery_id", "generation", "reviewed_by"},
    "cancellation_notices": {
        "id",
        "interview_id",
        "confirmation_id",
        "application_id",
        "created_by",
        "resolved_by",
    },
    "hr_review_references": {
        "application_id",
        "actor_id",
        "revision",
        "status_revision",
        "expires_at",
    },
    "hr_review_status_revisions": {"application_id", "revision"},
    "user_admin_audit": {"id", "actor_id", "target_id"},
    "user_admins": {"user_id", "granted_by"},
    "interview_completions": {"interview_id", "recorded_by"},
    "interview_slots": {
        "id",
        "created_by",
        "interview_id",
        "withdrawn",
        "target_application_id",
        "target_candidate_id",
    },
    "job_offers": {"id", "application_id", "created_by", "recipient_id"},
    "hr_notifications": {"id", "application_id"},
    "hr_notification_reads": {"notification_id", "actor_id"},
    "slot_audit_events": {"id", "slot_id", "actor_id"},
    "screening_history": {"audit_event_id"},
    "provisional_job_revisions": {"revision"},
    "provisional_application_revisions": {"application_id", "revision"},
    "provisional_snapshots": {
        "id",
        "application_id",
        "job_revision",
        "assignment_revision",
        "source_revision",
        "mask_revision",
        "automatic_masked",
        "additional_masked",
        "score",
        "required_mentioned",
        "required_total",
        "created_by",
    },
    "auto_provisional_backfill": {"singleton", "after_id"},
    "auto_provisional_jobs": {
        "snapshot_id",
        "attempts",
        "job_revision",
        "assignment_revision",
        "source_revision",
        "mask_revision",
        "automatic_masked",
        "additional_masked",
        "score",
        "required_mentioned",
        "required_total",
    },
    "auto_provisional_workers": set(),
    "provisional_thresholds": {"threshold", "version"},
    "provisional_threshold_history": {"id", "threshold", "version", "actor_id"},
    "resume_mask_state": {"application_id", "source_revision", "mask_revision"},
    "resume_masks": {"application_id", "revision", "source_revision", "created_by"},
    "resume_mask_prior_scores": {"application_id", "mask_revision"},
    "resume_field_reviews": {"id", "application_id", "version", "created_by"},
    "rubric_assessments": {"id", "application_id", "actor_id"},
    "rubric_audit_events": {"id", "actor_id", "application_id", "reference_id"},
    "rubric_criteria": {"id", "created_by"},
    "rubric_evidence": {"id", "application_id", "start_offset", "end_offset", "created_by"},
    "rubric_publication_revisions": {"application_id", "revision"},
    "rubric_publications": {"application_id", "assessment_id", "published_by"},
    "rubric_triage_audit": {"id", "actor_id", "threshold", "version"},
    "rubric_triage_thresholds": {"threshold", "version"},
    "conversations": {"id", "owner_id"},
    "conversation_messages": {"id", "conversation_id", "status_application_id"},
    "knowledge_documents": {"id", "active", "created_by"},
    "knowledge_document_audit": {"id", "document_id", "actor_id"},
    "knowledge_settings": {"id", "include_sample_policies"},
    "knowledge_settings_audit": {"id", "actor_id", "include_sample_policies"},
    "job_audit_events": {"id", "actor_id"},
    "recruitment_workflows": {"application_id"},
    "graph_review_owners": {"application_id", "owner_id"},
    "graph_screen_revisions": {"application_id", "revision"},
    "graph_interview_revisions": {"interview_id", "revision"},
    "graph_offer_drafts": {"application_id", "owner_id", "expires_at"},
    "graph_offer_revisions": {"application_id", "revision"},
    "graph_rejection_drafts": {"application_id", "owner_id", "expires_at"},
    "graph_rejection_revisions": {"application_id", "revision"},
}
LIFECYCLE_REALS = {
    "auto_provisional_jobs": {"lease_until"},
    "auto_provisional_workers": {"last_heartbeat"},
}
LIFECYCLE_NULLABLE = {
    "interview_slots": {"interview_id", "target_application_id", "target_candidate_id"},
    "hr_interview_cancellations": {"read_at"},
    "google_deliveries": {
        "recipient",
        "event_id",
        "provider_id",
        "calendar_binding",
        "calendar_etag",
    },
    "google_email_attempts": {"provider_id", "resolved_by"},
    "google_rejected_attempts": {"recipient", "event_id"},
    "cancellation_notices": {"provider_id", "resolved_by"},
    "user_admin_audit": {"actor_id"},
    "user_admins": {"granted_by"},
    "job_offers": {"responded_at", "recipient_id"},
    "provisional_snapshots": {
        "source_context",
        "source_revision",
        "mask_revision",
        "automatic_masked",
        "additional_masked",
        "score",
        "required_mentioned",
        "required_total",
    },
    "auto_provisional_jobs": {
        "lease_token",
        "lease_until",
        "job_id",
        "job_revision",
        "assignment_revision",
        "source_revision",
        "mask_revision",
        "source_review_status",
        "automatic_masked",
        "additional_masked",
        "score",
        "required_mentioned",
        "required_total",
        "completed_at",
    },
    "resume_field_reviews": {"source_context"},
}
LIFECYCLE_NULLABLE.update(
    {
        "rubric_assessments": {"criteria_fingerprint", "source_fingerprint", "source_context", "job_fingerprint"},
        "rubric_audit_events": {"job_id", "application_id", "reference_id"},
        "rubric_evidence": {"source_context"},
        "conversation_messages": {"notice", "context_role", "status_application_id"},
        "knowledge_documents": {
            "filename",
            "job_id",
            "pages_json",
            "sections_json",
            "ocr_pages_json",
        },
        "user_admin_audit": {"actor_id"},
    }
)
_LIFECYCLE_DDL = (
    """CREATE TABLE graph_review_owners (
        thread_id text PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id),
        owner_id bigint NOT NULL REFERENCES users(id))""",
    """CREATE TABLE graph_screen_revisions (
        application_id bigint PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE,
        revision bigint NOT NULL DEFAULT 0)""",
    """CREATE TABLE graph_interview_revisions (
        interview_id bigint PRIMARY KEY, revision bigint NOT NULL DEFAULT 0)""",
    """CREATE TABLE graph_offer_drafts (
        thread_id text PRIMARY KEY REFERENCES graph_review_owners(thread_id) ON DELETE CASCADE,
        application_id bigint NOT NULL REFERENCES applications(id), owner_id bigint NOT NULL REFERENCES users(id),
        details text NOT NULL, expires_at bigint NOT NULL)""",
    """CREATE TABLE graph_offer_revisions (
        application_id bigint PRIMARY KEY REFERENCES applications(id), revision bigint NOT NULL DEFAULT 0)""",
    """CREATE TABLE graph_rejection_drafts (
        thread_id text PRIMARY KEY REFERENCES graph_review_owners(thread_id) ON DELETE CASCADE,
        application_id bigint NOT NULL REFERENCES applications(id), owner_id bigint NOT NULL REFERENCES users(id),
        reason text NOT NULL, expires_at bigint NOT NULL)""",
    """CREATE TABLE graph_rejection_revisions (
        application_id bigint PRIMARY KEY REFERENCES applications(id), revision bigint NOT NULL DEFAULT 0)""",
    "CREATE TABLE interviews (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id), candidate_id bigint NOT NULL REFERENCES users(id), start_at text NOT NULL, end_at text NOT NULL, interviewer text NOT NULL, interviewer_key text NOT NULL, status text NOT NULL CHECK (status IN ('scheduled','cancelled')), created_by bigint NOT NULL REFERENCES users(id), created_at text NOT NULL)",
    "CREATE INDEX interviews_candidate ON interviews(candidate_id,id)",
    """CREATE TABLE google_context_revisions (
        interview_id bigint PRIMARY KEY REFERENCES interviews(id), revision bigint NOT NULL DEFAULT 0)""",
    """CREATE TABLE google_deliveries (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        interview_id bigint NOT NULL REFERENCES interviews(id), application_id bigint NOT NULL REFERENCES applications(id),
        kind text NOT NULL CHECK (kind IN ('calendar','email')), recipient text, event_id text,
        start_at text NOT NULL, end_at text NOT NULL,
        state text NOT NULL CHECK (state IN ('pending','sending','confirmed','rejected','uncertain')),
        provider_id text, created_by bigint NOT NULL REFERENCES users(id),
        created_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
        updated_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
        calendar_binding text, calendar_etag text, retry_generation bigint NOT NULL DEFAULT 0 CHECK (retry_generation >= 0),
        context_changed_during_send bigint NOT NULL DEFAULT 0 CHECK (context_changed_during_send IN (0,1)),
        UNIQUE (interview_id,kind),
        CHECK ((kind='email' AND recipient IS NOT NULL AND event_id IS NULL)
            OR (kind='calendar' AND recipient IS NULL AND event_id IS NOT NULL)))""",
    "CREATE INDEX google_deliveries_interview ON google_deliveries(interview_id,state)",
    "CREATE INDEX google_deliveries_application ON google_deliveries(application_id,id)",
    "CREATE INDEX google_deliveries_created_by ON google_deliveries(created_by,id)",
    """CREATE TABLE google_email_attempts (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        delivery_id bigint NOT NULL REFERENCES google_deliveries(id), generation bigint NOT NULL,
        state text NOT NULL CHECK (state IN ('sending','confirmed','rejected','uncertain','verified_sent','verified_not_sent')),
        provider_id text, created_by bigint NOT NULL REFERENCES users(id), resolved_by bigint REFERENCES users(id),
        created_at text NOT NULL, updated_at text NOT NULL,
        UNIQUE (delivery_id,generation))""",
    "CREATE INDEX google_email_attempts_delivery ON google_email_attempts(delivery_id,generation)",
    """CREATE TABLE google_calendar_removals (
        delivery_id bigint PRIMARY KEY REFERENCES google_deliveries(id),
        state text NOT NULL CHECK (state IN ('removing','removed','rejected','uncertain')),
        actor_id bigint NOT NULL REFERENCES users(id),
        created_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
        updated_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'))""",
    "CREATE INDEX google_calendar_removals_actor ON google_calendar_removals(actor_id,delivery_id)",
    """CREATE TABLE google_delivery_context (
        delivery_id bigint PRIMARY KEY REFERENCES google_deliveries(id),
        candidate_id bigint NOT NULL REFERENCES users(id), revision bigint NOT NULL)""",
    "CREATE INDEX google_delivery_context_candidate ON google_delivery_context(candidate_id,delivery_id)",
    """CREATE TABLE google_rejected_attempts (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        delivery_id bigint NOT NULL REFERENCES google_deliveries(id), generation bigint NOT NULL,
        kind text NOT NULL, recipient text, event_id text, start_at text NOT NULL, end_at text NOT NULL,
        rejected_at text NOT NULL, reviewed_by bigint NOT NULL REFERENCES users(id),
        reviewed_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
        UNIQUE (delivery_id,generation))""",
    "CREATE INDEX google_rejected_attempts_reviewed_by ON google_rejected_attempts(reviewed_by,id)",
    """CREATE TABLE cancellation_notices (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        interview_id bigint NOT NULL REFERENCES interviews(id), confirmation_id bigint NOT NULL REFERENCES google_deliveries(id),
        application_id bigint NOT NULL REFERENCES applications(id), recipient text NOT NULL, start_at text NOT NULL,
        end_at text NOT NULL,
        state text NOT NULL CHECK (state IN ('sending','confirmed','rejected','uncertain','verified_sent','verified_not_sent')),
        provider_id text, created_by bigint NOT NULL REFERENCES users(id), resolved_by bigint REFERENCES users(id),
        created_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
        updated_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'))""",
    "CREATE INDEX cancellation_notices_interview ON cancellation_notices(interview_id,id)",
    "CREATE INDEX cancellation_notices_confirmation ON cancellation_notices(confirmation_id,id)",
    "CREATE INDEX cancellation_notices_application ON cancellation_notices(application_id,id)",
    "CREATE INDEX cancellation_notices_created_by ON cancellation_notices(created_by,id)",
    "CREATE INDEX cancellation_notices_resolved_by ON cancellation_notices(resolved_by,id)",
    """CREATE TABLE candidate_interview_bookings (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        interview_id bigint NOT NULL UNIQUE REFERENCES interviews(id),
        candidate_id bigint NOT NULL REFERENCES users(id), created_at text NOT NULL)""",
    "CREATE INDEX candidate_interview_bookings_candidate ON candidate_interview_bookings(candidate_id,id)",
    """CREATE TABLE candidate_interview_booking_reads (
        booking_id bigint NOT NULL REFERENCES candidate_interview_bookings(id),
        actor_id bigint NOT NULL REFERENCES users(id), read_at text NOT NULL,
        PRIMARY KEY (booking_id,actor_id))""",
    "CREATE INDEX candidate_interview_booking_reads_actor ON candidate_interview_booking_reads(actor_id,booking_id)",
    """CREATE TABLE candidate_interview_cancellations (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        interview_id bigint NOT NULL UNIQUE REFERENCES interviews(id),
        candidate_id bigint NOT NULL REFERENCES users(id), created_at text NOT NULL)""",
    "CREATE INDEX candidate_interview_cancellations_candidate ON candidate_interview_cancellations(candidate_id,id)",
    """CREATE TABLE candidate_interview_cancellation_reads (
        cancellation_id bigint NOT NULL REFERENCES candidate_interview_cancellations(id),
        actor_id bigint NOT NULL REFERENCES users(id), read_at text NOT NULL,
        PRIMARY KEY (cancellation_id,actor_id))""",
    "CREATE INDEX candidate_interview_cancellation_reads_actor ON candidate_interview_cancellation_reads(actor_id,cancellation_id)",
    """CREATE TABLE hr_interview_cancellations (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        interview_id bigint NOT NULL UNIQUE REFERENCES interviews(id),
        candidate_id bigint NOT NULL REFERENCES users(id), created_at text NOT NULL, read_at text)""",
    "CREATE INDEX hr_interview_cancellations_candidate ON hr_interview_cancellations(candidate_id,id)",
    """CREATE TABLE slot_batches (
        id text PRIMARY KEY, created_by bigint NOT NULL REFERENCES users(id), payload text NOT NULL,
        fingerprint text NOT NULL, status text NOT NULL CHECK (status IN ('pending','committed')))""",
    "CREATE INDEX slot_batches_created_by ON slot_batches(created_by,id)",
    "CREATE TABLE interview_completions (interview_id bigint PRIMARY KEY REFERENCES interviews(id), recorded_by bigint NOT NULL REFERENCES users(id), recorded_at text NOT NULL)",
    "CREATE TABLE interview_slots (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, start_at text NOT NULL, end_at text NOT NULL, interviewer text NOT NULL, interviewer_key text NOT NULL, created_by bigint NOT NULL REFERENCES users(id), interview_id bigint UNIQUE REFERENCES interviews(id), withdrawn integer NOT NULL CHECK (withdrawn IN (0,1)), created_at text NOT NULL, target_application_id bigint REFERENCES applications(id), target_candidate_id bigint REFERENCES users(id))",
    "CREATE TABLE job_offers (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id), details text NOT NULL, status text NOT NULL CHECK (status IN ('presented','accepted','declined','withdrawn')), created_by bigint NOT NULL REFERENCES users(id), created_at text NOT NULL, responded_at text, recipient_id bigint REFERENCES users(id))",
    "CREATE TABLE hr_notifications (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, application_id bigint NOT NULL UNIQUE REFERENCES applications(id), submitted_job_id text NOT NULL, created_at text NOT NULL)",
    "CREATE TABLE hr_notification_reads (notification_id bigint NOT NULL REFERENCES hr_notifications(id), actor_id bigint NOT NULL REFERENCES users(id), read_at text NOT NULL, PRIMARY KEY (notification_id, actor_id))",
    "CREATE TABLE slot_audit_events (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, slot_id bigint NOT NULL REFERENCES interview_slots(id), actor_id bigint NOT NULL REFERENCES users(id), action text NOT NULL, created_at text NOT NULL)",
    "CREATE UNIQUE INDEX job_offer_current ON job_offers(application_id) WHERE status IN ('presented','accepted')",
    "CREATE INDEX interviews_application ON interviews(application_id)",
    "CREATE INDEX slots_target_application ON interview_slots(target_application_id)",
    "CREATE INDEX slot_audit_events_slot ON slot_audit_events(slot_id)",
    "CREATE TABLE screening_history (audit_event_id bigint PRIMARY KEY REFERENCES audit_events(id), score_json text NOT NULL)",
    "CREATE TABLE provisional_job_revisions (job_id text PRIMARY KEY REFERENCES jobs(id), revision bigint NOT NULL)",
    "CREATE TABLE provisional_application_revisions (application_id bigint PRIMARY KEY REFERENCES applications(id), revision bigint NOT NULL)",
    """CREATE TABLE provisional_snapshots (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id),
        job_id text NOT NULL REFERENCES jobs(id), job_revision bigint NOT NULL, assignment_revision bigint NOT NULL,
        source_context text, source_revision bigint, mask_revision bigint, source_review_status text NOT NULL,
        automatic_masked bigint, additional_masked bigint, score bigint, required_mentioned bigint,
        required_total bigint, snapshot_kind text NOT NULL CHECK (snapshot_kind IN ('pending','scored')),
        created_by bigint NOT NULL REFERENCES users(id), created_at text NOT NULL)""",
    "CREATE INDEX provisional_snapshot_application ON provisional_snapshots(application_id,id)",
    """CREATE TABLE auto_provisional_backfill (
        singleton smallint PRIMARY KEY CHECK (singleton = 1), after_id bigint NOT NULL)""",
    """CREATE TABLE auto_provisional_jobs (
        snapshot_id bigint PRIMARY KEY REFERENCES provisional_snapshots(id),
        state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','running','manual','done','superseded','failed')),
        attempts bigint NOT NULL DEFAULT 0, lease_token text, lease_until double precision,
        job_id text, job_revision bigint, assignment_revision bigint, source_revision bigint,
        mask_revision bigint, source_review_status text, automatic_masked bigint, additional_masked bigint,
        score bigint, required_mentioned bigint, required_total bigint, completed_at text)""",
    "CREATE INDEX auto_provisional_state ON auto_provisional_jobs(state,snapshot_id)",
    """CREATE TABLE auto_provisional_workers (
        worker_id text PRIMARY KEY, last_heartbeat double precision NOT NULL)""",
    "CREATE TABLE provisional_thresholds (job_id text PRIMARY KEY REFERENCES jobs(id), threshold bigint NOT NULL CHECK (threshold BETWEEN 0 AND 100), version bigint NOT NULL CHECK (version > 0))",
    "CREATE TABLE provisional_threshold_history (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, job_id text NOT NULL REFERENCES jobs(id), threshold bigint NOT NULL, version bigint NOT NULL, actor_id bigint NOT NULL REFERENCES users(id), created_at text NOT NULL)",
    "CREATE TABLE resume_mask_state (application_id bigint PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE, source_revision bigint NOT NULL DEFAULT 0 CHECK (source_revision >= 0), mask_revision bigint NOT NULL DEFAULT 0 CHECK (mask_revision >= 0))",
    """CREATE TABLE resume_masks (
        application_id bigint NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
        revision bigint NOT NULL CHECK (revision > 0), source_revision bigint NOT NULL CHECK (source_revision >= 0),
        source_sha256 text NOT NULL, raw_sha256 text NOT NULL, spans_json text NOT NULL,
        created_by bigint NOT NULL REFERENCES users(id), created_at text NOT NULL,
        PRIMARY KEY (application_id, revision))""",
    """CREATE TABLE resume_mask_prior_scores (
        application_id bigint NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
        mask_revision bigint NOT NULL, score_json text NOT NULL,
        PRIMARY KEY (application_id, mask_revision))""",
    """CREATE TABLE resume_field_reviews (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id),
        version bigint NOT NULL CHECK (version > 0), source_sha256 text NOT NULL, fields_json text NOT NULL,
        created_by bigint NOT NULL REFERENCES users(id), created_at text NOT NULL, source_context text,
        UNIQUE (application_id, version))""",
    """CREATE TABLE rubric_criteria (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, job_id text NOT NULL REFERENCES jobs(id),
        category text NOT NULL CHECK (category IN ('mandatory','preferred','experience','projects','education')),
        label text NOT NULL, created_by bigint NOT NULL REFERENCES users(id), created_at text NOT NULL)""",
    "CREATE INDEX rubric_criteria_job ON rubric_criteria(job_id)",
    """CREATE TABLE rubric_assessments (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id),
        actor_id bigint NOT NULL REFERENCES users(id), assessment_json text NOT NULL,
        result_json text NOT NULL, created_at text NOT NULL, criteria_fingerprint text,
        source_fingerprint text, source_context text, job_fingerprint text)""",
    "CREATE INDEX rubric_assessments_application ON rubric_assessments(application_id,id)",
    """CREATE TABLE rubric_evidence (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id),
        start_offset bigint NOT NULL, end_offset bigint NOT NULL, excerpt text NOT NULL,
        created_by bigint NOT NULL REFERENCES users(id), created_at text NOT NULL, source_context text)""",
    "CREATE INDEX rubric_evidence_application ON rubric_evidence(application_id)",
    """CREATE TABLE rubric_publication_revisions (
        application_id bigint PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE,
        revision bigint NOT NULL DEFAULT 0)""",
    """CREATE TABLE rubric_publications (
        application_id bigint PRIMARY KEY REFERENCES applications(id),
        assessment_id bigint NOT NULL REFERENCES rubric_assessments(id), snapshot_digest text NOT NULL,
        published_by bigint NOT NULL REFERENCES users(id))""",
    """CREATE TABLE rubric_audit_events (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, actor_id bigint NOT NULL REFERENCES users(id), action text NOT NULL,
        job_id text REFERENCES jobs(id), application_id bigint REFERENCES applications(id),
        reference_id bigint, created_at text NOT NULL)""",
    """CREATE TABLE rubric_triage_thresholds (
        job_id text PRIMARY KEY REFERENCES jobs(id), threshold bigint NOT NULL CHECK (threshold BETWEEN 0 AND 100),
        version bigint NOT NULL CHECK (version > 0))""",
    """CREATE TABLE rubric_triage_audit (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, job_id text NOT NULL REFERENCES jobs(id),
        actor_id bigint NOT NULL REFERENCES users(id), threshold bigint NOT NULL,
        version bigint NOT NULL, created_at text NOT NULL)""",
    """CREATE TABLE conversations (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        owner_id bigint NOT NULL REFERENCES users(id), title text NOT NULL, created_at text NOT NULL)""",
    "CREATE INDEX conversations_owner ON conversations(owner_id,id)",
    """CREATE TABLE conversation_messages (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        conversation_id bigint NOT NULL REFERENCES conversations(id), question text NOT NULL,
        answer text NOT NULL, sources_json text NOT NULL, mode text NOT NULL, notice text,
        created_at text NOT NULL, context_role text, source_scope text NOT NULL DEFAULT 'general',
        status_application_id bigint)""",
    "CREATE INDEX conversation_messages_owner ON conversation_messages(conversation_id,id)",
    """CREATE TABLE knowledge_documents (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        title text NOT NULL, audience text NOT NULL CHECK (audience IN ('public','staff','hr')),
        filename text, text text NOT NULL, active smallint NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
        created_by bigint NOT NULL REFERENCES users(id), created_at text NOT NULL,
        pages_json text, collection text NOT NULL DEFAULT 'legacy_unclassified'
            CHECK (collection IN ('legacy_unclassified','handbook','job_description','past_hire_patterns')),
        job_id text REFERENCES jobs(id), sections_json text, ocr_pages_json text)""",
    "CREATE INDEX knowledge_documents_created_by ON knowledge_documents(created_by,id)",
    "CREATE INDEX knowledge_documents_job_id ON knowledge_documents(job_id,id)",
    """CREATE TABLE knowledge_document_audit (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        document_id bigint NOT NULL REFERENCES knowledge_documents(id), actor_id bigint NOT NULL REFERENCES users(id),
        action text NOT NULL, created_at text NOT NULL)""",
    "CREATE INDEX knowledge_document_audit_document ON knowledge_document_audit(document_id,id)",
    "CREATE INDEX knowledge_document_audit_actor ON knowledge_document_audit(actor_id,id)",
    """CREATE TABLE knowledge_settings (
        id smallint PRIMARY KEY CHECK (id = 1), include_sample_policies smallint NOT NULL
            CHECK (include_sample_policies IN (0,1)))""",
    """CREATE TABLE knowledge_settings_audit (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, actor_id bigint REFERENCES users(id),
        include_sample_policies smallint NOT NULL, created_at text NOT NULL)""",
    "CREATE INDEX knowledge_settings_audit_actor ON knowledge_settings_audit(actor_id,id)",
    """CREATE TABLE job_audit_events (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, job_id text NOT NULL REFERENCES jobs(id),
        actor_id bigint NOT NULL REFERENCES users(id), action text NOT NULL, created_at text NOT NULL)""",
    "CREATE INDEX job_audit_events_job ON job_audit_events(job_id,id)",
    "CREATE INDEX job_audit_events_actor ON job_audit_events(actor_id,id)",
    """CREATE TABLE recruitment_workflows (
        application_id bigint PRIMARY KEY REFERENCES applications(id), last_step text NOT NULL,
        updated_at text NOT NULL)""",
    """CREATE TABLE hr_review_references (
        reference text PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id),
        actor_id bigint NOT NULL REFERENCES users(id), session_hash text NOT NULL, job_id text NOT NULL,
        status text NOT NULL, revision bigint NOT NULL, status_revision bigint NOT NULL, expires_at bigint NOT NULL,
        UNIQUE (actor_id,application_id))""",
    "CREATE INDEX hr_review_references_expiry ON hr_review_references(expires_at)",
    "CREATE INDEX hr_review_references_application ON hr_review_references(application_id,reference)",
    """CREATE TABLE hr_review_status_revisions (
        application_id bigint PRIMARY KEY REFERENCES applications(id), revision bigint NOT NULL DEFAULT 0)""",
    """CREATE TABLE user_admin_audit (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, actor_id bigint REFERENCES users(id),
        target_id bigint NOT NULL REFERENCES users(id), action text NOT NULL, details text NOT NULL DEFAULT '{}',
        created_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'))""",
    "CREATE INDEX user_admin_audit_actor ON user_admin_audit(actor_id,id)",
    "CREATE INDEX user_admin_audit_target ON user_admin_audit(target_id,id)",
    """CREATE TABLE user_admins (
        user_id bigint PRIMARY KEY REFERENCES users(id), granted_by bigint REFERENCES users(id),
        granted_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'))""",
    "CREATE INDEX user_admins_granted_by ON user_admins(granted_by,user_id)",
)

_LIFECYCLE_TRIGGER_DDL = (
    """CREATE FUNCTION resume_mask_source_changed() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
        BEGIN
            IF NEW.resume_text IS DISTINCT FROM OLD.resume_text THEN
                INSERT INTO resume_mask_state(application_id) VALUES (NEW.id) ON CONFLICT DO NOTHING;
                UPDATE resume_mask_state SET source_revision = source_revision + 1 WHERE application_id = NEW.id;
            END IF;
            RETURN NEW;
        END;
    $$""",
    """CREATE TRIGGER resume_mask_source_changed AFTER UPDATE OF resume_text ON applications
        FOR EACH ROW EXECUTE FUNCTION resume_mask_source_changed()""",
    """CREATE FUNCTION invalidate_rubric_publications() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
        DECLARE affected_applications bigint[];
                affected_jobs text[];
        BEGIN
            IF TG_TABLE_NAME = 'rubric_criteria' THEN
                IF TG_OP = 'INSERT' THEN affected_jobs := ARRAY[NEW.job_id];
                ELSIF TG_OP = 'DELETE' THEN affected_jobs := ARRAY[OLD.job_id];
                ELSE affected_jobs := ARRAY[OLD.job_id, NEW.job_id]; END IF;
                SELECT array_agg(DISTINCT id) INTO affected_applications FROM applications
                    WHERE job_id = ANY(affected_jobs);
            ELSE
                IF TG_OP = 'INSERT' THEN affected_applications := ARRAY[NEW.application_id];
                ELSIF TG_OP = 'DELETE' THEN affected_applications := ARRAY[OLD.application_id];
                ELSE affected_applications := ARRAY[OLD.application_id, NEW.application_id]; END IF;
            END IF;
            IF affected_applications IS NOT NULL THEN
                DELETE FROM rubric_publications WHERE application_id = ANY(affected_applications);
                INSERT INTO rubric_publication_revisions(application_id, revision)
                    SELECT DISTINCT application_id, 0
                    FROM unnest(affected_applications) AS affected(application_id)
                    ON CONFLICT (application_id) DO NOTHING;
                UPDATE rubric_publication_revisions SET revision=revision+1
                    WHERE application_id = ANY(affected_applications);
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
    $$""",
    """CREATE TRIGGER rubric_assessment_publication_guard AFTER INSERT OR UPDATE OR DELETE ON rubric_assessments
        FOR EACH ROW EXECUTE FUNCTION invalidate_rubric_publications()""",
    """CREATE TRIGGER rubric_criteria_publication_guard AFTER INSERT OR UPDATE OR DELETE ON rubric_criteria
        FOR EACH ROW EXECUTE FUNCTION invalidate_rubric_publications()""",
    """CREATE TRIGGER rubric_evidence_publication_guard AFTER INSERT OR UPDATE OR DELETE ON rubric_evidence
        FOR EACH ROW EXECUTE FUNCTION invalidate_rubric_publications()""",
    """CREATE FUNCTION bump_google_context_revisions() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
        DECLARE affected_interviews bigint[] := ARRAY[]::bigint[];
        BEGIN
            IF TG_TABLE_NAME = 'applications' THEN
                IF NEW.candidate_id IS DISTINCT FROM OLD.candidate_id
                   OR NEW.status IS DISTINCT FROM OLD.status OR NEW.job_id IS DISTINCT FROM OLD.job_id THEN
                    SELECT COALESCE(array_agg(id), ARRAY[]::bigint[]) INTO affected_interviews
                        FROM interviews WHERE application_id=NEW.id;
                END IF;
            ELSIF TG_TABLE_NAME = 'users' THEN
                IF NEW.active IS DISTINCT FROM OLD.active OR NEW.role IS DISTINCT FROM OLD.role
                   OR NEW.username IS DISTINCT FROM OLD.username OR NEW.display_name IS DISTINCT FROM OLD.display_name THEN
                    SELECT COALESCE(array_agg(id), ARRAY[]::bigint[]) INTO affected_interviews
                        FROM interviews WHERE candidate_id=NEW.id;
                END IF;
            ELSIF TG_TABLE_NAME = 'interviews' THEN
                IF NEW.application_id IS DISTINCT FROM OLD.application_id
                   OR NEW.candidate_id IS DISTINCT FROM OLD.candidate_id OR NEW.status IS DISTINCT FROM OLD.status
                   OR NEW.start_at IS DISTINCT FROM OLD.start_at OR NEW.end_at IS DISTINCT FROM OLD.end_at
                   OR NEW.interviewer IS DISTINCT FROM OLD.interviewer THEN
                    affected_interviews := ARRAY[NEW.id];
                END IF;
            ELSIF TG_TABLE_NAME = 'jobs' THEN
                IF NEW.title IS DISTINCT FROM OLD.title THEN
                    SELECT COALESCE(array_agg(i.id), ARRAY[]::bigint[]) INTO affected_interviews
                        FROM interviews i JOIN applications a ON a.id=i.application_id WHERE a.job_id=NEW.id;
                END IF;
            END IF;
            IF cardinality(affected_interviews) > 0 THEN
                INSERT INTO google_context_revisions(interview_id,revision)
                    SELECT DISTINCT interview_id,0 FROM unnest(affected_interviews) AS affected(interview_id)
                    ON CONFLICT (interview_id) DO NOTHING;
                UPDATE google_context_revisions SET revision=revision+1
                    WHERE interview_id=ANY(affected_interviews);
            END IF;
            RETURN NEW;
        END;
    $$""",
    """CREATE TRIGGER google_context_application_changed AFTER UPDATE OF candidate_id,status,job_id ON applications
        FOR EACH ROW EXECUTE FUNCTION bump_google_context_revisions()""",
    """CREATE TRIGGER google_context_candidate_changed AFTER UPDATE OF active,role,username,display_name ON users
        FOR EACH ROW EXECUTE FUNCTION bump_google_context_revisions()""",
    """CREATE TRIGGER google_context_interview_changed AFTER UPDATE OF application_id,candidate_id,status,start_at,end_at,interviewer ON interviews
        FOR EACH ROW EXECUTE FUNCTION bump_google_context_revisions()""",
    """CREATE TRIGGER google_context_job_changed AFTER UPDATE OF title ON jobs
        FOR EACH ROW EXECUTE FUNCTION bump_google_context_revisions()""",
    """CREATE FUNCTION bump_hr_review_status_revision() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
        BEGIN
            IF NEW.status IS DISTINCT FROM OLD.status THEN
                INSERT INTO hr_review_status_revisions(application_id,revision) VALUES (NEW.id,0)
                    ON CONFLICT (application_id) DO NOTHING;
                UPDATE hr_review_status_revisions SET revision=revision+1 WHERE application_id=NEW.id;
            END IF;
            RETURN NEW;
        END;
    $$""",
    """CREATE TRIGGER hr_review_status_changed AFTER UPDATE OF status ON applications
        FOR EACH ROW EXECUTE FUNCTION bump_hr_review_status_revision()""",
)

_DDL = (
    """CREATE TABLE users (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, username text NOT NULL UNIQUE, display_name text NOT NULL,
        role text NOT NULL CHECK (role IN ('candidate','employee','hr')),
        password_hash text NOT NULL, active smallint NOT NULL CHECK (active IN (0,1)))""",
    """CREATE TABLE sessions (
        token_hash text PRIMARY KEY, user_id bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at bigint NOT NULL)""",
    "CREATE INDEX sessions_expiry ON sessions(expires_at)",
    """CREATE TABLE jobs (
        id text PRIMARY KEY, title text NOT NULL, location text NOT NULL,
        required_skills text NOT NULL, preferred_skills text NOT NULL, responsibilities text NOT NULL)""",
    """CREATE TABLE applications (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, candidate_id bigint NOT NULL REFERENCES users(id),
        job_id text NOT NULL REFERENCES jobs(id), filename text NOT NULL, resume_text text NOT NULL,
        status text NOT NULL, created_at text NOT NULL, updated_at text NOT NULL,
        score_json text, extraction_json text)""",
    """CREATE TABLE audit_events (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, application_id bigint NOT NULL REFERENCES applications(id),
        actor_id bigint NOT NULL REFERENCES users(id), action text NOT NULL,
        details text NOT NULL, created_at text NOT NULL)""",
    "CREATE INDEX applications_owner ON applications(candidate_id)",
    "CREATE INDEX audit_events_application ON audit_events(application_id)",
)


def _snapshot(source):
    """Open an existing source read-only; caller closes and ends its read snapshot."""
    path = Path(source).resolve(strict=True)
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for table, expected in TABLE_COLUMNS.items():
            columns = db.execute(f'PRAGMA table_info("{table}")').fetchall()
            if tuple(row[1] for row in columns) != expected:
                raise ValueError(f"Unsupported source schema for {table}; no data copied")
            for row in columns:
                name, declared_type, not_null, primary_key = row[1], row[2].upper(), row[3], row[5]
                expected_type = "INTEGER" if name in INTEGER_COLUMNS[table] else "TEXT"
                expected_pk = int(name == _PRIMARY_KEYS[table])
                expected_not_null = int(
                    not expected_pk and name not in NULLABLE_COLUMNS.get(table, set())
                )
                if (declared_type, not_null, primary_key) != (
                    expected_type,
                    expected_not_null,
                    expected_pk,
                ):
                    raise ValueError(f"Unsupported source schema for {table}; no data copied")
        # Start a stable snapshot before returning and fail on FK corruption.
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Source database has a foreign-key violation; no data copied")
        return db
    except Exception:
        db.close()
        raise


def _validate(table, row):
    for name, value in zip(TABLE_COLUMNS[table], row, strict=True):
        if value is None:
            if name not in NULLABLE_COLUMNS.get(table, set()):
                raise ValueError(f"Invalid null in {table}.{name}; no data copied")
        elif name in INTEGER_COLUMNS[table]:
            if type(value) is not int:
                raise ValueError(f"Invalid integer in {table}.{name}; no data copied")
        elif not isinstance(value, str) or "\x00" in value:
            raise ValueError(f"Unsupported text in {table}.{name}; no data copied")


def _verify_rows(source_db, connection, table, columns, keys=None):
    """Compare every stored value without printing source data."""
    keys = keys or (_PRIMARY_KEYS[table],)
    sqlite_columns = ", ".join(f'"{name}"' for name in columns)
    sqlite_order = ", ".join(f'"{key}"' for key in keys)
    original = source_db.execute(f'SELECT {sqlite_columns} FROM "{table}" ORDER BY {sqlite_order}')
    ordering = (
        sql.SQL('id COLLATE "C"')
        if table == "jobs"
        else sql.SQL(", ").join(map(sql.Identifier, keys))
    )
    query = sql.SQL("SELECT {} FROM {} ORDER BY {}").format(
        sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier(table), ordering
    )
    with connection.cursor(name=f"rehearsal_verify_{table}") as target:
        target.execute(query)
        while True:
            source_rows, target_rows = original.fetchmany(100), target.fetchmany(100)
            if source_rows != target_rows:
                raise RuntimeError(f"Value verification failed for {table}; no data copied")
            if not source_rows:
                return


def _validate_lifecycle_schema(db):
    source_tables = {
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    mapped_tables = set(TABLE_COLUMNS) | set(LIFECYCLE_COLUMNS) | set(_GRAPH_CHECKPOINT_TABLES)
    unmapped_tables = source_tables - mapped_tables
    if unmapped_tables:
        names = ", ".join(sorted(unmapped_tables))
        raise ValueError(f"Unmapped source tables: {names}; no data copied")
    missing = set(LIFECYCLE_COLUMNS) - _OPTIONAL_GRAPH_TABLES - source_tables
    if missing:
        names = ", ".join(sorted(missing))
        raise ValueError(f"Missing lifecycle source tables: {names}; no data copied")
    for table, columns in LIFECYCLE_COLUMNS.items():
        if table in _OPTIONAL_GRAPH_TABLES and table not in source_tables:
            continue
        actual = db.execute(f'PRAGMA table_info("{table}")').fetchall()
        if tuple(row[1] for row in actual) != columns:
            raise ValueError(f"Unsupported source schema for {table}; no data copied")
        keys = LIFECYCLE_KEYS[table]
        for row in actual:
            name = row[1]
            if name in LIFECYCLE_REALS.get(table, set()):
                expected_type = "REAL"
            elif name in LIFECYCLE_INTEGERS[table]:
                expected_type = "INTEGER"
            else:
                expected_type = "TEXT"
            expected_pk = keys.index(name) + 1 if name in keys else 0
            nullable = name in LIFECYCLE_NULLABLE.get(table, set())
            expected_not_null = int(not nullable and (not expected_pk or len(keys) > 1))
            if (row[2].upper(), row[3], row[5]) != (expected_type, expected_not_null, expected_pk):
                raise ValueError(f"Unsupported source schema for {table}; no data copied")
    _validate_graph_checkpoint_schema(db, source_tables)
    return source_tables


def _validate_graph_checkpoint_schema(db, source_tables):
    present = source_tables & _GRAPH_CHECKPOINT_TABLES
    if not present:
        return
    if present != _GRAPH_CHECKPOINT_TABLES:
        raise ValueError("Incomplete LangGraph SQLite checkpoint schema; no data copied")
    expected = {
        "checkpoints": (
            ("thread_id", "TEXT", 1),
            ("checkpoint_ns", "TEXT", 2),
            ("checkpoint_id", "TEXT", 3),
            ("parent_checkpoint_id", "TEXT", 0),
            ("type", "TEXT", 0),
            ("checkpoint", "BLOB", 0),
            ("metadata", "BLOB", 0),
        ),
        "writes": (
            ("thread_id", "TEXT", 1),
            ("checkpoint_ns", "TEXT", 2),
            ("checkpoint_id", "TEXT", 3),
            ("task_id", "TEXT", 4),
            ("idx", "INTEGER", 5),
            ("channel", "TEXT", 0),
            ("type", "TEXT", 0),
            ("value", "BLOB", 0),
        ),
    }
    for table, base_columns in expected.items():
        actual = db.execute(f'PRAGMA table_info("{table}")').fetchall()
        names = tuple(row[1] for row in actual)
        if table == "writes" and names == (
            "thread_id",
            "checkpoint_ns",
            "checkpoint_id",
            "task_id",
            "task_path",
            "idx",
            "channel",
            "type",
            "value",
        ):
            columns = (
                base_columns[0],
                base_columns[1],
                base_columns[2],
                base_columns[3],
                ("task_path", "TEXT", 0),
                *base_columns[4:],
            )
        else:
            columns = base_columns
        if names != tuple(column[0] for column in columns):
            raise ValueError(f"Unsupported LangGraph SQLite schema for {table}; no data copied")
        for row, (name, declared_type, primary_key) in zip(actual, columns, strict=True):
            if row[2].upper() != declared_type or row[5] != primary_key:
                raise ValueError(f"Unsupported LangGraph SQLite schema for {table}; no data copied")
            expected_not_null = int(
                name
                in (
                    "thread_id",
                    "checkpoint_ns",
                    "checkpoint_id",
                    "task_id",
                    "task_path",
                    "idx",
                    "channel",
                )
            )
            if row[3] != expected_not_null:
                raise ValueError(f"Unsupported LangGraph SQLite schema for {table}; no data copied")


def _copy_graph_checkpoints(source_db, connection, schema, source_tables):
    """Translate SQLite checkpoints through the supported LangGraph saver APIs."""
    if not (_GRAPH_CHECKPOINT_TABLES <= source_tables):
        return {}
    write_columns = tuple(row[1] for row in source_db.execute('PRAGMA table_info("writes")'))
    has_task_path = "task_path" in write_columns
    source_saver = SqliteSaver(source_db)
    source_saver.is_setup = True
    source_saver._has_task_path = has_task_path

    previous_row_factory = connection.row_factory
    previous_search_path = connection.execute("SHOW search_path").fetchone()[0]
    connection.row_factory = dict_row
    try:
        connection.execute(
            "SELECT set_config('search_path', %s, false)", (f"{schema}, pg_catalog",)
        )
        target_saver = PostgresSaver(connection)
        target_saver.setup()

        checkpoints = list(source_saver.list(None))
        for item in reversed(checkpoints):
            configurable = item.config["configurable"]
            parent = item.parent_config["configurable"] if item.parent_config else None
            config = {
                "configurable": {
                    "thread_id": configurable["thread_id"],
                    "checkpoint_ns": configurable.get("checkpoint_ns", ""),
                }
            }
            if parent is not None:
                config["configurable"]["checkpoint_id"] = parent.get("checkpoint_id")
            target_saver.put(
                config, item.checkpoint, item.metadata, item.checkpoint.get("channel_versions", {})
            )

        select_columns = (
            "thread_id",
            "checkpoint_ns",
            "checkpoint_id",
            "task_id",
            "idx",
            "channel",
            "type",
            "value",
        )
        if has_task_path:
            select_columns = (
                "thread_id",
                "checkpoint_ns",
                "checkpoint_id",
                "task_id",
                "task_path",
                "idx",
                "channel",
                "type",
                "value",
            )
        ordering = ", ".join(f'"{name}"' for name in select_columns[:5])
        rows = source_db.execute(
            f"SELECT {', '.join(f'"{name}"' for name in select_columns)} "
            f"FROM writes ORDER BY {ordering}"
        )
        insert_sql = (
            "INSERT INTO checkpoint_writes "
            "(thread_id, checkpoint_ns, checkpoint_id, task_id, task_path, idx, channel, type, blob) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
        )
        write_count = 0
        with connection.cursor() as cursor:
            while batch := rows.fetchmany(500):
                normalized = []
                for row in batch:
                    if has_task_path:
                        (
                            thread_id,
                            checkpoint_ns,
                            checkpoint_id,
                            task_id,
                            task_path,
                            idx,
                            channel,
                            type_,
                            value,
                        ) = row
                    else:
                        (
                            thread_id,
                            checkpoint_ns,
                            checkpoint_id,
                            task_id,
                            idx,
                            channel,
                            type_,
                            value,
                        ) = row
                        task_path = ""
                    if (
                        not all(
                            isinstance(value, str) and "\x00" not in value
                            for value in (
                                thread_id,
                                checkpoint_ns,
                                checkpoint_id,
                                task_id,
                                task_path,
                                channel,
                            )
                        )
                        or type_ is not None
                        and (not isinstance(type_, str) or "\x00" in type_)
                        or type(idx) is not int
                        or not isinstance(value, bytes)
                    ):
                        raise ValueError("Invalid LangGraph pending write; no data copied")
                    normalized.append(
                        (
                            thread_id,
                            checkpoint_ns,
                            checkpoint_id,
                            task_id,
                            task_path,
                            idx,
                            channel,
                            type_,
                            value,
                        )
                    )
                cursor.executemany(insert_sql, normalized)
                write_count += len(normalized)

        source_write_count = source_db.execute("SELECT count(*) FROM writes").fetchone()[0]
        target_write_count = connection.execute(
            "SELECT count(*) AS n FROM checkpoint_writes"
        ).fetchone()["n"]
        if source_write_count != write_count or target_write_count != write_count:
            raise RuntimeError("Pending-write count verification failed")

        source_task_path = '"task_path"' if has_task_path else "''"
        source_rows = source_db.execute(
            "SELECT thread_id, checkpoint_ns, checkpoint_id, task_id, "
            f"{source_task_path}, idx, channel, type, value FROM writes "
            "ORDER BY thread_id, checkpoint_ns, checkpoint_id, task_id, "
            f"{source_task_path}, idx"
        )
        target_rows_sql = (
            "SELECT thread_id, checkpoint_ns, checkpoint_id, task_id, task_path, idx, channel, type, blob "
            'FROM checkpoint_writes ORDER BY thread_id COLLATE "C", checkpoint_ns COLLATE "C", '
            'checkpoint_id COLLATE "C", task_id COLLATE "C", task_path COLLATE "C", idx'
        )
        with connection.cursor(row_factory=tuple_row) as cursor:
            cursor.execute(target_rows_sql)
            while True:
                source_batch = source_rows.fetchmany(500)
                target_batch = cursor.fetchmany(500)
                if source_batch != target_batch:
                    raise RuntimeError("Pending-write value verification failed")
                if not source_batch:
                    break

        for item in checkpoints:
            target = target_saver.get_tuple(item.config)
            if target is None or (
                target.checkpoint != item.checkpoint
                or target.metadata != item.metadata
                or target.parent_config != item.parent_config
                or target.pending_writes != item.pending_writes
            ):
                raise RuntimeError("LangGraph checkpoint verification failed")

        checkpoint_count = connection.execute("SELECT count(*) AS n FROM checkpoints").fetchone()[
            "n"
        ]
        source_checkpoint_count = source_db.execute("SELECT count(*) FROM checkpoints").fetchone()[
            0
        ]
        if checkpoint_count != source_checkpoint_count or checkpoint_count != len(checkpoints):
            raise RuntimeError("Checkpoint count verification failed")
        return {"checkpoints": checkpoint_count, "writes": write_count}
    finally:
        try:
            connection.execute(
                "SELECT set_config('search_path', %s, false)", (previous_search_path,)
            )
        finally:
            connection.row_factory = previous_row_factory


def _validate_lifecycle_row(table, row):
    for name, value in zip(LIFECYCLE_COLUMNS[table], row, strict=True):
        if value is None:
            if name not in LIFECYCLE_NULLABLE.get(table, set()):
                raise ValueError(f"Invalid null in {table}.{name}; no data copied")
        elif name in LIFECYCLE_INTEGERS[table]:
            if type(value) is not int:
                raise ValueError(f"Invalid integer in {table}.{name}; no data copied")
        elif name in LIFECYCLE_REALS.get(table, set()):
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"Invalid real number in {table}.{name}; no data copied")
        elif not isinstance(value, str) or "\x00" in value:
            raise ValueError(f"Unsupported text in {table}.{name}; no data copied")


def rehearse(source, connection, schema, *, include_lifecycle=False, application_demo_schema=False):
    """Atomically create and populate an isolated schema from one SQLite snapshot.

    The caller supplies a fresh psycopg connection and remains responsible for its
    lifetime. Application demo mode adds the marker needed to start the separate
    experimental PostgreSQL app after copying all lifecycle tables. A failure
    rolls back the new schema and every inserted row. Existing schemas are never
    modified or replaced.
    """
    schema_pattern = _APPLICATION_SCHEMA if application_demo_schema else _SCHEMA
    if not isinstance(schema, str) or not schema_pattern.fullmatch(schema):
        expected = ("the tawzeef_exp_ prefix with 8-32 lowercase letters or digits"
                    if application_demo_schema else "the tawzeef_rehearsal_ prefix")
        raise ValueError(f"Schema must use {expected}")
    if application_demo_schema and not include_lifecycle:
        raise ValueError("Application demo schemas require the full lifecycle copy")
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("Rehearsal requires an idle PostgreSQL connection")
    source_db = _snapshot(source)
    counts = {}
    schema_created = False
    try:
        source_tables = set()
        if include_lifecycle:
            source_tables = _validate_lifecycle_schema(source_db)
            if _GRAPH_CHECKPOINT_TABLES <= source_tables and not connection.autocommit:
                raise ValueError(
                    "Checkpoint rehearsal requires an autocommit PostgreSQL connection"
                )
        with connection.transaction():
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            connection.execute(
                sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(sql.Identifier(schema))
            )
            for statement in _DDL:
                connection.execute(statement)
            if application_demo_schema:
                connection.execute('CREATE TABLE metadata (version integer NOT NULL, demo_mode boolean NOT NULL)')
                # Version 1 is accepted by the app's additive startup migration,
                # which advances the marker after applying the current schema DDL.
                connection.execute('INSERT INTO metadata(version,demo_mode) VALUES (1,true)')
            if include_lifecycle:
                for statement in _LIFECYCLE_DDL:
                    connection.execute(statement)
            lifecycle_tables = (
                {
                    table: columns
                    for table, columns in LIFECYCLE_COLUMNS.items()
                    if table not in _OPTIONAL_GRAPH_TABLES or table in source_tables
                }
                if include_lifecycle
                else {}
            )
            tables = TABLE_COLUMNS | lifecycle_tables
            for table, columns in tables.items():
                insert = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(map(sql.Identifier, columns)),
                    sql.SQL(", ").join(sql.Placeholder() for _ in columns),
                )
                sqlite_columns = ", ".join(f'"{name}"' for name in columns)
                keys = LIFECYCLE_KEYS[table] if table in LIFECYCLE_KEYS else (_PRIMARY_KEYS[table],)
                sqlite_order = ", ".join(f'"{key}"' for key in keys)
                rows = source_db.execute(
                    f'SELECT {sqlite_columns} FROM "{table}" ORDER BY {sqlite_order}'
                )
                copied = 0
                with connection.cursor() as cursor:
                    while batch := rows.fetchmany(500):
                        for row in batch:
                            if table in TABLE_COLUMNS:
                                _validate(table, row)
                            else:
                                _validate_lifecycle_row(table, row)
                        cursor.executemany(insert, batch)
                        copied += len(batch)
                count = connection.execute(
                    sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
                ).fetchone()[0]
                if count != copied:
                    raise RuntimeError(f"Row-count verification failed for {table}")
                _verify_rows(source_db, connection, table, columns, keys)
                counts[table] = copied
            if application_demo_schema:
                # SQLite stores the booking relation on interview_slots, while
                # the experimental PostgreSQL app stores it on interviews.
                connection.execute(
                    "ALTER TABLE interviews ADD COLUMN slot_id bigint "
                    "REFERENCES interview_slots(id)"
                )
                connection.execute("""UPDATE interviews AS i SET slot_id = s.id
                    FROM interview_slots AS s WHERE s.interview_id = i.id""")
                connection.execute(
                    "ALTER TABLE interview_slots DROP CONSTRAINT interview_slots_withdrawn_check"
                )
                connection.execute("ALTER TABLE interview_slots ALTER COLUMN withdrawn TYPE boolean USING withdrawn <> 0")
                connection.execute("ALTER TABLE interview_slots ALTER COLUMN withdrawn SET DEFAULT false")
                connection.execute("""ALTER TABLE audit_events ALTER COLUMN created_at SET DEFAULT
                    to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')""")
                for table in ("interviews", "interview_slots"):
                    for column in ("start_at", "end_at", "created_at"):
                        connection.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN {} TYPE timestamptz USING {}::timestamptz").format(
                            sql.Identifier(table), sql.Identifier(column), sql.Identifier(column)
                        ))
                    connection.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN created_at SET DEFAULT now()").format(
                        sql.Identifier(table)
                    ))
                connection.execute("ALTER TABLE interviews ADD COLUMN completed boolean NOT NULL DEFAULT false")
                connection.execute("""UPDATE interviews AS i SET completed = true
                    WHERE EXISTS (SELECT 1 FROM interview_completions AS c WHERE c.interview_id=i.id)""")
                for table, column in (
                    ("slot_audit_events", "created_at"),
                    ("candidate_interview_bookings", "created_at"),
                    ("candidate_interview_booking_reads", "read_at"),
                    ("candidate_interview_cancellations", "created_at"),
                    ("candidate_interview_cancellation_reads", "read_at"),
                    ("hr_interview_cancellations", "created_at"),
                    ("hr_interview_cancellations", "read_at"),
                    ("interview_completions", "recorded_at"),
                ):
                    connection.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN {} TYPE timestamptz USING {}::timestamptz").format(
                        sql.Identifier(table), sql.Identifier(column), sql.Identifier(column)
                    ))
                    if column != "read_at":
                        connection.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN {} SET DEFAULT now()").format(
                            sql.Identifier(table), sql.Identifier(column)
                        ))
                for column in ("created_at", "responded_at"):
                    connection.execute(sql.SQL("ALTER TABLE job_offers ALTER COLUMN {} TYPE timestamptz USING {}::timestamptz").format(
                        sql.Identifier(column), sql.Identifier(column)
                    ))
                connection.execute("ALTER TABLE job_offers ALTER COLUMN created_at SET DEFAULT now()")
            for table in _IDENTITY_TABLES:
                if table not in tables:
                    continue
                max_id = connection.execute(
                    sql.SQL("SELECT max(id) AS maximum FROM {}").format(sql.Identifier(table))
                ).fetchone()[0]
                sequence = connection.execute(
                    "SELECT pg_get_serial_sequence(%s, %s) AS sequence",
                    (f"{schema}.{table}", "id"),
                ).fetchone()[0]
                if sequence is None:
                    raise RuntimeError(f"Missing PostgreSQL identity sequence for {table}")
                connection.execute(
                    "SELECT setval(%s::regclass, %s, false)", (sequence, (max_id or 0) + 1)
                )
            if include_lifecycle:
                for statement in _LIFECYCLE_TRIGGER_DDL:
                    connection.execute(statement)
        schema_created = True
        if include_lifecycle and _GRAPH_CHECKPOINT_TABLES <= source_tables:
            counts.update(_copy_graph_checkpoints(source_db, connection, schema, source_tables))
        return counts
    except Exception:
        if schema_created:
            try:
                connection.execute(
                    sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema))
                )
            except psycopg.Error:
                # Preserve the original migration error; never hide it with cleanup failure.
                pass
        raise
    finally:
        source_db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", required=True, type=Path, help="Existing SQLite database, opened read-only"
    )
    parser.add_argument(
        "--schema", required=True, help="New schema named tawzeef_rehearsal_<suffix>"
    )
    parser.add_argument(
        "--include-lifecycle",
        action="store_true",
        help="Copy every table in the explicit lifecycle schema map; still not an application cutover",
    )
    parser.add_argument(
        "--application-demo-schema",
        action="store_true",
        help="Create a full synthetic-data schema accepted by the experimental PostgreSQL demo; not production-ready",
    )
    args = parser.parse_args()
    dsn = os.environ.get("TAWZEEF_POSTGRES_REHEARSAL_DSN")
    if not dsn:
        parser.exit(2, "Set TAWZEEF_POSTGRES_REHEARSAL_DSN privately in the process environment.\n")
    try:
        with psycopg.connect(dsn, autocommit=True) as connection:
            counts = rehearse(
                args.source, connection, args.schema, include_lifecycle=args.include_lifecycle,
                application_demo_schema=args.application_demo_schema,
            )
    except Exception:  # noqa: BLE001 - conversion failures may expose source candidate data
        # Failures may include source row values; never print them.
        parser.exit(
            1,
            "Rehearsal failed; no new schema was committed. Check source compatibility and database access.\n",
        )
    print(
        json.dumps(
            {
                "status": "experimental_application_demo_schema_created" if args.application_demo_schema
                         else "partial_rehearsal_only",
                "copied_rows": counts,
                "notice": ("Synthetic-data demo schema only. PostgreSQL remains experimental and is not production-ready."
                           if args.application_demo_schema else
                           "Copied tables may contain sensitive data. This is not an application cutover."),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
