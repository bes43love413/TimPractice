"""Snapshot a demo SQLite database, with a non-overwriting restore."""
import argparse
from pathlib import Path
import sqlite3


def check(db):
    result = db.execute("PRAGMA integrity_check").fetchall()
    if result != [("ok",)]:
        raise RuntimeError(f"SQLite integrity check failed: {result!r}")


def snapshot(source, target):
    source, target = source.resolve(strict=True), target.absolute()
    if not source.is_file():
        raise ValueError("Source database must be a regular file.")
    if source == target or target.exists() or target.is_symlink():
        raise FileExistsError("Refusing to overwrite an existing destination.")
    if any(Path(str(target) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise FileExistsError("A destination SQLite sidecar already exists.")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Reserve the destination atomically; only remove files created by us.
    with target.open("xb"):
        pass
    try:
        with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as db_in:
            with sqlite3.connect(target) as db_out:
                check(db_in)
                db_in.backup(db_out)
                check(db_out)
        # Explicit close is needed on Windows; context managers commit but
        # don't close. No database is modified in the source.
        db_in.close()
        db_out.close()
    except Exception:
        if "db_in" in locals():
            db_in.close()
        if "db_out" in locals():
            db_out.close()
        target.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_subparsers(dest="action", required=True)
    backup = action.add_parser("backup")
    backup.add_argument("--data-dir", type=Path, required=True)
    backup.add_argument("--output", type=Path, required=True)
    restore = action.add_parser("restore")
    restore.add_argument("--input", type=Path, required=True)
    restore.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    demo = args.data_dir / "demo.sqlite3"
    if args.action == "backup":
        snapshot(demo, args.output)
    else:
        snapshot(args.input, demo)
    print("OK: SQLite snapshot verified.")


if __name__ == "__main__":
    main()
