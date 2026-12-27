import csv, hashlib, io, sqlite3
from pathlib import Path

root = Path(__file__).resolve().parent
source = root / "output/ml/guarded_challenge.csv"

if not source.is_file():
    raise SystemExit("Run python safety_guard.py first.")

raw = source.read_bytes()
batch = hashlib.sha256(raw).hexdigest()

rows = list(csv.DictReader(
    io.StringIO(raw.decode("utf-8-sig"))
))

fields = "locale phrase expected baseline svm_extended guarded".split()

if not rows or any(not r.get(k) for r in rows for k in fields):
    raise SystemExit("Missing data in guarded_challenge.csv")

db = sqlite3.connect(root / "data/amendreplay.db")

with db:
    db.execute("""
        CREATE TABLE IF NOT EXISTS prediction_history (
            batch TEXT,
            row_num INTEGER,
            locale TEXT,
            phrase TEXT,
            expected TEXT,
            baseline TEXT,
            svm_extended TEXT,
            guarded TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (batch, row_num)
        )
    """)

    db.executemany("""
        INSERT INTO prediction_history
        (batch,row_num,locale,phrase,expected,
         baseline,svm_extended,guarded)
        VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(batch,row_num) DO NOTHING
    """, [
        (batch, i, *(r[k] for k in fields))
        for i,r in enumerate(rows,1)
    ])

    db.execute("""
        CREATE VIEW IF NOT EXISTS review_queue AS
        SELECT * FROM prediction_history
        WHERE guarded='review'
    """)

print("New rows:", db.total_changes)

print("Batch rows:", db.execute(
    "SELECT count(*) FROM prediction_history WHERE batch=?",
    (batch,)
).fetchone()[0])

print("For review:", db.execute(
    "SELECT count(*) FROM review_queue WHERE batch=?",
    (batch,)
).fetchone()[0])

db.close()
