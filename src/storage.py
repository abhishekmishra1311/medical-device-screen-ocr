import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

DB_PATH = Path("data/medical_ocr.db")


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id TEXT NOT NULL,
            device_type TEXT NOT NULL,
            image_path TEXT,
            ocr_text TEXT,
            confidence REAL,
            quality_status TEXT,
            structured_data TEXT,
            observations TEXT,
            report_json TEXT,
            sync_status TEXT,
            created_at TEXT
        )
        """
    )

    conn.commit()
    conn.close()


def save_record(
    patient_id: str,
    device_type: str,
    image_path: str,
    ocr_text: str,
    confidence: float,
    quality_status: str,
    structured_data: Dict,
    observations: List[Dict],
    report_json: Dict,
    sync_status: str = "PENDING",
) -> None:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO records (
            patient_id,
            device_type,
            image_path,
            ocr_text,
            confidence,
            quality_status,
            structured_data,
            observations,
            report_json,
            sync_status,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            patient_id,
            device_type,
            image_path,
            ocr_text,
            confidence,
            quality_status,
            json.dumps(structured_data),
            json.dumps(observations),
            json.dumps(report_json),
            sync_status,
            datetime.now(timezone.utc).isoformat(),
        ),
    )

    conn.commit()
    conn.close()


def get_all_records() -> List[Dict]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM records ORDER BY id DESC")
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows


def mark_synced(record_id: int) -> None:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("UPDATE records SET sync_status = ? WHERE id = ?", ("SYNCED", record_id))
    conn.commit()
    conn.close()
