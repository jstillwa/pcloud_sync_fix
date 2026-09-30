import os
import shutil
import sqlite3
import subprocess
import sys

DB_PATHS = [
    os.path.join(os.path.expanduser("~"), ".pcloud", "data.db"),
    "data.db",
]


def fix_sync(db_path):
    """
    Fixes a stuck pCloud sync by moving the first problematic folder creation
    task to the end of the task queue.

    Returns 0 on success (including "nothing to do"), 1 on error.
    """
    conn = None
    try:
        shutil.copy2(db_path, db_path + ".bak")
        print(f"Backup written to {db_path}.bak")

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Find the ID of the first stuck folder creation task
        cursor.execute("SELECT MIN(id) FROM fstask WHERE type = 3 AND status = 2")
        result = cursor.fetchone()

        if not result or result[0] is None:
            print("No stuck folder creation tasks found.")
            return 0

        stuck_task_id = result[0]
        print(f"Found stuck task with ID: {stuck_task_id}")

        # Find the maximum ID in the fstask table
        cursor.execute("SELECT MAX(id) FROM fstask")
        max_id = cursor.fetchone()[0]
        new_task_id = max_id + 1
        print(f"Current maximum task ID is: {max_id}. New ID will be: {new_task_id}")

        # Move the stuck task to the end of the queue, keeping dependents
        # (fstaskdepend, fstaskfileid, fstaskupload) pointing at the same task
        print(f"Moving task {stuck_task_id} to the end of the queue (ID: {new_task_id})...")
        cursor.execute("UPDATE fstask SET id = ? WHERE id = ?", (new_task_id, stuck_task_id))
        cursor.execute(
            "UPDATE fstaskdepend SET fstaskid = ? WHERE fstaskid = ?",
            (new_task_id, stuck_task_id),
        )
        cursor.execute(
            "UPDATE fstaskdepend SET dependfstaskid = ? WHERE dependfstaskid = ?",
            (new_task_id, stuck_task_id),
        )
        cursor.execute(
            "UPDATE fstaskfileid SET fstaskid = ? WHERE fstaskid = ?",
            (new_task_id, stuck_task_id),
        )
        cursor.execute(
            "UPDATE fstaskupload SET fstaskid = ? WHERE fstaskid = ?",
            (new_task_id, stuck_task_id),
        )
        conn.commit()

        print("Task moved successfully.")
        return 0

    except sqlite3.Error as e:
        print(f"Database error: {e}", file=sys.stderr)
        return 1
    finally:
        if conn:
            conn.close()


def pcloud_running():
    """True if the pCloud desktop client is currently running."""
    try:
        out = subprocess.run(
            ["pgrep", "-x", "pCloud"], capture_output=True, text=True
        ).stdout
    except FileNotFoundError:
        return False  # Linux-style pgrep absent (e.g. macOS default PATH); skip check
    return bool(out.strip())


def main():
    if pcloud_running():
        print(
            "pCloud is running. Quit it first (menu bar icon -> Quit), "
            "then re-run.",
            file=sys.stderr,
        )
        return 1

    db_path = next((p for p in DB_PATHS if os.path.exists(p)), None)
    if not db_path:
        print(f"pCloud database not found (tried: {', '.join(DB_PATHS)})", file=sys.stderr)
        return 1

    print(f"Using pCloud database at: {db_path}")
    return fix_sync(db_path)


if __name__ == "__main__":
    sys.exit(main())
