"""
Database layer for Padmayra Pipeline - PostgreSQL integration.
Replaces in-memory catalogue with persistent PostgreSQL storage.
"""
from __future__ import annotations
import json
import logging
import os
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

import psycopg2
from psycopg2.pool import SimpleConnectionPool
from psycopg2.extras import RealDictCursor, Json

from .models import (
    CatalogueRecord, CatalogueStatus, SareeAttributes, 
    PipelineState, PostingPlatform, DuplicateMatch
)
from .config import config

logger = logging.getLogger(__name__)

# Global connection pool
_pool: Optional[SimpleConnectionPool] = None


def get_database_url() -> str:
    """Get database URL from environment or config."""
    return os.getenv("DATABASE_URL") or "postgresql://padmayra:password@localhost:5432/padmayra"


def init_pool(minconn: int = 1, maxconn: int = 10) -> SimpleConnectionPool:
    """Initialize connection pool."""
    global _pool
    if _pool is None:
        _pool = SimpleConnectionPool(minconn, maxconn, get_database_url())
        logger.info("Database connection pool initialized")
    return _pool


def get_pool() -> SimpleConnectionPool:
    """Get existing pool or create new one."""
    if _pool is None:
        return init_pool()
    return _pool


@contextmanager
def get_conn():
    """Context manager for database connections."""
    pool = get_pool()
    conn = pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


def init_db():
    """Create all tables if they don't exist."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            # Catalogue records table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS catalogue_records (
                    code VARCHAR(20) PRIMARY KEY,
                    number INTEGER UNIQUE NOT NULL,
                    photo_path TEXT NOT NULL,
                    photo_url TEXT DEFAULT '',
                    whatsapp_message_id TEXT DEFAULT '',
                    whatsapp_timestamp TEXT DEFAULT '',
                    attributes JSONB NOT NULL DEFAULT '{}',
                    status VARCHAR(20) NOT NULL DEFAULT 'new',
                    is_edited BOOLEAN NOT NULL DEFAULT FALSE,
                    edited_at TIMESTAMP,
                    edited_by TEXT DEFAULT '',
                    posting_ticks JSONB NOT NULL DEFAULT '{}',
                    posting_links JSONB NOT NULL DEFAULT '{}',
                    posted_at JSONB NOT NULL DEFAULT '{}',
                    poster_path TEXT DEFAULT '',
                    photo_out_path TEXT DEFAULT '',
                    carousel_slides JSONB NOT NULL DEFAULT '[]',
                    carousel_cover_path TEXT DEFAULT '',
                    fb_carousel_slides JSONB NOT NULL DEFAULT '[]',
                    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
                )
            """)
            
            # Create index on number for fast lookups
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_catalogue_number 
                ON catalogue_records(number)
            """)
            
            # Create index on status for filtering
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_catalogue_status 
                ON catalogue_records(status)
            """)
            
            # Pipeline state table (single row)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS pipeline_state (
                    id INTEGER PRIMARY KEY DEFAULT 1,
                    posted_records JSONB NOT NULL DEFAULT '{}',
                    ig_daily_count INTEGER NOT NULL DEFAULT 0,
                    ig_last_post_date DATE,
                    ig_last_post_time TIMESTAMP,
                    fb_monthly_link_count INTEGER NOT NULL DEFAULT 0,
                    fb_month_start DATE,
                    last_run TIMESTAMP,
                    errors JSONB NOT NULL DEFAULT '[]',
                    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
                )
            """)
            
            # Ensure single row exists
            cur.execute("""
                INSERT INTO pipeline_state (id) VALUES (1)
                ON CONFLICT (id) DO NOTHING
            """)
            
            # Processing log table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS processing_log (
                    id BIGSERIAL PRIMARY KEY,
                    record_code VARCHAR(20) REFERENCES catalogue_records(code),
                    stage VARCHAR(50) NOT NULL,
                    status VARCHAR(20) NOT NULL,
                    message TEXT,
                    provider VARCHAR(50),
                    latency_ms INTEGER,
                    created_at TIMESTAMP NOT NULL DEFAULT NOW()
                )
            """)
            
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_processing_log_record 
                ON processing_log(record_code)
            """)
            
            conn.commit()
            logger.info("Database tables initialized")


# ─── Catalogue Record Operations ───

def save_record(record: CatalogueRecord) -> CatalogueRecord:
    """Insert or update a catalogue record."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO catalogue_records (
                    code, number, photo_path, photo_url, whatsapp_message_id,
                    whatsapp_timestamp, attributes, status, is_edited, edited_at,
                    edited_by, posting_ticks, posting_links, posted_at,
                    poster_path, photo_out_path, carousel_slides,
                    carousel_cover_path, fb_carousel_slides,
                    created_at, updated_at
                ) VALUES (
                    %(code)s, %(number)s, %(photo_path)s, %(photo_url)s, %(whatsapp_message_id)s,
                    %(whatsapp_timestamp)s, %(attributes)s, %(status)s, %(is_edited)s, %(edited_at)s,
                    %(edited_by)s, %(posting_ticks)s, %(posting_links)s, %(posted_at)s,
                    %(poster_path)s, %(photo_out_path)s, %(carousel_slides)s,
                    %(carousel_cover_path)s, %(fb_carousel_slides)s,
                    %(created_at)s, %(updated_at)s
                )
                ON CONFLICT (code) DO UPDATE SET
                    photo_path = EXCLUDED.photo_path,
                    photo_url = EXCLUDED.photo_url,
                    whatsapp_message_id = EXCLUDED.whatsapp_message_id,
                    whatsapp_timestamp = EXCLUDED.whatsapp_timestamp,
                    attributes = EXCLUDED.attributes,
                    status = EXCLUDED.status,
                    is_edited = EXCLUDED.is_edited,
                    edited_at = EXCLUDED.edited_at,
                    edited_by = EXCLUDED.edited_by,
                    posting_ticks = EXCLUDED.posting_ticks,
                    posting_links = EXCLUDED.posting_links,
                    posted_at = EXCLUDED.posted_at,
                    poster_path = EXCLUDED.poster_path,
                    photo_out_path = EXCLUDED.photo_out_path,
                    carousel_slides = EXCLUDED.carousel_slides,
                    carousel_cover_path = EXCLUDED.carousel_cover_path,
                    fb_carousel_slides = EXCLUDED.fb_carousel_slides,
                    updated_at = EXCLUDED.updated_at
                RETURNING *
            """, {
                "code": record.code,
                "number": record.number,
                "photo_path": record.photo_path,
                "photo_url": record.photo_url,
                "whatsapp_message_id": record.whatsapp_message_id,
                "whatsapp_timestamp": record.whatsapp_timestamp,
                "attributes": Json(record.attributes.to_catalogue_dict()),
                "status": record.status.value,
                "is_edited": record.is_edited,
                "edited_at": record.edited_at,
                "edited_by": record.edited_by,
                "posting_ticks": Json({k.value: v for k, v in record.posting_ticks.items()}),
                "posting_links": Json(record.posting_links),
                "posted_at": Json({k.value: v for k, v in record.posted_at.items()}),
                "poster_path": record.poster_path,
                "photo_out_path": record.photo_out_path,
                "carousel_slides": Json(record.carousel_slides),
                "carousel_cover_path": record.carousel_cover_path,
                "fb_carousel_slides": Json(record.fb_carousel_slides),
                "created_at": record.created_at,
                "updated_at": record.updated_at,
            })
            conn.commit()
            return record


def get_record(code: str) -> Optional[CatalogueRecord]:
    """Get a single record by code (e.g., 'S0361')."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM catalogue_records WHERE code = %s", (code,))
            row = cur.fetchone()
            if not row:
                return None
            return _row_to_record(row)


