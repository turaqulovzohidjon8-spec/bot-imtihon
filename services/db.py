import logging
import sqlite3
import requests
from config import BASE_DIR, SUPABASE_KEY, SUPABASE_URL

logger = logging.getLogger(__name__)

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "users.db"

_HTTP = requests.Session()
_TIMEOUT = 8


def is_supabase_enabled() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def get_storage_label() -> str:
    if is_supabase_enabled():
        return "Supabase + Lokal SQLite (Ikkalasiga ham saqlanadi ✅)"
    return "Lokal SQLite (Render restartda tozalanishi mumkin ⚠️)"


def _sb_url(path: str = "users") -> str:
    return f"{SUPABASE_URL}/rest/v1/{path}"


def _sb_headers(extra: dict | None = None) -> dict:
    headers = {
        "apikey": SUPABASE_KEY,
        "Content-Type": "application/json",
    }
    # Yangi sb_publishable_ / sb_secret_ kalitlari JWT emas, shuning uchun Bearer qo'yilmaydi
    if not SUPABASE_KEY.startswith(("sb_publishable_", "sb_secret_")):
        headers["Authorization"] = f"Bearer {SUPABASE_KEY}"
    if extra:
        headers.update(extra)
    return headers


def _normalize_row(row: dict) -> dict:
    created = str(row.get("created_at") or "")
    if "T" in created:
        created = created[:19].replace("T", " ")
    return {
        "id": row.get("id"),
        "user_id": row.get("user_id"),
        "username": row.get("username"),
        "full_name": row.get("full_name"),
        "is_active": 1 if row.get("is_active", True) in (True, 1) else 0,
        "created_at": created,
    }


