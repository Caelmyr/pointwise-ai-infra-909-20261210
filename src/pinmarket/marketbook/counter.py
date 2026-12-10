from contextlib import contextmanager
from pathlib import Path
from sqlite3 import connect

from .roll import SCHEMA, changes, paper, reconstruct


class Book:
    def __init__(self, file):
        self.file = Path(file)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            migration = db.execute('PRAGMA user_version').fetchone()[0]
            if migration not in (0, 1):
                raise ValueError('unsupported market ledger version')
            if migration == 0:
                db.executescript(f'BEGIN IMMEDIATE;{SCHEMA}PRAGMA user_version=1;COMMIT;')

    @contextmanager
    def connection(self):
        connection = connect(self.file, isolation_level=None, timeout=4)
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def sheet(self, writing=False):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE' if writing else 'BEGIN')
            try:
                current = reconstruct(db)
                if writing:
                    before = {name: {tag: paper(item) for tag, item in table.items()} for name, table in current.items()}
                revision = db.execute('SELECT COALESCE(MAX(revision),0) FROM countersheet').fetchone()[0]
                yield current, revision
                if writing:
                    db.executemany('INSERT INTO countersheet(register,token,body,sealed) VALUES (?,?,?,?)', changes(before, current))
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()
