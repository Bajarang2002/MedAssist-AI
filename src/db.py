import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import psycopg2
from psycopg2.extras import RealDictCursor


def get_db():
    """Create and return a PostgreSQL connection with RealDictCursor."""
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL is not set.")
    return psycopg2.connect(database_url, cursor_factory=RealDictCursor)


_db_initialized = False


def init_db():
    """Initialize required tables and apply idempotent schema migrations."""
    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id UUID PRIMARY KEY,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            age INTEGER,
            biological_sex TEXT,
            blood_group TEXT,
            allergies TEXT,
            chronic_conditions TEXT,
            medications TEXT,
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS password_resets (
            id SERIAL PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            used BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMP NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id UUID PRIMARY KEY,
            user_id UUID REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT 'general',
            is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id SERIAL PRIMARY KEY,
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            sources_json TEXT,
            response_mode TEXT NOT NULL DEFAULT 'general',
            feedback TEXT,
            created_at TIMESTAMP NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS health_notes (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Saved Answer',
            created_at TIMESTAMP NOT NULL
        )
        """
    )

    # Safe migrations for pre-existing tables
    migrations = [
        "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id) ON DELETE CASCADE",
        "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS mode TEXT NOT NULL DEFAULT 'general'",
        "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS is_pinned BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS sources_json TEXT",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS response_mode TEXT NOT NULL DEFAULT 'general'",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS feedback TEXT",
    ]
    for stmt in migrations:
        cur.execute(stmt)

    cur.execute("CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON conversations(user_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_health_notes_user_id ON health_notes(user_id)")

    conn.commit()
    cur.close()
    conn.close()


def ensure_db():
    """Ensure the database schema is initialized once per process."""
    global _db_initialized
    if not _db_initialized:
        init_db()
        _db_initialized = True


# --------------------------------------------------
# User & Auth Queries
# --------------------------------------------------

def create_user(full_name: str, email: str, password_hash: str) -> dict:
    """Insert a new user record and return its public fields."""
    user_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    normalized_email = email.strip().lower()

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO users (id, full_name, email, password_hash, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id, full_name, email, age, biological_sex, blood_group,
                  allergies, chronic_conditions, medications, created_at
        """,
        (user_id, full_name.strip(), normalized_email, password_hash, now, now),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return serialize_user(row)


def get_user_by_email(email: str) -> dict | None:
    """Fetch full user row (including password_hash) by email."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email = %s", (email.strip().lower(),))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: str) -> dict | None:
    """Fetch public user profile by UUID."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, full_name, email, age, biological_sex, blood_group,
               allergies, chronic_conditions, medications, created_at, updated_at
        FROM users
        WHERE id = %s
        """,
        (user_id,),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    return serialize_user(row) if row else None


def get_user_with_password_by_id(user_id: str) -> dict | None:
    """Fetch full user row including password_hash by UUID."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None


def update_user_password(user_id: str, new_password_hash: str):
    """Update a user's password hash."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE users SET password_hash = %s, updated_at = %s WHERE id = %s",
        (new_password_hash, now, user_id),
    )
    conn.commit()
    cur.close()
    conn.close()


def update_user_profile(user_id: str, profile: dict) -> dict | None:
    """Update editable health profile fields for a user."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    age = profile.get("age")
    if age in ("", None):
        age = None
    else:
        try:
            age = max(0, min(125, int(age)))
        except (TypeError, ValueError):
            age = None

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE users
        SET full_name = COALESCE(NULLIF(%s, ''), full_name),
            age = %s,
            biological_sex = %s,
            blood_group = %s,
            allergies = %s,
            chronic_conditions = %s,
            medications = %s,
            updated_at = %s
        WHERE id = %s
        RETURNING id, full_name, email, age, biological_sex, blood_group,
                  allergies, chronic_conditions, medications, created_at, updated_at
        """,
        (
            (profile.get("full_name") or "").strip(),
            age,
            (profile.get("biological_sex") or "").strip() or None,
            (profile.get("blood_group") or "").strip() or None,
            (profile.get("allergies") or "").strip() or None,
            (profile.get("chronic_conditions") or "").strip() or None,
            (profile.get("medications") or "").strip() or None,
            now,
            user_id,
        ),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return serialize_user(row) if row else None


def create_password_reset_entry(user_id: str, token_hash: str, ttl_minutes: int = 15):
    """Invalidate previous reset codes and store a new hashed reset code."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    expires_at = now + timedelta(minutes=ttl_minutes)
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE password_resets SET used = TRUE WHERE user_id = %s AND used = FALSE", (user_id,))
    cur.execute(
        """
        INSERT INTO password_resets (user_id, token_hash, expires_at, used, created_at)
        VALUES (%s, %s, %s, FALSE, %s)
        """,
        (user_id, token_hash, expires_at, now),
    )
    conn.commit()
    cur.close()
    conn.close()


def verify_and_consume_reset_code(email: str, token_hash: str) -> str | None:
    """Validate reset code for email, mark used, and return user_id if valid."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT pr.id, pr.user_id
        FROM password_resets pr
        JOIN users u ON u.id = pr.user_id
        WHERE u.email = %s
          AND pr.token_hash = %s
          AND pr.used = FALSE
          AND pr.expires_at >= %s
        ORDER BY pr.id DESC
        LIMIT 1
        """,
        (email.strip().lower(), token_hash, now),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return None

    cur.execute("UPDATE password_resets SET used = TRUE WHERE id = %s", (row["id"],))
    conn.commit()
    cur.close()
    conn.close()
    return str(row["user_id"])


def serialize_user(row) -> dict:
    """Convert a user DB row into a JSON-safe dictionary."""
    if not row:
        return {}
    return {
        "id": str(row["id"]),
        "full_name": row["full_name"],
        "email": row["email"],
        "age": row.get("age"),
        "biological_sex": row.get("biological_sex") or "",
        "blood_group": row.get("blood_group") or "",
        "allergies": row.get("allergies") or "",
        "chronic_conditions": row.get("chronic_conditions") or "",
        "medications": row.get("medications") or "",
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
    }


# --------------------------------------------------
# Conversation & Message Queries (User-Scoped)
# --------------------------------------------------

def create_conversation(user_id: str, title: str = "New Consultation", mode: str = "general") -> str:
    """Create a new conversation owned by user_id."""
    conversation_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO conversations (id, user_id, title, mode, is_pinned, created_at, updated_at)
        VALUES (%s, %s, %s, %s, FALSE, %s, %s)
        """,
        (conversation_id, user_id, title, mode, now, now),
    )
    conn.commit()
    cur.close()
    conn.close()
    return conversation_id


def get_conversation_for_user(conversation_id: str, user_id: str) -> dict | None:
    """Verify and return a conversation owned by user_id."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, user_id, title, mode, is_pinned, created_at, updated_at
        FROM conversations
        WHERE id = %s AND user_id = %s
        """,
        (conversation_id, user_id),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return None
    return {
        "id": str(row["id"]),
        "title": row["title"],
        "mode": row.get("mode") or "general",
        "is_pinned": bool(row.get("is_pinned")),
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


def get_conversations(user_id: str) -> list[dict]:
    """Return all conversations owned by user_id ordered by pinned then updated_at."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT c.id, c.title, c.mode, c.is_pinned, c.created_at, c.updated_at,
               COUNT(m.id) AS message_count
        FROM conversations c
        LEFT JOIN messages m ON m.conversation_id = c.id
        WHERE c.user_id = %s
        GROUP BY c.id
        ORDER BY c.is_pinned DESC, c.updated_at DESC
        """,
        (user_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [
        {
            "id": str(row["id"]),
            "title": row["title"],
            "mode": row.get("mode") or "general",
            "is_pinned": bool(row.get("is_pinned")),
            "message_count": int(row["message_count"]),
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat(),
        }
        for row in rows
    ]


def save_message(
    conversation_id: str,
    role: str,
    content: str,
    sources: list[dict] | None = None,
    response_mode: str = "general",
) -> int:
    """Save a message to a conversation and bump conversation updated_at."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    sources_json = json.dumps(sources) if sources else None

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO messages (conversation_id, role, content, sources_json, response_mode, created_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (conversation_id, role, content, sources_json, response_mode, now),
    )
    msg_id = cur.fetchone()["id"]

    cur.execute(
        "UPDATE conversations SET updated_at = %s WHERE id = %s",
        (now, conversation_id),
    )
    conn.commit()
    cur.close()
    conn.close()
    return msg_id


def get_messages(conversation_id: str) -> list[dict]:
    """Return ordered messages for a conversation including parsed sources and feedback."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, role, content, sources_json, response_mode, feedback, created_at
        FROM messages
        WHERE conversation_id = %s
        ORDER BY id ASC
        """,
        (conversation_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    result = []
    for row in rows:
        sources = []
        if row.get("sources_json"):
            try:
                sources = json.loads(row["sources_json"])
            except json.JSONDecodeError:
                sources = []
        result.append(
            {
                "id": row["id"],
                "role": row["role"],
                "content": row["content"],
                "sources": sources,
                "response_mode": row.get("response_mode") or "general",
                "feedback": row.get("feedback"),
                "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
            }
        )
    return result


def get_latest_assistant_message_meta(conversation_id: str, user_id: str) -> dict | None:
    """Return metadata for the newest assistant message in a user-owned conversation."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT m.id, m.sources_json, m.response_mode, m.feedback
        FROM messages m
        JOIN conversations c ON c.id = m.conversation_id
        WHERE m.conversation_id = %s AND c.user_id = %s AND m.role = 'assistant'
        ORDER BY m.id DESC
        LIMIT 1
        """,
        (conversation_id, user_id),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return None
    sources = []
    if row.get("sources_json"):
        try:
            sources = json.loads(row["sources_json"])
        except json.JSONDecodeError:
            sources = []
    return {
        "id": row["id"],
        "sources": sources,
        "response_mode": row.get("response_mode") or "general",
        "feedback": row.get("feedback"),
    }


def update_message_feedback(message_id: int, user_id: str, feedback: str | None) -> bool:
    """Save thumbs-up/thumbs-down feedback on an assistant message owned by user_id."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE messages m
        SET feedback = %s
        FROM conversations c
        WHERE m.conversation_id = c.id
          AND m.id = %s
          AND c.user_id = %s
        """,
        (feedback, message_id, user_id),
    )
    updated = cur.rowcount > 0
    conn.commit()
    cur.close()
    conn.close()
    return updated


def update_title(conversation_id: str, title: str, user_id: str | None = None):
    """Update a conversation title."""
    conn = get_db()
    cur = conn.cursor()
    if user_id:
        cur.execute(
            "UPDATE conversations SET title = %s WHERE id = %s AND user_id = %s",
            (title, conversation_id, user_id),
        )
    else:
        cur.execute(
            "UPDATE conversations SET title = %s WHERE id = %s",
            (title, conversation_id),
        )
    conn.commit()
    cur.close()
    conn.close()


def update_conversation_meta(
    conversation_id: str,
    user_id: str,
    title: str | None = None,
    is_pinned: bool | None = None,
    mode: str | None = None,
) -> bool:
    """Update title, pin status, or mode for a user-owned conversation."""
    fields = []
    params = []
    if title is not None:
        fields.append("title = %s")
        params.append(title.strip()[:80] or "New Consultation")
    if is_pinned is not None:
        fields.append("is_pinned = %s")
        params.append(bool(is_pinned))
    if mode is not None:
        fields.append("mode = %s")
        params.append(mode)

    if not fields:
        return False

    params.extend([conversation_id, user_id])
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        f"UPDATE conversations SET {', '.join(fields)} WHERE id = %s AND user_id = %s",
        tuple(params),
    )
    updated = cur.rowcount > 0
    conn.commit()
    cur.close()
    conn.close()
    return updated


