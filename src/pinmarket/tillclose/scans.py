from dataclasses import asdict, dataclass
from hashlib import blake2b
from json import dumps
from re import fullmatch

from ..consignors import form, ident, number


def hexcode(value, digits):
    if not isinstance(value, str) or fullmatch(f'[a-f0-9]{{{digits}}}', value) is None:
        raise ValueError('invalid scan code')
    return value


@dataclass(frozen=True, slots=True)
class Tender:
    payment: str
    board: str
    code: str
    minute: int
    cash: int
    buyer: str
    clerk: str

    @classmethod
    def read(cls, body):
        form(body, 'payment board code minute cash buyer clerk')
        return cls(ident(body['payment'], 'payment'), ident(body['board'], 'board'), hexcode(body['code'], 24),
                   number(body['minute'], 'payment minute'), number(body['cash'], 'payment cash', 1),
                   ident(body['buyer'], 'buyer'), ident(body['clerk'], 'clerk'))

    def fields(self):
        return asdict(self)


def stamp(receipt):
    wording = dumps(receipt, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return blake2b(wording, person=b'pinmarket-sale', digest_size=16).hexdigest()
