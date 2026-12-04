from contextlib import contextmanager
import logging
import sqlite3
from services.db import (
    _HTTP,
    _TIMEOUT,
    _connect_sqlite,
    _sb_headers,
    _sb_url,
    is_supabase_enabled,
)

logger = logging.getLogger(__name__)


@contextmanager
def _movies_conn():
    conn = _connect_sqlite()
    try:
        yield conn
    finally:
        conn.close()


def _normalize_movie(row: dict) -> dict:
    created = str(row.get("created_at") or "")
    if "T" in created:
        created = created[:19].replace("T", " ")
    return {
        "id": row.get("id"),
        "code": str(row.get("code") or "").strip(),
        "title": str(row.get("title") or "").strip(),
        "description": str(row.get("description") or "").strip(),
        "file_id": str(row.get("file_id") or "").strip(),
        "file_type": str(row.get("file_type") or "video").strip() or "video",
        "views": int(row.get("views") or 0),
        "created_at": created,
    }


def _normalize_code(code: str) -> str:
    return code.strip().lstrip("#").strip()


_SB_MOVIES_READY: bool | None = None


def init_movies_db() -> None:
    """SQLite va Supabase da movies jadvalini tekshiradi."""
    global _SB_MOVIES_READY
    with _movies_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS movies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL COLLATE NOCASE,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                file_id TEXT NOT NULL,
                file_type TEXT NOT NULL DEFAULT 'video',
                views INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_movies_code ON movies (code)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_movies_title ON movies (title)")
        conn.commit()

    if is_supabase_enabled():
        try:
            resp = _HTTP.get(
                _sb_url("movies"),
                headers=_sb_headers(),
                params={"select": "id", "limit": "1"},
                timeout=_TIMEOUT,
            )
            if resp.status_code == 200:
                _SB_MOVIES_READY = True
                logger.info("✅ Supabase movies jadvali tayyor!")
            else:
                _SB_MOVIES_READY = False
                logger.warning(
                    f"⚠️ Supabase movies jadvali topilmadi ({resp.status_code}). "
                    "Supabase SQL Editor da yangilangan supabase_setup.sql ni ishga tushiring; "
                    "hozircha kinolar lokal SQLite da saqlanadi."
                )
        except Exception as exc:
            _SB_MOVIES_READY = False
            logger.warning(f"⚠️ Supabase movies tekshiruv xatoligi: {exc}")


def _sb_movies_available() -> bool:
    global _SB_MOVIES_READY
    if not is_supabase_enabled():
        return False
    if _SB_MOVIES_READY is True:
        return True
    try:
        resp = _HTTP.get(
            _sb_url("movies"),
            headers=_sb_headers(),
            params={"select": "id", "limit": "1"},
            timeout=_TIMEOUT,
        )
        _SB_MOVIES_READY = resp.status_code == 200
        return _SB_MOVIES_READY
    except Exception:
        return False