def delete_conversation(conversation_id: str, user_id: str) -> bool:
    """Delete a conversation owned by user_id."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM conversations WHERE id = %s AND user_id = %s",
        (conversation_id, user_id),
    )
    deleted = cur.rowcount > 0
    conn.commit()
    cur.close()
    conn.close()
    return deleted


def delete_last_assistant_message(conversation_id: str, user_id: str) -> str | None:
    """Remove the latest assistant message so the preceding user query can be regenerated."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT m.id
        FROM messages m
        JOIN conversations c ON c.id = m.conversation_id
        WHERE m.conversation_id = %s AND c.user_id = %s AND m.role = 'assistant'
        ORDER BY m.id DESC
        LIMIT 1
        """,
        (conversation_id, user_id),
    )
    row = cur.fetchone()
    if row:
        cur.execute("DELETE FROM messages WHERE id = %s", (row["id"],))
    cur.execute(
        """
        SELECT m.content
        FROM messages m
        JOIN conversations c ON c.id = m.conversation_id
        WHERE m.conversation_id = %s AND c.user_id = %s AND m.role = 'user'
        ORDER BY m.id DESC
        LIMIT 1
        """,
        (conversation_id, user_id),
    )
    user_row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return user_row["content"] if user_row else None


# --------------------------------------------------
# Health Notes / Bookmarks Queries
# --------------------------------------------------

def create_health_note(user_id: str, title: str, content: str, category: str = "Saved Answer") -> dict:
    """Save a medical bookmark or personal health note for user_id."""
    note_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO health_notes (id, user_id, title, content, category, created_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id, title, content, category, created_at
        """,
        (note_id, user_id, title.strip()[:120] or "Medical Note", content.strip(), category.strip() or "Saved Answer", now),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return {
        "id": str(row["id"]),
        "title": row["title"],
        "content": row["content"],
        "category": row["category"],
        "created_at": row["created_at"].isoformat(),
    }


