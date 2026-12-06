"""Management commands:  python -m app.cli seed | create-admin EMAIL | generate-pdfs"""
import getpass
import sys
from sqlalchemy import select
from .db import session_factory
from .models import User, Topic
from .security import hash_password, validate_password, normalize_email


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    db = session_factory()()
    if cmd == "seed":
        from .seed.loader import seed_all
        print(seed_all(db))
    elif cmd == "create-admin":
        email = argv[2].lower()
        if db.scalar(select(User).where(User.email == email)):
            sys.exit("User already exists")
        pw = getpass.getpass("Password: ")
        validate_password(pw)
        db.add(User(email=email, normalized_email=normalize_email(email), password_hash=hash_password(pw), full_name=argv[3] if len(argv) > 3 else "Administrator",
                    role="admin", email_verified=True))
        db.commit()
        print("Administrator created")
    elif cmd == "generate-pdfs":
        from .routers.admin import generate_topic_pdf
        n = 0
        for t in db.scalars(select(Topic).where(Topic.content_level != "outline")):
            generate_topic_pdf(db, t, None)
            n += 1
        print(f"Generated {n} PDFs")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
