"""backup_db: ishlab turgan bazadan izchil nusxa, eski nusxalar --keep bo'yicha o'chiriladi."""
import sqlite3

from django.core.management import call_command


def test_backup_db_copies_and_rotates(tmp_path):
    src = tmp_path / "db.sqlite3"
    with sqlite3.connect(src) as c:
        c.execute("create table t (x int)")
        c.execute("insert into t values (42)")
    folder = tmp_path / "backups"
    folder.mkdir()
    for i in range(3):
        (folder / f"db_2000010{i}_000000.sqlite3").write_bytes(b"old")
    manual = folder / "db_before_import_20260101.sqlite3"   # qo'lda olingan nusxa — tegilmasligi kerak
    manual.write_bytes(b"manual")
    call_command("backup_db", keep=2, source=str(src))
    assert manual.exists()
    files = sorted(f for f in folder.glob("db_2*.sqlite3"))
    assert len(files) == 2 and files[0].name == "db_20000102_000000.sqlite3"
    with sqlite3.connect(files[-1]) as c:
        assert c.execute("select x from t").fetchone() == (42,)