def get_record_by_number(number: int) -> Optional[CatalogueRecord]:
    """Get a single record by number."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM catalogue_records WHERE number = %s", (number,))
            row = cur.fetchone()
            if not row:
                return None
            return _row_to_record(row)


def get_records(
    status: Optional[CatalogueStatus] = None,
    collection: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[CatalogueRecord]:
    """Get records with optional filters."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            query = "SELECT * FROM catalogue_records WHERE 1=1"
            params = []
            
            if status:
                query += " AND status = %s"
                params.append(status.value)
            
            if collection:
                query += " AND attributes->>'collection' = %s"
                params.append(collection)
            
            query += " ORDER BY number DESC LIMIT %s OFFSET %s"
            params.extend([limit, offset])
            
            cur.execute(query, params)
            rows = cur.fetchall()
            return [_row_to_record(row) for row in rows]


def get_approved_records() -> List[CatalogueRecord]:
    """Get all approved records ready for posting."""
    return get_records(status=CatalogueStatus.APPROVED, limit=1000)


def get_new_records(limit: int = 50) -> List[CatalogueRecord]:
    """Get new records needing analysis."""
    return get_records(status=CatalogueStatus.NEW, limit=limit)


def delete_record(code: str) -> bool:
    """Delete a record by code."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM catalogue_records WHERE code = %s", (code,))
            return cur.rowcount > 0


def _row_to_record(row: Dict[str, Any]) -> CatalogueRecord:
    """Convert database row to CatalogueRecord."""
    attrs_data = row["attributes"] or {}
    if isinstance(attrs_data, str):
        attrs_data = json.loads(attrs_data)
    
    record = CatalogueRecord(
        code=row["code"],
        number=row["number"],
        photo_path=row["photo_path"],
        photo_url=row["photo_url"] or "",
        whatsapp_message_id=row["whatsapp_message_id"] or "",
        whatsapp_timestamp=row["whatsapp_timestamp"] or "",
        attributes=SareeAttributes.from_catalogue_dict(attrs_data),
        status=CatalogueStatus(row["status"]),
        is_edited=row["is_edited"],
        edited_at=row["edited_at"],
        edited_by=row["edited_by"] or "",
        posting_ticks={
            PostingPlatform(k): v for k, v in (row["posting_ticks"] or {}).items()
        },
        posting_links=row["posting_links"] or {},
        posted_at={
            PostingPlatform(k): v for k, v in (row["posted_at"] or {}).items()
        },
        poster_path=row["poster_path"] or "",
        photo_out_path=row["photo_out_path"] or "",
        carousel_slides=row["carousel_slides"] or [],
        carousel_cover_path=row["carousel_cover_path"] or "",
        fb_carousel_slides=row["fb_carousel_slides"] or [],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
    return record


# ─── Pipeline State Operations ───

def load_state() -> PipelineState:
    """Load pipeline state from database."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM pipeline_state WHERE id = 1")
            row = cur.fetchone()
            if not row:
                return PipelineState()
            
            return PipelineState(
                posted_records=row["posted_records"] or {},
                ig_daily_count=row["ig_daily_count"] or 0,
                ig_last_post_date=row["ig_last_post_date"].isoformat() if row["ig_last_post_date"] else "",
                ig_last_post_time=row["ig_last_post_time"].isoformat() if row["ig_last_post_time"] else "",
                fb_monthly_link_count=row["fb_monthly_link_count"] or 0,
                fb_month_start=row["fb_month_start"].isoformat() if row["fb_month_start"] else "",
                last_run=row["last_run"].isoformat() if row["last_run"] else "",
                errors=row["errors"] or [],
            )


