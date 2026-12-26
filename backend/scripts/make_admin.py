"""Give (or take away) moderator rights:  venv/bin/python -m scripts.make_admin you@example.com [--remove]"""
import sys

from app.database import SessionLocal
from app.models.user import User


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("usage: python -m scripts.make_admin EMAIL [--remove]")
    email, remove = sys.argv[1].strip().lower(), "--remove" in sys.argv
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            sys.exit("no account with that email")
        user.is_admin = not remove
        db.commit()
        print("{} is {} a moderator".format(email, "no longer" if remove else "now"))
    finally:
        db.close()


if __name__ == "__main__":
    main()
