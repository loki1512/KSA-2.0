import os
import sqlite3
from getpass import getpass
from pathlib import Path
from types import SimpleNamespace

from flask import Flask
from flask_security import SQLAlchemyUserDatastore, Security, hash_password
from flask_security.utils import verify_and_update_password
from sqlalchemy.engine import make_url

from extensions import db
from models import Role, User


ROOT = Path(__file__).resolve().parent
ADMIN_EMAIL = "admin@ksa.com"


def load_local_env():
    env_path = ROOT / ".env"
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def local_database_path():
    sqlite_url = os.environ.get("SQLITE_DB_URL", "sqlite:///db.sqlite3")
    url = make_url(sqlite_url)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise RuntimeError("SQLITE_DB_URL must point to a local SQLite database file.")

    path = Path(url.database)
    if not path.is_absolute():
        path = ROOT / "instance" / path
    return path.resolve()


def hash_admin_password(password, salt):
    app = Flask("admin_password_reset")
    app.config.update(
        SQLALCHEMY_DATABASE_URI="sqlite://",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SECURITY_PASSWORD_HASH="bcrypt",
        SECURITY_PASSWORD_SALT=salt,
    )
    db.init_app(app)
    Security(app, SQLAlchemyUserDatastore(db, User, Role))

    with app.app_context():
        password_hash = hash_password(password)
        probe_user = SimpleNamespace(password=password_hash)
        if not verify_and_update_password(password, probe_user):
            raise RuntimeError("Generated password hash did not verify.")
    return password_hash


def main():
    load_local_env()
    database_path = local_database_path()
    if not database_path.is_file():
        raise FileNotFoundError(f"Local SQLite database not found: {database_path}")

    password = getpass("New admin password: ")
    confirmation = getpass("Confirm new admin password: ")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")
    if password != confirmation:
        raise ValueError("Passwords do not match.")

    password_hash = hash_admin_password(
        password,
        os.environ.get("SECURITY_PASSWORD_SALT", "dev-salt-change-me"),
    )

    connection = sqlite3.connect(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        admin = connection.execute(
            'SELECT id FROM "user" WHERE lower(email) = lower(?)',
            (ADMIN_EMAIL,),
        ).fetchone()
        if admin is None:
            raise LookupError(f"Admin account {ADMIN_EMAIL} was not found.")

        updated = connection.execute(
            'UPDATE "user" SET password = ? WHERE id = ?',
            (password_hash, admin[0]),
        ).rowcount
        if updated != 1:
            raise RuntimeError("Expected exactly one admin account to update.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    print(f"Password reset successfully for {ADMIN_EMAIL}.")
    print(f"Database: {database_path}")


if __name__ == "__main__":
    main()
