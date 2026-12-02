import sqlite3
from config import BASE_DIR

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "users.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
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
            return

        cols = {row["name"] for row in cursor.execute("PRAGMA table_info(users)").fetchall()}
        if "id" not in cols:
            # Eski jadvaldan yangi tartib raqamli (1, 2, 3...) jadvalga xavfsiz ko'chirish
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

        conn.commit()


def register_user(
    user_id: int,
    username: str | None = None,
    full_name: str | None = None,
) -> tuple[bool, int | None]:
    """
    Foydalanuvchini bazaga saqlaydi.
    Yangi foydalanuvchi bo'lsa (True, tartib_raqami_id) qaytaradi (1, 2, 3...).
    Allaqachon mavjud bo'lsa profilini yangilaydi va (False, tartib_raqami_id) qaytaradi.
    """
    try:
        with _connect() as conn:
            cursor = conn.cursor()
            row = cursor.execute(
                "SELECT id, username, full_name, is_active FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()

            if row is None:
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
    except Exception as e:
        print(f"Baza xatoligi (register_user): {e}")
        return False, None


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
    faqat holatini nofaol (is_active = 0) qilib belgilaydi.
    """
    try:
        with _connect() as conn:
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
    except Exception as e:
        print(f"Baza xatoligi (mark_user_left): {e}")


def get_users_count() -> int:
    """Bazadagi barcha saqlangan foydalanuvchilar soni (chiqib ketganlar ham saqlanadi)."""
    try:
        with _connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
            return int(row["cnt"]) if row else 0
    except Exception as e:
        print(f"Baza xatoligi (get_users_count): {e}")
        return 0


def get_user_record(user_id: int) -> dict | None:
    """Bitta foydalanuvchining bazadagi ma'lumotini qaytaradi."""
    try:
        with _connect() as conn:
            row = conn.execute(
                """
                SELECT id, user_id, username, full_name, is_active, created_at
                FROM users
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()
            return dict(row) if row else None
    except Exception as e:
        print(f"Baza xatoligi (get_user_record): {e}")
        return None


def get_all_users(limit: int = 15, offset: int = 0) -> list[dict]:
    """Bazadagi foydalanuvchilarni tartib raqami bo'yicha (1, 2, 3...) qaytaradi."""
    try:
        with _connect() as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, username, full_name, is_active, created_at
                FROM users
                ORDER BY id ASC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return [dict(r) for r in rows]
    except Exception as e:
        print(f"Baza xatoligi (get_all_users): {e}")
        return []


# Modul yuklanganda bazani avtomatik tekshirish/migratsiya qilish
init_db()
