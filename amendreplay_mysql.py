"""Copy AmendReplay's local SQLite predictions into MySQL 8.

Run from the AmendReplay project folder with Python 3.12.
Requires mysql-connector-python for the MySQL step.
Only the review queue and prediction history are provisioned.
Model labels are for analysis and never authorize transactions.
"""
import argparse
import re
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from getpass import getpass
from pathlib import Path

DATABASE = "amendreplay_db"
COLUMNS = ("batch, row_num, locale, phrase, expected, baseline, "
           "svm_extended, guarded, created_at")
TABLE_SQL = """
CREATE TABLE IF NOT EXISTS prediction_history (
    batch CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    row_num INT UNSIGNED NOT NULL,
    locale VARCHAR(64) NOT NULL,
    phrase TEXT NOT NULL,
    expected VARCHAR(32) NOT NULL,
    baseline VARCHAR(32) NOT NULL,
    svm_extended VARCHAR(32) NOT NULL,
    guarded VARCHAR(32) NOT NULL,
    created_at DATETIME NOT NULL COMMENT 'Original SQLite time in UTC',
    PRIMARY KEY (batch, row_num),
    INDEX ix_guarded (guarded, batch, row_num)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_bin
"""
VIEW_SQL = f"""
CREATE SQL SECURITY INVOKER VIEW review_queue AS
SELECT {COLUMNS} FROM prediction_history WHERE guarded = 'review'
"""
INSERT_SQL = (f"INSERT INTO prediction_history ({COLUMNS}) "
              "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)")


def read_source(path):
    """Read a consistent snapshot without creating or updating a SQLite file."""
    if not path.is_file():
        raise ValueError("Open the AmendReplay folder containing data/amendreplay.db.")
    batches = defaultdict(list)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        query = f"SELECT {COLUMNS} FROM prediction_history ORDER BY batch, row_num"
        for row in db.execute(query):
            batch, number, *fields, stamp = row
            if not isinstance(batch, str) or not re.fullmatch("[a-f0-9]{64}", batch):
                raise ValueError("Invalid SQLite batch ID.")
            if not isinstance(number, int) or not 1 <= number <= 4294967295:
                raise ValueError("Invalid row number.")
            if not all(isinstance(s, str) and s.strip() for s in fields):
                raise ValueError(f"Missing data at row {number}.")
            if (len(fields[0]) > 64 or len(fields[1].encode("utf-8")) > 65535
                    or any(len(label) > 32 for label in fields[2:])):
                raise ValueError(f"Text exceeds column size at row {number}.")
            if not isinstance(stamp, str):
                raise ValueError(f"Missing timestamp at row {number}.")
            created = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S")
            batches[batch].append((*row[:-1], created))
    if not batches:
        raise ValueError("No SQLite predictions found. Run data_pipeline.py first.")
    return batches


def prepare(cur):
    """DDL commits separately in MySQL. Do not replace existing tables or views."""
    cur.execute(TABLE_SQL)
    cur.execute("""SELECT TABLE_NAME, TABLE_TYPE, ENGINE FROM information_schema.TABLES
                   WHERE TABLE_SCHEMA=DATABASE()
                     AND TABLE_NAME IN ('prediction_history', 'review_queue')""")
    objects = {name: (kind, engine) for name, kind, engine in cur.fetchall()}
    if objects.get("prediction_history") != ("BASE TABLE", "InnoDB"):
        raise ValueError("Expected an InnoDB prediction_history table.")
    cur.execute("""SELECT COLUMN_NAME FROM information_schema.STATISTICS
                   WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='prediction_history'
                     AND INDEX_NAME='PRIMARY' ORDER BY SEQ_IN_INDEX""")
    if [item[0] for item in cur.fetchall()] != ["batch", "row_num"]:
        raise ValueError("Existing table has a different primary key.")
    if "review_queue" not in objects:
        cur.execute(VIEW_SQL)
    elif objects["review_queue"][0] != "VIEW":
        raise ValueError("review_queue already exists as a table. Stopped safely.")


def history(cur, batch):
    cur.execute(f"SELECT {COLUMNS} FROM prediction_history "
                "WHERE batch=%s ORDER BY row_num", (batch,))
    return cur.fetchall()


def transfer(db, batches):
    """Insert missing rows only. Verify every field and queue row before commit."""
    added = 0
    verified = []
    reviews = 0
    try:
        with db.cursor() as cur:
            for batch, source in batches.items():
                existing = {r[1]: r for r in history(cur, batch)}
                missing = []
                for row in source:
                    number = row[1]
                    if number not in existing:
                        missing.append(row)
                    elif row != existing[number]:
                        raise ValueError(f"Existing row differs at {batch[:8]}/{number}. "
                                         "No rows overwritten.")
                if missing:
                    cur.executemany(INSERT_SQL, missing)
                    added += len(missing)
                copied = history(cur, batch)
                if copied != source:
                    raise ValueError(f"History mismatch for batch {batch[:8]}.")
                cur.execute(f"SELECT {COLUMNS} FROM review_queue "
                            "WHERE batch=%s ORDER BY row_num", (batch,))
                queue = cur.fetchall()
                if queue != [r for r in source if r[7] == "review"]:
                    raise ValueError(f"Review queue mismatch for batch {batch[:8]}.")
                verified.extend(copied)
                reviews += len(queue)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return added, verified, reviews


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default="root", help="Local MySQL setup user")
    parser.add_argument("--check-only", action="store_true", help="Read SQLite only")
    args = parser.parse_args()
    path = Path("data/amendreplay.db")
    batches = read_source(path)
    print("SQLite rows:", sum(map(len, batches.values())))
    if args.check_only:
        return
    try:
        import mysql.connector as connector
    except ImportError:
        raise SystemExit("Run python -m pip install mysql-connector-python")
    if not sys.stdin.isatty():
        raise SystemExit("Run directly in a terminal so password input stays hidden.")
    try:
        with closing(connector.connect(
            host="127.0.0.1", port=3306, database=DATABASE, user=args.user,
            password=getpass("MySQL password (hidden): "), charset="utf8mb4",
            connection_timeout=10, autocommit=False,
        )) as db:
            with db.cursor() as cur:
                cur.execute("SELECT DATABASE(), VERSION()")
                name, version = cur.fetchone()
                if name != DATABASE:
                    raise ValueError("Unexpected target database.")
                print("Connected:", name, version)
                prepare(cur)
            db.commit()
            added, rows, reviews = transfer(db, batches)
    except connector.Error as exc:
        if exc.errno == 1045:
            raise SystemExit("MySQL 1045: login rejected. Check your local account and password.")
        if exc.errno == 1049:
            raise SystemExit("MySQL 1049: create amendreplay_db in Workbench first.")
        raise SystemExit(f"MySQL error {exc.errno}: {exc.msg}")
    print("New rows:", added)
    print("Verified rows:", len(rows))
    print("Locales:", len({r[2] for r in rows}))
    print("For review:", reviews)
    print("False confirmations:", sum(r[7] == "confirm" and r[4] != "confirm" for r in rows))
    print("MIGRATION VERIFIED")


if __name__ == "__main__":
    try:
        main()
    except (sqlite3.Error, ValueError, OSError) as exc:
        raise SystemExit(f"Stopped: {exc}")
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Cancelled.")
