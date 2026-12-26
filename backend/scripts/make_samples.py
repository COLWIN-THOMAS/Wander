"""Copy existing trips into the landing page's sample trips. Costs nothing: no new plans are made.

    python -m scripts.make_samples <trip-id> [<trip-id> ...]
"""
import sys
import uuid

from app.database import SessionLocal
from app.models.trip import Trip
from app.services import samples


def main(ids):
    db = SessionLocal()
    try:
        for tid in ids:
            source = db.get(Trip, uuid.UUID(tid))
            if source is None:
                print("no trip", tid)
                continue
            copy = samples.copy_as_sample(db, source)
            print("{}: /t/{}".format(copy.destination, copy.share_token))
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main(sys.argv[1:])
