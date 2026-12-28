"""Account persistence and password verification for the VoiceLink relay."""

import hashlib
import hmac
import json
import os
import re
import secrets


ADMIN_ID = "admin"
PASSWORD_ITERATIONS = 600_000
MIN_NEW_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 128
MAX_ACCOUNTS = 50
USERNAME_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{2,31}")


class APIError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


def write_private(path, value):
    temp = path.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(value)
    os.replace(temp, path)


def username_key(username):
    if isinstance(username, str) and USERNAME_PATTERN.fullmatch(username.strip()):
        return username.strip().lower()
    return None


def password_bytes(password, minimum=1):
    if isinstance(password, str) and minimum <= len(password) <= MAX_PASSWORD_LENGTH:
        try:
            return password.encode("utf-8")
        except UnicodeEncodeError:
            pass
    return None


def password_hash(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password, salt, PASSWORD_ITERATIONS)
    return {"salt": salt.hex(), "digest": digest.hex(), "iterations": PASSWORD_ITERATIONS}


def verify_password(password, stored):
    digest = hashlib.pbkdf2_hmac("sha256", password, bytes.fromhex(stored["salt"]), stored["iterations"])
    return hmac.compare_digest(digest, bytes.fromhex(stored["digest"]))


class Accounts:
    def __init__(self, directory, configured_setup_code=""):
        self.path = directory / "accounts.json"
        self.setup_path = directory / "setup-code"
        self.legacy_path = directory / "admin-secret"
        self.legacy_password = None
        self.setup_code = None
        self.dummy_hash = password_hash(secrets.token_bytes(32))

        if self.path.exists():
            data = json.loads(self.path.read_text())
            self.users = data["users"]
            self.registration_open = data["registration_open"]
            if not any(user["id"] == ADMIN_ID for user in self.users.values()):
                raise RuntimeError("accounts.json is missing its administrator")
            self.clear_bootstrap()
            return

        self.users = {}
        self.registration_open = False
        if self.legacy_path.exists():
            self.legacy_password = password_bytes(self.legacy_path.read_text().strip())
        if configured_setup_code and not 16 <= len(configured_setup_code.strip()) <= 128:
            raise RuntimeError("VOICELINK_SETUP_CODE must contain 16–128 characters")
        old_code = self.setup_path.read_text().strip() if self.setup_path.exists() else ""
        code = configured_setup_code.strip() or old_code or secrets.token_urlsafe(24)
        if old_code != code:
            write_private(self.setup_path, code + "\n")
        self.setup_code = code.encode("utf-8")

    def clear_bootstrap(self):
        self.setup_code = None
        self.legacy_password = None
        self.setup_path.unlink(missing_ok=True)
        self.legacy_path.unlink(missing_ok=True)

    def options(self):
        return {
            "setup_required": not self.users,
            "legacy_login": self.legacy_password is not None,
            "registration_open": self.registration_open,
        }

    @staticmethod
    def public_user(user):
        return {"username": user["username"], "admin": user["id"] == ADMIN_ID}

    def save(self, users, registration_open):
        data = {"users": users, "registration_open": registration_open}
        write_private(self.path, json.dumps(data, ensure_ascii=False, indent=2))
        self.users = users
        self.registration_open = registration_open

    def create(self, username, password, admin=False, legacy=False):
        key = username_key(username)
        if key is None:
            raise APIError(400, "用户名需为 3–32 位字母、数字、点、下划线或连字符，并以字母或数字开头")
        if key in self.users or (key == ADMIN_ID and not admin):
            raise APIError(409, "该用户名不可用")
        value = password_bytes(password, minimum=1 if legacy else MIN_NEW_PASSWORD_LENGTH)
        if value is None:
            raise APIError(400, f"密码需要 {MIN_NEW_PASSWORD_LENGTH}–{MAX_PASSWORD_LENGTH} 个字符")
        if len(self.users) >= MAX_ACCOUNTS:
            raise APIError(409, "用户数量已达上限")
        user = {"id": ADMIN_ID if admin else secrets.token_hex(12), "username": key, "password": password_hash(value)}
        self.save({**self.users, key: user}, self.registration_open)
        if admin:
            self.clear_bootstrap()
        return user

    def setup(self, body):
        if self.users:
            raise APIError(409, "管理员账号已创建")
        code = password_bytes(body.get("code"))
        if code is None or not hmac.compare_digest(code, self.setup_code):
            raise APIError(403, "初始化码无效")
        return self.create(body.get("username"), body.get("password"), admin=True)

    def login(self, username, password):
        key = username_key(username)
        value = password_bytes(password)
        if value is None:
            raise APIError(401, "用户名或密码不正确")
        if self.legacy_password and key == ADMIN_ID and hmac.compare_digest(value, self.legacy_password):
            return self.create(ADMIN_ID, password, admin=True, legacy=True)
        user = self.users.get(key)
        stored = user["password"] if user else self.dummy_hash
        if not verify_password(value, stored) or user is None:
            raise APIError(401, "用户名或密码不正确")
        return user

    def change_password(self, user, password):
        value = password_bytes(password, minimum=MIN_NEW_PASSWORD_LENGTH)
        if value is None:
            raise APIError(400, f"新密码需要 {MIN_NEW_PASSWORD_LENGTH}–{MAX_PASSWORD_LENGTH} 个字符")
        key = user["username"]
        self.save({**self.users, key: {**user, "password": password_hash(value)}}, self.registration_open)