def _sb_compact_ids() -> int:
    """
    Supabase jadvalida o'chirilgan qatorlar sababli id da uzilish (1, 2, 4, 5) bo'lsa,
    ularni 1, 2, 3, 4 ko'rinishida qayta tartiblaydi va jami sonni qaytaradi.
    """
    resp = _HTTP.get(
        _sb_url("users"),
        headers=_sb_headers(),
        params={"select": "id", "order": "id.asc"},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    rows = resp.json() or []
    for expected_id, row in enumerate(rows, start=1):
        cur_id = row.get("id")
        if cur_id is not None and cur_id != expected_id:
            patch_resp = _HTTP.patch(
                _sb_url("users"),
                headers=_sb_headers(),
                params={"id": f"eq.{cur_id}"},
                json={"id": expected_id},
                timeout=_TIMEOUT,
            )
            patch_resp.raise_for_status()
    return len(rows)


def _sqlite_compact_ids(conn: sqlite3.Connection) -> int:
    rows = conn.execute("SELECT id FROM users ORDER BY id ASC").fetchall()
    for expected_id, row in enumerate(rows, start=1):
        cur_id = row["id"]
        if cur_id != expected_id:
            conn.execute("UPDATE users SET id = ? WHERE id = ?", (expected_id, cur_id))
    total = len(rows)
    try:
        conn.execute(
            "UPDATE sqlite_sequence SET seq = ? WHERE name = 'users'",
            (total,),
        )
    except sqlite3.OperationalError:
        pass
    return total


def _sb_get_user(user_id: int) -> dict | None:
    resp = _HTTP.get(
        _sb_url("users"),
        headers=_sb_headers(),
        params={
            "user_id": f"eq.{user_id}",
            "select": "id,user_id,username,full_name,is_active,created_at",
            "limit": "1",
        },
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    rows = resp.json()
    return _normalize_row(rows[0]) if rows else None


def _connect_sqlite() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect_sqlite() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='users'
            """
        )
        exists = cursor.fetchone() is not None

        if not exists:
            cursor.execute(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER UNIQUE NOT NULL,
                    username TEXT,
                    full_name TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.commit()
        else:
            cols = {row["name"] for row in cursor.execute("PRAGMA table_info(users)").fetchall()}
            if "id" not in cols:
                cursor.execute("ALTER TABLE users RENAME TO users_old")
                cursor.execute(
                    """
                    CREATE TABLE users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER UNIQUE NOT NULL,
                        username TEXT,
                        full_name TEXT,
                        is_active INTEGER NOT NULL DEFAULT 1,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                cursor.execute(
                    """
                    INSERT INTO users (user_id, username, full_name, is_active, created_at)
                    SELECT user_id, username, full_name, 1, created_at
                    FROM users_old
                    ORDER BY created_at ASC, rowid ASC
                    """
                )
                cursor.execute("DROP TABLE users_old")
            elif "is_active" not in cols:
                cursor.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
            _sqlite_compact_ids(conn)
            conn.commit()

    if is_supabase_enabled():
        try:
            resp = _HTTP.get(
                _sb_url("users"),
                headers=_sb_headers(),
                params={"select": "id", "limit": "1"},
                timeout=_TIMEOUT,
            )
            if resp.status_code == 200:
                try:
                    _sb_compact_ids()
                except Exception as exc:
                    logger.warning(f"⚠️ Supabase id tartiblashda xatolik: {exc}")
                logger.info("✅ Supabase va lokal SQLite bazalari tayyor!")
            else:
                logger.warning(
                    f"⚠️ Supabase tekshiruv javobi ({resp.status_code}): {resp.text[:200]}. "
                    "Supabase SQL Editor da supabase_setup.sql ni ishga tushirganingizni tekshiring."
                )
        except Exception as exc:
            logger.warning(f"⚠️ Supabase ulanishini tekshirishda xatolik: {exc}")


def _sqlite_register_user(
    user_id: int,
    username: str | None = None,
    full_name: str | None = None,
    preferred_id: int | None = None,
) -> tuple[bool, int | None]:
    try:
        with _connect_sqlite() as conn:
            cursor = conn.cursor()
            row = cursor.execute(
                "SELECT id, username, full_name, is_active FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()

            if row is None:
                _sqlite_compact_ids(conn)
                if preferred_id is not None:
                    taken = cursor.execute(
                        "SELECT 1 FROM users WHERE id = ?",
                        (preferred_id,),
                    ).fetchone()
                    if taken is None:
                        cursor.execute(
                            """
                            INSERT INTO users (id, user_id, username, full_name, is_active)
                            VALUES (?, ?, ?, ?, 1)
                            """,
                            (preferred_id, user_id, username, full_name),
                        )
                        conn.commit()
                        return True, preferred_id

                cursor.execute(
                    """
                    INSERT INTO users (user_id, username, full_name, is_active)
                    VALUES (?, ?, ?, 1)
                    """,
                    (user_id, username, full_name),
                )
                conn.commit()
                return True, cursor.lastrowid

            if (
                row["username"] != username
                or row["full_name"] != full_name
                or row["is_active"] != 1
            ):
                cursor.execute(
                    """
                    UPDATE users
                    SET username = ?, full_name = ?, is_active = 1
                    WHERE user_id = ?
                    """,
                    (username, full_name, user_id),
                )
                conn.commit()
            return False, row["id"]
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (register_user): {exc}")
        return False, None


def register_user(
    user_id: int,
    username: str | None = None,
    full_name: str | None = None,
) -> tuple[bool, int | None]:
    """
    Foydalanuvchini Supabase va botning lokal bazasiga ketma-ket ID (1, 2, 3...) bilan saqlaydi.
    Yangi bo'lsa (True, id), mavjud bo'lsa profilni yangilab (False, id) qaytaradi.
    """
    if is_supabase_enabled():
        try:
            existing = _sb_get_user(user_id)
            if existing is None:
                total_before = _sb_compact_ids()
                next_id = total_before + 1
                resp = _HTTP.post(
                    _sb_url("users"),
                    headers=_sb_headers({"Prefer": "return=representation"}),
                    json={
                        "id": next_id,
                        "user_id": user_id,
                        "username": username,
                        "full_name": full_name,
                        "is_active": True,
                    },
                    timeout=_TIMEOUT,
                )
                if resp.status_code == 409:
                    dup = _sb_get_user(user_id)
                    if dup is not None:
                        _sqlite_register_user(user_id, username, full_name, preferred_id=dup["id"])
                        return False, dup["id"]
                    retry_total = _sb_compact_ids()
                    resp = _HTTP.post(
                        _sb_url("users"),
                        headers=_sb_headers({"Prefer": "return=representation"}),
                        json={
                            "id": retry_total + 1,
                            "user_id": user_id,
                            "username": username,
                            "full_name": full_name,
                            "is_active": True,
                        },
                        timeout=_TIMEOUT,
                    )
                resp.raise_for_status()
                created = resp.json()
                seq_id = created[0]["id"] if created else next_id
                _sqlite_register_user(user_id, username, full_name, preferred_id=seq_id)
                return True, seq_id

            if (
                existing["username"] != username
                or existing["full_name"] != full_name
                or existing["is_active"] != 1
            ):
                patch_resp = _HTTP.patch(
                    _sb_url("users"),
                    headers=_sb_headers(),
                    params={"user_id": f"eq.{user_id}"},
                    json={
                        "username": username,
                        "full_name": full_name,
                        "is_active": True,
                    },
                    timeout=_TIMEOUT,
                )
                patch_resp.raise_for_status()
            _sqlite_register_user(user_id, username, full_name, preferred_id=existing["id"])
            return False, existing["id"]
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (register_user), lokal bazaga saqlanmoqda: {exc}")

    return _sqlite_register_user(user_id, username, full_name)


def add_user(user_id: int, username: str | None = None, full_name: str | None = None) -> bool:
    """Oldingi chaqiruvlar bilan moslik uchun wrapper."""
    is_new, _ = register_user(user_id=user_id, username=username, full_name=full_name)
    return is_new


def mark_user_left(
    user_id: int,
    username: str | None = None,
    full_name: str | None = None,
) -> None:
    """
    Foydalanuvchi botdan chiqib ketsa ham bazadan o'chirmasdan saqlab qoladi,
    faqat holatini nofaol (is_active = 0/False) qilib belgilaydi.
    """
    if is_supabase_enabled():
        try:
            existing = _sb_get_user(user_id)
            if existing is None:
                resp = _HTTP.post(
                    _sb_url("users"),
                    headers=_sb_headers(),
                    json={
                        "user_id": user_id,
                        "username": username,
                        "full_name": full_name,
                        "is_active": False,
                    },
                    timeout=_TIMEOUT,
                )
                if resp.status_code != 409:
                    resp.raise_for_status()
            else:
                resp = _HTTP.patch(
                    _sb_url("users"),
                    headers=_sb_headers(),
                    params={"user_id": f"eq.{user_id}"},
                    json={"is_active": False},
                    timeout=_TIMEOUT,
                )
                resp.raise_for_status()
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (mark_user_left): {exc}")

    try:
        with _connect_sqlite() as conn:
            cursor = conn.cursor()
            row = cursor.execute(
                "SELECT id FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if row is None:
                cursor.execute(
                    """
                    INSERT INTO users (user_id, username, full_name, is_active)
                    VALUES (?, ?, ?, 0)
                    """,
                    (user_id, username, full_name),
                )
            else:
                cursor.execute(
                    "UPDATE users SET is_active = 0 WHERE user_id = ?",
                    (user_id,),
                )
            conn.commit()
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (mark_user_left): {exc}")


def get_users_count() -> int:
    """Bazadagi barcha saqlangan foydalanuvchilar soni (chiqib ketganlar ham saqlanadi)."""
    if is_supabase_enabled():
        try:
            resp = _HTTP.get(
                _sb_url("users"),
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
            logger.warning(f"Supabase xatoligi (get_users_count): {exc}")

    try:
        with _connect_sqlite() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
            return int(row["cnt"]) if row else 0
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (get_users_count): {exc}")
        return 0


def get_user_record(user_id: int) -> dict | None:
    """Bitta foydalanuvchining bazadagi ma'lumotini qaytaradi."""
    if is_supabase_enabled():
        try:
            return _sb_get_user(user_id)
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (get_user_record): {exc}")

    try:
        with _connect_sqlite() as conn:
            row = conn.execute(
                """
                SELECT id, user_id, username, full_name, is_active, created_at
                FROM users
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()
            return _normalize_row(dict(row)) if row else None
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (get_user_record): {exc}")
        return None


def get_all_users(limit: int = 15, offset: int = 0) -> list[dict]:
    """Bazadagi foydalanuvchilarni tartib raqami bo'yicha (1, 2, 3...) qaytaradi."""
    if is_supabase_enabled():
        try:
            _sb_compact_ids()
            resp = _HTTP.get(
                _sb_url("users"),
                headers=_sb_headers(),
                params={
                    "select": "id,user_id,username,full_name,is_active,created_at",
                    "order": "id.asc",
                    "limit": str(limit),
                    "offset": str(offset),
                },
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            return [_normalize_row(r) for r in resp.json()]
        except Exception as exc:
            logger.warning(f"Supabase xatoligi (get_all_users): {exc}")

    try:
        with _connect_sqlite() as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, username, full_name, is_active, created_at
                FROM users
                ORDER BY id ASC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return [_normalize_row(dict(r)) for r in rows]
    except Exception as exc:
        logger.warning(f"SQLite xatoligi (get_all_users): {exc}")
        return []


# Modul yuklanganda bazani avtomatik tekshirish/migratsiya qilish
init_db()