def get_next_movie_code() -> str:
    """Mavjud raqamli kino kodlaridan keyingi bo'sh kodni qaytaradi (1, 2, 3...)."""
    codes: list[str] = []
    if _sb_movies_available():
        try:
            resp = _HTTP.get(
                _sb_url("movies"),
                headers=_sb_headers(),
                params={"select": "code"},
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            codes = [str(r.get("code") or "") for r in (resp.json() or [])]
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (get_next_movie_code): {exc}")

    if not codes:
        try:
            with _movies_conn() as conn:
                rows = conn.execute("SELECT code FROM movies").fetchall()
                codes = [str(r["code"]) for r in rows]
        except Exception as exc:
            logger.warning(f"SQLite xatoligi (get_next_movie_code): {exc}")

    max_num = 0
    existing_set = set()
    for c in codes:
        clean = _normalize_code(c)
        existing_set.add(clean.lower())
        if clean.isdigit():
            max_num = max(max_num, int(clean))

    candidate = max_num + 1
    while str(candidate) in existing_set:
        candidate += 1
    return str(candidate)


def get_movie_by_code(code: str) -> dict | None:
    clean_code = _normalize_code(code)
    if not clean_code:
        return None

    if _sb_movies_available():
        try:
            resp = _HTTP.get(
                _sb_url("movies"),
                headers=_sb_headers(),
                params={
                    "code": f"ilike.{clean_code}",
                    "select": "id,code,title,description,file_id,file_type,views,created_at",
                    "limit": "1",
                },
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            rows = resp.json() or []
            if rows:
                return _normalize_movie(rows[0])
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (get_movie_by_code): {exc}")

    try:
        with _movies_conn() as conn:
            row = conn.execute(
                """
                SELECT id, code, title, description, file_id, file_type, views, created_at
                FROM movies
                WHERE LOWER(code) = LOWER(?)
                LIMIT 1
                """,
                (clean_code,),
            ).fetchone()
            return _normalize_movie(dict(row)) if row else None
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (get_movie_by_code): {exc}")
        return None


def add_movie(
    code: str,
    title: str,
    file_id: str,
    file_type: str = "video",
    description: str = "",
) -> dict:
    clean_code = _normalize_code(code)
    clean_title = title.strip()
    clean_desc = description.strip()
    if not clean_code:
        raise ValueError("Kino kodi bo'sh bo'lishi mumkin emas.")
    if not clean_title:
        raise ValueError("Kino nomi bo'sh bo'lishi mumkin emas.")
    if get_movie_by_code(clean_code) is not None:
        raise ValueError(f"#{clean_code} kodli kino allaqachon mavjud.")

    payload = {
        "code": clean_code,
        "title": clean_title,
        "description": clean_desc,
        "file_id": file_id,
        "file_type": file_type,
        "views": 0,
    }

    sb_saved: dict | None = None
    if _sb_movies_available():
        try:
            resp = _HTTP.post(
                _sb_url("movies"),
                headers=_sb_headers({"Prefer": "return=representation"}),
                json=payload,
                timeout=_TIMEOUT,
            )
            if resp.status_code == 409:
                raise ValueError(f"#{clean_code} kodli kino allaqachon mavjud.")
            resp.raise_for_status()
            rows = resp.json() or []
            if rows:
                sb_saved = _normalize_movie(rows[0])
        except ValueError:
            raise
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (add_movie): {exc}")

    try:
        with _movies_conn() as conn:
            conn.execute(
                """
                INSERT INTO movies (code, title, description, file_id, file_type, views)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (clean_code, clean_title, clean_desc, file_id, file_type),
            )
            conn.commit()
    except sqlite3.IntegrityError:
        if sb_saved is None:
            raise ValueError(f"#{clean_code} kodli kino allaqachon mavjud.")
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (add_movie): {exc}")
        if sb_saved is None:
            raise

    return sb_saved or get_movie_by_code(clean_code) or _normalize_movie(payload)


def update_movie(
    code: str,
    *,
    new_code: str | None = None,
    title: str | None = None,
    description: str | None = None,
    file_id: str | None = None,
    file_type: str | None = None,
) -> dict | None:
    clean_code = _normalize_code(code)
    existing = get_movie_by_code(clean_code)
    if existing is None:
        return None

    updates: dict = {}
    if new_code is not None:
        clean_new = _normalize_code(new_code)
        if not clean_new:
            raise ValueError("Yangi kod bo'sh bo'lishi mumkin emas.")
        if clean_new.lower() != clean_code.lower() and get_movie_by_code(clean_new) is not None:
            raise ValueError(f"#{clean_new} kodli kino allaqachon mavjud.")
        updates["code"] = clean_new
    if title is not None:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Kino nomi bo'sh bo'lishi mumkin emas.")
        updates["title"] = clean_title
    if description is not None:
        updates["description"] = description.strip()
    if file_id is not None:
        updates["file_id"] = file_id
    if file_type is not None:
        updates["file_type"] = file_type

    if not updates:
        return existing

    if _sb_movies_available():
        try:
            resp = _HTTP.patch(
                _sb_url("movies"),
                headers=_sb_headers(),
                params={"code": f"ilike.{clean_code}"},
                json=updates,
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (update_movie): {exc}")

    try:
        set_clauses = ", ".join(f"{k} = ?" for k in updates.keys())
        values = list(updates.values()) + [clean_code]
        with _movies_conn() as conn:
            conn.execute(
                f"UPDATE movies SET {set_clauses} WHERE LOWER(code) = LOWER(?)",
                values,
            )
            conn.commit()
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (update_movie): {exc}")

    target_code = updates.get("code", clean_code)
    return get_movie_by_code(target_code)


def delete_movie(code: str) -> bool:
    clean_code = _normalize_code(code)
    if not clean_code:
        return False

    deleted = False
    if _sb_movies_available():
        try:
            resp = _HTTP.delete(
                _sb_url("movies"),
                headers=_sb_headers({"Prefer": "return=representation"}),
                params={"code": f"ilike.{clean_code}"},
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            if resp.json():
                deleted = True
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (delete_movie): {exc}")

    try:
        with _movies_conn() as conn:
            cur = conn.execute(
                "DELETE FROM movies WHERE LOWER(code) = LOWER(?)",
                (clean_code,),
            )
            conn.commit()
            if cur.rowcount > 0:
                deleted = True
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (delete_movie): {exc}")

    return deleted


def increment_movie_views(code: str) -> None:
    clean_code = _normalize_code(code)
    if not clean_code:
        return

    if _sb_movies_available():
        try:
            movie = get_movie_by_code(clean_code)
            if movie is not None:
                resp = _HTTP.patch(
                    _sb_url("movies"),
                    headers=_sb_headers(),
                    params={"code": f"ilike.{clean_code}"},
                    json={"views": movie["views"] + 1},
                    timeout=_TIMEOUT,
                )
                resp.raise_for_status()
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (increment_movie_views): {exc}")

    try:
        with _movies_conn() as conn:
            conn.execute(
                "UPDATE movies SET views = views + 1 WHERE LOWER(code) = LOWER(?)",
                (clean_code,),
            )
            conn.commit()
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (increment_movie_views): {exc}")


def search_movies(query: str, limit: int = 10) -> list[dict]:
    clean_query = query.strip()
    if not clean_query:
        return []

    exact = get_movie_by_code(clean_query)
    if exact is not None:
        return [exact]

    if _sb_movies_available():
        try:
            safe_sb_query = "".join(ch for ch in clean_query if ch not in "*(),")
            if safe_sb_query:
                resp = _HTTP.get(
                    _sb_url("movies"),
                    headers=_sb_headers(),
                    params={
                        "or": f"(title.ilike.*{safe_sb_query}*,description.ilike.*{safe_sb_query}*)",
                        "select": "id,code,title,description,file_id,file_type,views,created_at",
                        "order": "views.desc,id.desc",
                        "limit": str(limit),
                    },
                    timeout=_TIMEOUT,
                )
                resp.raise_for_status()
                return [_normalize_movie(r) for r in (resp.json() or [])]
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (search_movies): {exc}")

    try:
        like_pat = f"%{clean_query}%"
        with _movies_conn() as conn:
            rows = conn.execute(
                """
                SELECT id, code, title, description, file_id, file_type, views, created_at
                FROM movies
                WHERE title LIKE ? COLLATE NOCASE
                   OR description LIKE ? COLLATE NOCASE
                ORDER BY views DESC, id DESC
                LIMIT ?
                """,
                (like_pat, like_pat, limit),
            ).fetchall()
            return [_normalize_movie(dict(r)) for r in rows]
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (search_movies): {exc}")
        return []


def get_movies_count() -> int:
    if _sb_movies_available():
        try:
            resp = _HTTP.get(
                _sb_url("movies"),
                headers=_sb_headers({"Prefer": "count=exact"}),
                params={"select": "id", "limit": "1"},
                timeout=_TIMEOUT,
            )
            if resp.status_code in (200, 206):
                content_range = resp.headers.get("Content-Range", "")
                if "/" in content_range:
                    total_str = content_range.split("/")[-1]
                    if total_str.isdigit():
                        return int(total_str)
                rows = resp.json()
                return len(rows) if isinstance(rows, list) else 0
            resp.raise_for_status()
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (get_movies_count): {exc}")

    try:
        with _movies_conn() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM movies").fetchone()
            return int(row["cnt"]) if row else 0
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (get_movies_count): {exc}")
        return 0


def get_movies_page(limit: int = 10, offset: int = 0) -> list[dict]:
    if _sb_movies_available():
        try:
            resp = _HTTP.get(
                _sb_url("movies"),
                headers=_sb_headers(),
                params={
                    "select": "id,code,title,description,file_id,file_type,views,created_at",
                    "order": "id.desc",
                    "limit": str(limit),
                    "offset": str(offset),
                },
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            return [_normalize_movie(r) for r in (resp.json() or [])]
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (get_movies_page): {exc}")

    try:
        with _movies_conn() as conn:
            rows = conn.execute(
                """
                SELECT id, code, title, description, file_id, file_type, views, created_at
                FROM movies
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return [_normalize_movie(dict(r)) for r in rows]
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (get_movies_page): {exc}")
        return []
