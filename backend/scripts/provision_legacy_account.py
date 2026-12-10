"""Set an initial password for a reviewed legacy user on an approved database."""

import argparse
from getpass import getpass

from argon2 import PasswordHasher
from sqlalchemy import select

from app.database import SessionLocal
from app.models import User


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", type=int, required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    password = getpass("New password: ")
    if not 12 <= len(password) <= 128:
        parser.error("Password must contain 12 to 128 characters.")
    if getpass("Confirm new password: ") != password:
        parser.error("Passwords did not match.")

    password_hash = PasswordHasher().hash(password)
    with SessionLocal.begin() as session:
        user = session.scalar(select(User).where(User.id == args.user_id).with_for_update())
        if user is None or user.email != args.email.strip():
            raise SystemExit("The review ID and email do not identify the same account.")
        if user.disabled or user.password_hash is not None:
            raise SystemExit("This command only enables an initial password for a legacy account.")
        user.password_hash = password_hash
    print("Legacy account credentials enabled.")


if __name__ == "__main__":
    main()
