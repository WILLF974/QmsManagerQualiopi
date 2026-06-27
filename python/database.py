import sqlite3
import json
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "qms.db"


def get_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS app_state (
        id INTEGER PRIMARY KEY,
        key TEXT UNIQUE NOT NULL,
        value TEXT NOT NULL,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY,
        doc_type TEXT NOT NULL,
        filename TEXT NOT NULL,
        filepath TEXT NOT NULL,
        extracted_text TEXT,
        char_count INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS analyses (
        id INTEGER PRIMARY KEY,
        reac_doc_id INTEGER,
        rev_doc_id INTEGER,
        result_json TEXT NOT NULL,
        model_used TEXT,
        token_count INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    conn.commit()
    conn.close()


def save_kv(key: str, value) -> None:
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO app_state (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
        (key, json.dumps(value, ensure_ascii=False)),
    )
    conn.commit()
    conn.close()


def load_kv(key: str, default=None):
    conn = get_db()
    row = conn.execute("SELECT value FROM app_state WHERE key = ?", (key,)).fetchone()
    conn.close()
    return json.loads(row["value"]) if row else default


def save_document(doc_type: str, filename: str, filepath: str, extracted_text: str) -> int:
    conn = get_db()
    conn.execute("DELETE FROM documents WHERE doc_type = ?", (doc_type,))
    cur = conn.execute(
        "INSERT INTO documents (doc_type, filename, filepath, extracted_text, char_count) VALUES (?, ?, ?, ?, ?)",
        (doc_type, filename, filepath, extracted_text, len(extracted_text)),
    )
    doc_id = cur.lastrowid
    conn.commit()
    conn.close()
    return doc_id


def get_document(doc_type: str) -> dict | None:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM documents WHERE doc_type = ? ORDER BY id DESC LIMIT 1", (doc_type,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_documents() -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        "SELECT id, doc_type, filename, char_count, created_at FROM documents ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_document(doc_type: str) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM documents WHERE doc_type = ?", (doc_type,))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def save_analysis(reac_id: int | None, rev_id: int | None, result_json: str, model: str, tokens: int = 0) -> int:
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO analyses (reac_doc_id, rev_doc_id, result_json, model_used, token_count) VALUES (?, ?, ?, ?, ?)",
        (reac_id, rev_id, result_json, model, tokens),
    )
    analysis_id = cur.lastrowid
    conn.commit()
    conn.close()
    return analysis_id


def get_latest_analysis() -> dict | None:
    conn = get_db()
    row = conn.execute("SELECT * FROM analyses ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    if not row:
        return None
    r = dict(row)
    try:
        r["result"] = json.loads(r["result_json"])
    except Exception:
        r["result"] = None
    return r
