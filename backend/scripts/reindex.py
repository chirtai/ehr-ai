import sys

from app.db import models as m
from app.db.session import SessionLocal
from app.services import vector


def run(rebuild: bool = False) -> int:
    """Index every signed note whose indexed_at is empty. --rebuild drops the collection first
    (needed after changing the embedding model). Returns the number of failures."""
    db = SessionLocal()
    try:
        if rebuild:
            client = vector.get_client()
            if client.collection_exists(vector.collection()):
                client.delete_collection(vector.collection())
            db.query(m.SoapNote).update({m.SoapNote.indexed_at: None})
            db.commit()
        pending = [r.encounter_id for r in db.query(m.SoapNote).filter(
            m.SoapNote.verified_at.isnot(None), m.SoapNote.indexed_at.is_(None)).all()]
        ok = failed = 0
        for eid in pending:
            try:
                vector.index_one(db, eid)
                ok += 1
            except Exception as e:
                db.rollback()
                failed += 1
                print(f"  FAILED {eid}: {e}")
        print(f"indexed {ok}, failed {failed}, collection '{vector.collection()}'")
        return failed
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(1 if run("--rebuild" in sys.argv) else 0)
