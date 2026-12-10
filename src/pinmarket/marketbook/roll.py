from hashlib import sha256
from json import dumps, loads


REGISTERS = ('vendors', 'transfers', 'ribbons', 'pins', 'offers', 'panels', 'receipts')
SCHEMA = """
CREATE TABLE IF NOT EXISTS countersheet(
    revision INTEGER PRIMARY KEY,
    register TEXT NOT NULL,
    token TEXT NOT NULL,
    body TEXT NOT NULL,
    sealed TEXT NOT NULL,
    UNIQUE(register,token)
);
CREATE INDEX IF NOT EXISTS register_order ON countersheet(register,revision);
"""


def paper(value):
    return dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def impression(register, token, body):
    return sha256(paper([register, token, body]).encode('utf-8')).hexdigest()


def reconstruct(db):
    shelf = {table: {} for table in REGISTERS}
    for register, token, body, signed in db.execute('SELECT register,token,body,sealed FROM countersheet ORDER BY revision'):
        if register not in shelf or impression(register, token, body) != signed:
            raise OSError('market ledger has an invalid event stamp')
        try:
            shelf[register][token] = loads(body)
        except ValueError as error:
            raise OSError('market ledger has an invalid event payload') from error
    return shelf


def changes(before, after):
    for name in REGISTERS:
        for token, value in before[name].items():
            if token not in after[name] or paper(after[name][token]) != value:
                raise ValueError('existing vendor and sale records are immutable')
        for token, value in after[name].items():
            if token in before[name]:
                continue
            raw = paper(value)
            yield name, token, raw, impression(name, token, raw)
