import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
VOLUME_MOUNT_PATH = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
DEFAULT_DATABASE = (
    Path(VOLUME_MOUNT_PATH) / "users.sqlite3"
    if VOLUME_MOUNT_PATH
    else ROOT / "users.sqlite3"
)
DATABASE = Path(os.environ.get("APP_DB_PATH", DEFAULT_DATABASE))
PORT = int(os.environ.get("PORT", "8000"))
HOST = os.environ.get(
    "HOST", "0.0.0.0" if os.environ.get("RAILWAY_ENVIRONMENT") else "127.0.0.1"
)
SESSION_LIFETIME = 7 * 24 * 60 * 60
PASSWORD_ITERATIONS = 310_000
DUMMY_SALT = os.urandom(16)
COOKIE_SECURE = os.environ.get(
    "COOKIE_SECURE", "true" if os.environ.get("RAILWAY_ENVIRONMENT") else "false"
).lower() == "true"
MAX_AVATAR_BYTES = 1_000_000
MAX_PROFILE_BODY_BYTES = 1_500_000
MAX_MOMENT_IMAGE_BYTES = 500_000
MAX_MOMENT_BODY_BYTES = 800_000
MAX_MOMENTS_PER_USER = 5
DAILY_QUESTIONS = (
    "Какое маленькое событие сегодня сделало тебя счастливее?",
    "Какое место ты мечтаешь посетить ещё раз?",
    "Какой навык ты бы хотел освоить в этом году?",
    "Какая песня всегда поднимает тебе настроение?",
    "Что вкусного ты недавно попробовал?",
    "Какой добрый поступок ты запомнил надолго?",
    "Что помогает тебе перезагрузиться после долгого дня?",
    "Какой фильм или книга недавно тебя удивили?",
    "Если бы сегодня был полностью свободный день, как бы ты его провёл?",
    "Какой маленькой победой ты гордишься на этой неделе?",
)