def save_state(state: PipelineState):
    """Save pipeline state to database."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE pipeline_state SET
                    posted_records = %s,
                    ig_daily_count = %s,
                    ig_last_post_date = %s,
                    ig_last_post_time = %s,
                    fb_monthly_link_count = %s,
                    fb_month_start = %s,
                    last_run = %s,
                    errors = %s,
                    updated_at = NOW()
                WHERE id = 1
            """, (
                Json(state.posted_records),
                state.ig_daily_count,
                state.ig_last_post_date or None,
                state.ig_last_post_time or None,
                state.fb_monthly_link_count,
                state.fb_month_start or None,
                state.last_run or None,
                Json(state.errors),
            ))
            conn.commit()


# ─── Processing Log ───

def log_processing(
    record_code: str,
    stage: str,
    status: str,
    message: str = "",
    provider: str = "",
    latency_ms: int = 0,
):
    """Log a processing step for debugging/audit."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO processing_log 
                (record_code, stage, status, message, provider, latency_ms)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (record_code, stage, status, message, provider, latency_ms))
            conn.commit()


def get_processing_log(record_code: str, limit: int = 50) -> List[Dict]:
    """Get processing log for a record."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT * FROM processing_log 
                WHERE record_code = %s 
                ORDER BY created_at DESC 
                LIMIT %s
            """, (record_code, limit))
            return cur.fetchall()


# ─── Utility ───

def get_next_record_number() -> int:
    """Get the next available record number."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COALESCE(MAX(number), 0) + 1 FROM catalogue_records")
            return cur.fetchone()[0]


def record_exists(photo_path: str) -> bool:
    """Check if a photo path already exists in catalogue."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM catalogue_records WHERE photo_path = %s LIMIT 1", (photo_path,))
            return cur.fetchone() is not None


def get_stats() -> Dict[str, int]:
    """Get catalogue statistics."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    COUNT(*) as total,
                    COUNT(*) FILTER (WHERE status = 'new') as new,
                    COUNT(*) FILTER (WHERE status = 'approved') as approved,
                    COUNT(*) FILTER (WHERE status = 'hidden') as hidden,
                    COUNT(*) FILTER (WHERE status = 'failed') as failed
                FROM catalogue_records
            """)
            return dict(cur.fetchone())


# ─── Migration Helper ───

def migrate_from_json(json_path: Path):
    """Migrate records from JSON file to database."""
    import json as json_lib
    data = json_lib.loads(json_path.read_text())
    
    for code, record_data in data.items():
        record = CatalogueRecord.from_dict(record_data)
        save_record(record)
        logger.info(f"Migrated {code}")
    
    logger.info(f"Migration complete: {len(data)} records")


if __name__ == "__main__":
    # Test connection
    init_db()
    print("Database initialized successfully")
    print(f"Stats: {get_stats()}")