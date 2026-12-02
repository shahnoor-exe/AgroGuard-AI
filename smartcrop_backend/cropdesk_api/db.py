"""SQLite WAL database initialization, connection helper, and audit logging."""

import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .config import settings


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, _ = stored_hash.split("$", 1)
        return secrets.compare_digest(_hash_password(password, salt), stored_hash)
    except ValueError:
        return False


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_db():
    conn = sqlite3.connect(str(settings.db_path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                role TEXT CHECK(role IN ('farmer', 'officer')) NOT NULL,
                preferred_lang TEXT DEFAULT 'kn',
                district TEXT DEFAULT 'Bengaluru Rural',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cases (
                id TEXT PRIMARY KEY,
                farmer_id TEXT NOT NULL REFERENCES users(id),
                parent_case_id TEXT REFERENCES cases(id),
                status TEXT CHECK(status IN (
                    'DRAFT', 'PENDING_REVIEW', 'ESCALATED', 'REUPLOAD_REQUESTED', 'APPROVED'
                )) NOT NULL,
                crop_type TEXT,
                crop_age_days INTEGER,
                growth_stage TEXT,
                language TEXT NOT NULL DEFAULT 'kn',
                district TEXT,
                farmer_notes TEXT,
                image_path TEXT NOT NULL,
                video_path TEXT,
                image_quality_json TEXT NOT NULL,
                audio_path TEXT,
                transcript_native TEXT,
                transcript_en TEXT,
                weather_context_json TEXT,
                visible_symptoms_json TEXT,
                confidence_score REAL DEFAULT 0.0,
                escalation_reasons_json TEXT DEFAULT '[]',
                assistant_questions_json TEXT DEFAULT '[]',
                possible_causes_json TEXT DEFAULT '[]',
                draft_advisory_en TEXT,
                approved_advisory_en TEXT,
                approved_advisory_localized TEXT,
                advisory_audio_path TEXT,
                safety_metadata_json TEXT DEFAULT '{}',
                officer_id TEXT REFERENCES users(id),
                officer_notes TEXT,
                approved_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reference_documents (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_org TEXT NOT NULL,
                crop TEXT NOT NULL,
                disease_or_issue TEXT NOT NULL,
                section_or_page TEXT NOT NULL,
                license_note TEXT,
                content_json TEXT NOT NULL,
                ingested_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS case_audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL REFERENCES cases(id),
                actor_id TEXT NOT NULL,
                action TEXT NOT NULL,
                details_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_cases_farmer ON cases(farmer_id);
            CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status);
            """
        )

        # Lightweight schema migrations for existing SQLite databases
        existing_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(cases)").fetchall()
        }
        if "video_path" not in existing_cols:
            conn.execute("ALTER TABLE cases ADD COLUMN video_path TEXT")
        if "assistant_questions_json" not in existing_cols:
            conn.execute("ALTER TABLE cases ADD COLUMN assistant_questions_json TEXT DEFAULT '[]'")

        # Seed default Farmer & Extension Officer accounts if missing
        now = utc_now_iso()
        seed_users = [
            ("usr_farmer_ravi", "farmer", "Ravi Kumar (Farmer)", "farmer", "kn", "Kolar, Karnataka", "farmer123"),
            ("usr_officer_meera", "officer", "Dr. Meera Rao (Extension Officer)", "officer", "en", "UAS Bengaluru KVK", "officer123"),
        ]
        for uid, uname, name, role, lang, district, raw_pw in seed_users:
            existing = conn.execute("SELECT id FROM users WHERE id = ?", (uid,)).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO users (id, username, name, role, preferred_lang, district, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (uid, uname, name, role, lang, district, _hash_password(raw_pw), now),
                )


def log_audit(conn: sqlite3.Connection, case_id: str, actor_id: str, action: str, details: Optional[Dict[str, Any]] = None) -> None:
    conn.execute(
        """
        INSERT INTO case_audit_logs (case_id, actor_id, action, details_json, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (case_id, actor_id, action, json.dumps(details or {}, ensure_ascii=False), utc_now_iso()),
    )
