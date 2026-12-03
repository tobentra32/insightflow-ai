
import getpass
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url

# Load the backend environment explicitly.
BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

# This script is intentionally restricted to the confirmed
# InsightFlow development database.
EXPECTED_DEVELOPMENT_HOST = (
    "ep-nameless-lab-bemnovl9-pooler.c-9.us-east-2.aws.neon.tech"
)

database_url = os.getenv("DATABASE_URL")

if not database_url:
    raise SystemExit("DATABASE_URL is missing from backend/.env")

database_host = make_url(database_url).host

print("Database host:", database_host)

if database_host != EXPECTED_DEVELOPMENT_HOST:
    raise SystemExit(
        "STOP: This script is restricted to the confirmed "
        "InsightFlow development database."
    )

# Import the application database and security configuration
# only after loading the environment.
from app.database import SessionLocal
from app.core.security import hash_password, validate_password
from app.models import User
from app.schemas.auth import LoginRequest


def main() -> None:
    print("\nInsightFlow AI - Initial Administrator Setup")
    print("---------------------------------------------")

    name = input("Administrator full name: ").strip()
    email = input("Administrator email address: ").strip().lower()

    if not name or len(name) > 150:
        raise SystemExit("Name must contain between 1 and 150 characters.")

    try:
        validated = LoginRequest(
            email=email,
            password="bootstrap-validation",
        )
        email = str(validated.email)
    except Exception:
        raise SystemExit("Please enter a valid email address.")

    password = getpass.getpass("Initial administrator password: ")
    confirmation = getpass.getpass("Confirm password: ")

    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    try:
        validate_password(password)
    except ValueError as exc:
        raise SystemExit(str(exc))

    if password != password.strip():
        raise SystemExit(
            "Please avoid leading or trailing spaces in the password."
        )

    created_user_id = None

    # The transaction-level advisory lock prevents two bootstrap
    # processes from creating the first administrator simultaneously.
    with SessionLocal.begin() as db:
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": 726381904},
        )

        existing_users = db.scalar(
            select(func.count()).select_from(User)
        )

        if existing_users:
            raise SystemExit(
                "Setup refused: the database already contains "
                f"{existing_users} user account(s). "
                "Initial administrator setup is only permitted "
                "when the users table is empty."
            )

        administrator = User(
            name=name,
            email=email,
            password_hash=hash_password(password),
            role="admin",
            department_id=None,
            is_active=True,
            must_change_password=True,
        )

        db.add(administrator)
        db.flush()

        created_user_id = administrator.id

    print("\nAdministrator created successfully.")
    print("User ID:", created_user_id)
    print("Email:", email)
    print("Role: admin")
    print("Department: Not assigned")
    print("Must change password at first login: Yes")
    print("\nYou can now sign in to InsightFlow AI.")


if __name__ == "__main__":
    main()
