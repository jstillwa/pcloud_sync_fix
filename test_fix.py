"""Self-check: fix_sync must requeue the stuck task AND keep dependents attached.

Run: python3 test_fix.py
"""
import os
import sqlite3
import tempfile

from fix_pcloud_sync import fix_sync, pcloud_running


def test_fix_moves_task_and_dependents():
    with tempfile.TemporaryDirectory() as d:
        db = os.path.join(d, "data.db")
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE fstask (id INTEGER PRIMARY KEY, type INTEGER, status INTEGER,
                                 folderid INTEGER, sfolderid INTEGER, fileid INTEGER,
                                 text1 TEXT, text2 TEXT, int1 INTEGER, int2 INTEGER);
            CREATE TABLE fstaskdepend (fstaskid INTEGER, dependfstaskid INTEGER,
                                       PRIMARY KEY (fstaskid, dependfstaskid)) WITHOUT ROWID;
            CREATE TABLE fstaskfileid (fstaskid INTEGER, fileid INTEGER,
                                       PRIMARY KEY (fstaskid, fileid)) WITHOUT ROWID;
            CREATE TABLE fstaskupload (fstaskid INTEGER, uploadid INTEGER,
                                       PRIMARY KEY (fstaskid, uploadid)) WITHOUT ROWID;
            """
        )
        # stuck folder task (id 5), a later ok task (id 9), an upload (id 7) depending on 5
        conn.executemany(
            "INSERT INTO fstask (id, type, status) VALUES (?, ?, ?)",
            [(5, 3, 2), (7, 5, 10), (9, 3, 2)],
        )
        conn.execute("INSERT INTO fstaskdepend VALUES (7, 5)")          # 7 depends on 5
        conn.execute("INSERT INTO fstaskdepend VALUES (5, 9)")          # 5 depends on 9
        conn.execute("INSERT INTO fstaskfileid VALUES (5, 42)")
        conn.execute("INSERT INTO fstaskupload VALUES (5, 77)")
        conn.commit()
        conn.close()

        rc = fix_sync(db)
        assert rc == 0, f"expected 0, got {rc}"
        assert os.path.exists(db + ".bak"), "backup not written"

        conn = sqlite3.connect(db)
        # id 5 moved to end (max was 9 -> new id 10), other tasks untouched
        assert conn.execute("SELECT id FROM fstask WHERE type=3 AND status=2 ORDER BY id"
                            ).fetchall() == [(9,), (10,)]
        # all dependents follow the moved task
        assert conn.execute("SELECT * FROM fstaskdepend ORDER BY 1,2"
                            ).fetchall() == [(7, 10), (10, 9)]
        assert conn.execute("SELECT * FROM fstaskfileid").fetchall() == [(10, 42)]
        assert conn.execute("SELECT * FROM fstaskupload").fetchall() == [(10, 77)]
        conn.close()

    print("all checks passed")


def test_no_stuck_tasks():
    with tempfile.TemporaryDirectory() as d:
        db = os.path.join(d, "data.db")
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE fstask (id INTEGER PRIMARY KEY, type INTEGER, status INTEGER);
            CREATE TABLE fstaskdepend (fstaskid INTEGER, dependfstaskid INTEGER,
                                       PRIMARY KEY (fstaskid, dependfstaskid)) WITHOUT ROWID;
            CREATE TABLE fstaskfileid (fstaskid INTEGER, fileid INTEGER,
                                       PRIMARY KEY (fstaskid, fileid)) WITHOUT ROWID;
            CREATE TABLE fstaskupload (fstaskid INTEGER, uploadid INTEGER,
                                       PRIMARY KEY (fstaskid, uploadid)) WITHOUT ROWID;
            """
        )
        conn.commit()
        conn.close()
        assert fix_sync(db) == 0

    print("no-task path ok")


def test_pcloud_running_check():
    # pgrep exists on this system; result just needs to be a bool either way
    assert isinstance(pcloud_running(), bool)

    print("running-check ok")


if __name__ == "__main__":
    test_fix_moves_task_and_dependents()
    test_no_stuck_tasks()
    test_pcloud_running_check()