def get_health_notes(user_id: str) -> list[dict]:
    """Return all saved notes for user_id."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, title, content, category, created_at
        FROM health_notes
        WHERE user_id = %s
        ORDER BY created_at DESC
        """,
        (user_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [
        {
            "id": str(row["id"]),
            "title": row["title"],
            "content": row["content"],
            "category": row["category"],
            "created_at": row["created_at"].isoformat(),
        }
        for row in rows
    ]


def delete_health_note(note_id: str, user_id: str) -> bool:
    """Delete a saved health note owned by user_id."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM health_notes WHERE id = %s AND user_id = %s",
        (note_id, user_id),
    )
    deleted = cur.rowcount > 0
    conn.commit()
    cur.close()
    conn.close()
    return deleted


def get_user_stats(user_id: str) -> dict:
    """Return summary counts for user dashboard."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM conversations WHERE user_id = %s", (user_id,))
    conv_count = int(cur.fetchone()["c"])
    cur.execute(
        """
        SELECT COUNT(*) AS c
        FROM messages m
        JOIN conversations c ON c.id = m.conversation_id
        WHERE c.user_id = %s AND m.role = 'user'
        """,
        (user_id,),
    )
    msg_count = int(cur.fetchone()["c"])
    cur.execute("SELECT COUNT(*) AS c FROM health_notes WHERE user_id = %s", (user_id,))
    note_count = int(cur.fetchone()["c"])
    cur.close()
    conn.close()
    return {
        "conversations": conv_count,
        "questions_asked": msg_count,
        "saved_notes": note_count,
    }
