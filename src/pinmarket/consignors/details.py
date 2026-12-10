from dataclasses import asdict, dataclass
from re import fullmatch


def form(body, names):
    if not isinstance(body, dict) or set(body) != set(names.split()):
        raise ValueError('form requires ' + names)


def ident(value, field):
    if not isinstance(value, str) or not fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,35}', value):
        raise ValueError(f'invalid {field}')
    return value


def number(value, field, low=0, high=1000000):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{field} outside [{low}, {high}]')
    return value


def label(value, field):
    if not isinstance(value, str) or not 1 <= len(value) <= 72 or not all(c.isprintable() for c in value):
        raise ValueError(f'invalid {field}')
    return value


@dataclass(frozen=True, slots=True)
class Consignor:
    vendor: int
    name: str
    counter: str
    opens: int
    closes: int

    @classmethod
    def parse(cls, body):
        form(body, 'vendor name counter opens closes')
        opens = number(body['opens'], 'seller opens')
        return cls(number(body['vendor'], 'seller number', 1, 255), label(body['name'], 'seller name'),
                   ident(body['counter'], 'market counter'), opens, number(body['closes'], 'seller closing', opens))

    def json(self):
        return asdict(self)

    def verify(self, counter, minute):
        if counter != self.counter or not self.opens <= minute <= self.closes:
            raise ValueError('consignor is not eligible for this counter or minute')