def connect_database():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def database_connection():
    connection = connect_database()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database():
    with database_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS daily_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                answer_date TEXT NOT NULL,
                answer TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                UNIQUE(user_id, answer_date)
            );
            CREATE TABLE IF NOT EXISTS moments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                caption TEXT NOT NULL,
                image_data TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );
            """
        )
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(users)")
        }
        for column, definition in (
            ("bio", "TEXT NOT NULL DEFAULT ''"),
            ("interests", "TEXT NOT NULL DEFAULT ''"),
            ("fun_fact", "TEXT NOT NULL DEFAULT ''"),
            ("avatar_data", "TEXT"),
        ):
            if column not in columns:
                connection.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )


def email_is_valid(email):
    return (
        len(email) <= 254
        and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is not None
    )


def is_valid_image_data(data, max_bytes=MAX_AVATAR_BYTES):
    if data is None or data == "":
        return True
    if not isinstance(data, str) or len(data) > max_bytes * 2:
        return False

    try:
        header, encoded = data.split(",", 1)
        mime_type = header.removeprefix("data:").removesuffix(";base64")
        image = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        return False

    if len(image) > max_bytes:
        return False
    if mime_type == "image/png":
        return image.startswith(b"\x89PNG\r\n\x1a\n")
    if mime_type == "image/jpeg":
        return image.startswith(b"\xff\xd8\xff")
    if mime_type == "image/webp":
        return len(image) >= 12 and image[:4] == b"RIFF" and image[8:12] == b"WEBP"
    return False


def current_daily_question():
    today = datetime.now(timezone.utc).date()
    return today.isoformat(), DAILY_QUESTIONS[today.toordinal() % len(DAILY_QUESTIONS)]


def get_daily_answer_feed(answer_date, exclude_user_id):
    with database_connection() as connection:
        rows = connection.execute(
            """
            SELECT users.name, daily_answers.answer
            FROM daily_answers
            JOIN users ON users.id = daily_answers.user_id
            WHERE daily_answers.answer_date = ? AND daily_answers.user_id != ?
            ORDER BY daily_answers.created_at DESC
            LIMIT 100
            """,
            (answer_date, exclude_user_id),
        ).fetchall()
    return [{"name": row["name"], "answer": row["answer"]} for row in rows]


def get_daily_question_payload(user_id):
    answer_date, question = current_daily_question()
    with database_connection() as connection:
        row = connection.execute(
            """
            SELECT answer FROM daily_answers
            WHERE user_id = ? AND answer_date = ?
            """,
            (user_id, answer_date),
        ).fetchone()
    answered = row is not None
    return {
        "date": answer_date,
        "question": question,
        "my_answer": row["answer"] if answered else None,
        "answers": get_daily_answer_feed(answer_date, user_id) if answered else [],
    }


def get_moments_payload(user_id):
    with database_connection() as connection:
        rows = connection.execute(
            """
            SELECT moments.id, users.name, moments.caption, moments.image_data,
                   moments.created_at, moments.user_id = ? AS is_mine
            FROM moments
            JOIN users ON users.id = moments.user_id
            WHERE moments.user_id = ? OR moments.id IN (
                SELECT id FROM moments
                ORDER BY created_at DESC, id DESC
                LIMIT 24
            )
            ORDER BY moments.created_at DESC, moments.id DESC
            """,
            (user_id, user_id),
        ).fetchall()
        own_count = connection.execute(
            "SELECT COUNT(*) FROM moments WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    return {
        "moments": [
            {
                "id": row["id"],
                "name": row["name"],
                "caption": row["caption"],
                "image": row["image_data"],
                "created_at": row["created_at"],
                "is_mine": bool(row["is_mine"]),
            }
            for row in rows
        ],
        "own_count": own_count,
        "max_count": MAX_MOMENTS_PER_USER,
    }


class AuthHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        self._private_response = False
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com "
            "https://fonts.googleapis.com; "
            "font-src 'self' https://cdnjs.cloudflare.com "
            "https://fonts.gstatic.com; img-src 'self' data:; "
            "script-src 'self'; connect-src 'self'; base-uri 'self'; "
            "form-action 'self' https:; frame-ancestors 'none'",
        )
        if self._private_response:
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, status, payload, headers=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if headers:
            for name, value in headers:
                self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def session_cookie(self, token, max_age):
        secure = "; Secure" if COOKIE_SECURE else ""
        return (
            f"session={token}; HttpOnly; SameSite=Lax; Path=/; "
            f"Max-Age={max_age}{secure}"
        )

    def get_current_user(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None

        morsel = cookie.get("session")
        if morsel is None:
            return None

        token_hash = hashlib.sha256(morsel.value.encode("ascii", "ignore")).hexdigest()
        now = int(time.time())
        with database_connection() as connection:
            row = connection.execute(
                """
                SELECT users.id, users.name, users.email, users.bio,
                       users.interests, users.fun_fact, users.avatar_data,
                       sessions.expires_at
                FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE sessions.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            if row["expires_at"] <= now:
                connection.execute(
                    "DELETE FROM sessions WHERE token_hash = ?", (token_hash,)
                )
                return None
        return {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "bio": row["bio"],
            "interests": row["interests"],
            "fun_fact": row["fun_fact"],
            "avatar": row["avatar_data"],
        }

    def read_json_body(self, max_bytes=16_384):
        content_type = self.headers.get("Content-Type", "")
        if not content_type.lower().startswith("application/json"):
            return None

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if content_length <= 0 or content_length > max_bytes:
            return None

        try:
            data = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            return self.send_json(HTTPStatus.OK, {"ok": True})

        if path == "/":
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", "/regesteratsiya/index.html")
            self.end_headers()
            return

        if path == "/list_profiles.html":
            if self.get_current_user() is None:
                self.send_response(HTTPStatus.SEE_OTHER)
                self.send_header("Location", "/regesteratsiya/index.html")
                self.end_headers()
                return
            self._private_response = True
            return super().do_GET()

        if path == "/api/me":
            user = self.get_current_user()
            if user is None:
                return self.send_json(
                    HTTPStatus.UNAUTHORIZED, {"error": "Войдите в аккаунт."}
                )
            return self.send_json(HTTPStatus.OK, {"user": user})

        if path in ("/api/daily-question", "/api/moments"):
            user = self.get_current_user()
            if user is None:
                return self.send_json(
                    HTTPStatus.UNAUTHORIZED, {"error": "Войдите в аккаунт."}
                )
            if path == "/api/daily-question":
                return self.send_json(
                    HTTPStatus.OK, get_daily_question_payload(user["id"])
                )
            return self.send_json(HTTPStatus.OK, get_moments_payload(user["id"]))

        if path in (
            "/regesteratsiya/index.html",
            "/regesteratsiya/style.css",
            "/regesteratsiya/script.js",
            "/list_profiles.css",
            "/list_profiles.js",
        ):
            return super().do_GET()
        return self.send_json(HTTPStatus.NOT_FOUND, {"error": "Страница не найдена."})

    def do_HEAD(self):
        path = urlsplit(self.path).path
        if path == "/list_profiles.html":
            if self.get_current_user() is None:
                self.send_error(HTTPStatus.UNAUTHORIZED)
                return
            self._private_response = True
            return super().do_HEAD()
        if path in (
            "/regesteratsiya/index.html",
            "/regesteratsiya/style.css",
            "/regesteratsiya/script.js",
            "/list_profiles.css",
            "/list_profiles.js",
        ):
            return super().do_HEAD()
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in (
            "/api/register",
            "/api/login",
            "/api/logout",
            "/api/profile",
            "/api/daily-answer",
            "/api/moments",
            "/api/moments/delete",
        ):
            return self.send_json(HTTPStatus.NOT_FOUND, {"error": "Маршрут не найден."})

        if path == "/api/logout":
            user = self.get_current_user()
            if user is not None:
                cookie = SimpleCookie()
                cookie.load(self.headers.get("Cookie", ""))
                token = cookie["session"].value
                token_hash = hashlib.sha256(token.encode("ascii", "ignore")).hexdigest()
                with database_connection() as connection:
                    connection.execute(
                        "DELETE FROM sessions WHERE token_hash = ?", (token_hash,)
                    )
            return self.send_json(
                HTTPStatus.OK,
                {"ok": True},
                [("Set-Cookie", self.session_cookie("", 0))],
            )

        if path in ("/api/daily-answer", "/api/moments", "/api/moments/delete"):
            user = self.get_current_user()
            if user is None:
                return self.send_json(
                    HTTPStatus.UNAUTHORIZED, {"error": "Войдите в аккаунт."}
                )

            body_limit = (
                MAX_MOMENT_BODY_BYTES if path == "/api/moments" else 16_384
            )
            data = self.read_json_body(body_limit)
            if data is None:
                return self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "Некорректный запрос."}
                )

            if path == "/api/daily-answer":
                answer = data.get("answer")
                if not isinstance(answer, str) or not answer.strip():
                    return self.send_json(
                        HTTPStatus.BAD_REQUEST, {"error": "Напиши ответ перед отправкой."}
                    )
                answer = answer.strip()
                if len(answer) > 200:
                    return self.send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Ответ не должен быть длиннее 200 символов."},
                    )

                answer_date, question = current_daily_question()
                try:
                    with database_connection() as connection:
                        connection.execute(
                            """
                            INSERT INTO daily_answers
                                (user_id, answer_date, answer, created_at)
                            VALUES (?, ?, ?, ?)
                            """,
                            (user["id"], answer_date, answer, int(time.time())),
                        )
                except sqlite3.IntegrityError:
                    return self.send_json(
                        HTTPStatus.CONFLICT,
                        {"error": "Ты уже ответил на вопрос дня."},
                    )

                return self.send_json(
                    HTTPStatus.OK,
                    {
                        "date": answer_date,
                        "question": question,
                        "my_answer": answer,
                        "answers": get_daily_answer_feed(answer_date, user["id"]),
                    },
                )

            if path == "/api/moments/delete":
                moment_id = data.get("id")
                if type(moment_id) is not int or moment_id <= 0:
                    return self.send_json(
                        HTTPStatus.BAD_REQUEST, {"error": "Некорректный момент."}
                    )
                with database_connection() as connection:
                    cursor = connection.execute(
                        "DELETE FROM moments WHERE id = ? AND user_id = ?",
                        (moment_id, user["id"]),
                    )
                if cursor.rowcount == 0:
                    return self.send_json(
                        HTTPStatus.NOT_FOUND,
                        {"error": "Момент не найден или уже удалён."},
                    )
                return self.send_json(
                    HTTPStatus.OK, get_moments_payload(user["id"])
                )

            caption = data.get("caption")
            image_data = data.get("image")
            if not isinstance(caption, str) or not isinstance(image_data, str) or not image_data:
                return self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Добавь фото и короткую подпись."},
                )
            caption = caption.strip()
            if not caption or len(caption) > 120:
                return self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Подпись должна содержать от 1 до 120 символов."},
                )
            if not is_valid_image_data(image_data, MAX_MOMENT_IMAGE_BYTES):
                return self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Фото должно быть PNG, JPEG или WebP до 500 КБ."},
                )

            with database_connection() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO moments (user_id, caption, image_data, created_at)
                    SELECT ?, ?, ?, ?
                    WHERE (
                        SELECT COUNT(*) FROM moments WHERE user_id = ?
                    ) < ?
                    """,
                    (
                        user["id"],
                        caption,
                        image_data,
                        int(time.time()),
                        user["id"],
                        MAX_MOMENTS_PER_USER,
                    ),
                )
            if cursor.rowcount == 0:
                return self.send_json(
                    HTTPStatus.CONFLICT,
                    {"error": "На доске может быть не больше пяти моментов."},
                )
            return self.send_json(
                HTTPStatus.CREATED, get_moments_payload(user["id"])
            )

        if path == "/api/profile":
            user = self.get_current_user()
            if user is None:
                return self.send_json(
                    HTTPStatus.UNAUTHORIZED, {"error": "Войдите в аккаунт."}
                )

            data = self.read_json_body(MAX_PROFILE_BODY_BYTES)
            if data is None:
                return self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "Некорректный запрос."}
                )
            name = data.get("name")
            bio = data.get("bio")
            interests = data.get("interests")
            fun_fact = data.get("fun_fact")
            avatar_data = data.get("avatar")
            if not all(
                isinstance(value, str)
                for value in (name, bio, interests, fun_fact)
            ):
                return self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "Проверьте поля профиля."}
                )

            name = name.strip()
            bio = bio.strip()
            interests = interests.strip()
            fun_fact = fun_fact.strip()
            if not name or len(name) > 80:
                return self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Имя должно содержать от 1 до 80 символов."},
                )
            if len(bio) > 500 or len(interests) > 180 or len(fun_fact) > 180:
                return self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Описание, интересы или факт слишком длинные."},
                )
            if not is_valid_image_data(avatar_data):
                return self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Загрузите изображение PNG, JPEG или WebP до 1 МБ."},
                )

            with database_connection() as connection:
                connection.execute(
                    """
                    UPDATE users
                    SET name = ?, bio = ?, interests = ?, fun_fact = ?, avatar_data = ?
                    WHERE id = ?
                    """,
                    (name, bio, interests, fun_fact, avatar_data or None, user["id"]),
                )
                updated_user = connection.execute(
                    """
                    SELECT id, name, email, bio, interests, fun_fact, avatar_data
                    FROM users WHERE id = ?
                    """,
                    (user["id"],),
                ).fetchone()
            return self.send_json(
                HTTPStatus.OK,
                {
                    "user": {
                        "id": updated_user["id"],
                        "name": updated_user["name"],
                        "email": updated_user["email"],
                        "bio": updated_user["bio"],
                        "interests": updated_user["interests"],
                        "fun_fact": updated_user["fun_fact"],
                        "avatar": updated_user["avatar_data"],
                    }
                },
            )

        data = self.read_json_body()
        if data is None:
            return self.send_json(
                HTTPStatus.BAD_REQUEST, {"error": "Некорректный запрос."}
            )

        if path == "/api/register":
            name = data.get("name")
            email = data.get("email")
            password = data.get("password")
            if not all(isinstance(value, str) for value in (name, email, password)):
                return self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "Заполните все поля."}
                )

            name = name.strip()
            email = email.strip().lower()
            if not name or len(name) > 80:
                return self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Имя должно содержать от 1 до 80 символов."},
                )
            if not email_is_valid(email):
                return self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "Введите корректный email."}
                )
            if not 8 <= len(password) <= 128:
                return self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Пароль должен содержать от 8 до 128 символов."},
                )

            salt = secrets.token_bytes(16)
            password_hash = hash_password(password, salt)
            try:
                with database_connection() as connection:
                    cursor = connection.execute(
                        """
                        INSERT INTO users (name, email, password_salt, password_hash, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (name, email, salt, password_hash, int(time.time())),
                    )
                    user_id = cursor.lastrowid
            except sqlite3.IntegrityError:
                return self.send_json(
                    HTTPStatus.CONFLICT,
                    {"error": "Аккаунт с таким email уже существует."},
                )
        else:
            email = data.get("email")
            password = data.get("password")
            if not isinstance(email, str) or not isinstance(password, str):
                return self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "Введите email и пароль."}
                )

            email = email.strip().lower()
            with database_connection() as connection:
                row = connection.execute(
                    """
                    SELECT id, password_salt, password_hash
                    FROM users WHERE email = ?
                    """,
                    (email,),
                ).fetchone()
            salt = row["password_salt"] if row else DUMMY_SALT
            if len(password) > 128:
                return self.send_json(
                    HTTPStatus.UNAUTHORIZED,
                    {"error": "Неверный email или пароль."},
                )
            expected_hash = row["password_hash"] if row else bytes(32)
            supplied_hash = hash_password(password, salt)
            if row is None or not hmac.compare_digest(supplied_hash, expected_hash):
                return self.send_json(
                    HTTPStatus.UNAUTHORIZED,
                    {"error": "Неверный email или пароль."},
                )
            user_id = row["id"]

        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        expires_at = int(time.time()) + SESSION_LIFETIME
        with database_connection() as connection:
            connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (int(time.time()),))
            connection.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (token_hash, user_id, expires_at),
            )
            user = connection.execute(
                "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
            ).fetchone()

        return self.send_json(
            HTTPStatus.OK,
            {"user": {"id": user["id"], "name": user["name"], "email": user["email"]}},
            [("Set-Cookie", self.session_cookie(token, SESSION_LIFETIME))],
        )


def main():
    initialize_database()
    server = ThreadingHTTPServer((HOST, PORT), AuthHandler)
    print(f"Сервер запущен на {HOST}:{PORT}")
    if HOST == "127.0.0.1":
        print(f"Откройте в браузере: http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
