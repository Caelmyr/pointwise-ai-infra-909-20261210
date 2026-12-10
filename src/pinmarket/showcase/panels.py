from dataclasses import asdict, dataclass
from hashlib import blake2s
from json import dumps

from ..consignors import form, ident, number


@dataclass(frozen=True, slots=True)
class Panel:
    board: str
    ribbon: str
    offers: tuple[str, ...]
    mode: str
    begins: int
    steward: str

    @classmethod
    def parse(cls, body):
        form(body, 'board ribbon offers mode begins steward')
        kind = body['mode']
        cards = body['offers']
        if kind not in ('paired', 'single') or not isinstance(cards, list) or not 1 <= len(cards) <= 20:
            raise ValueError('board requires an offer list and one sale format')
        if kind == 'paired' and len(cards) != 1:
            raise ValueError('a package board requires exactly one combined offer')
        tokens = tuple(ident(value, 'offer') for value in cards)
        if len(set(tokens)) != len(tokens):
            raise ValueError('duplicate offer on board')
        return cls(ident(body['board'], 'board'), ident(body['ribbon'], 'ribbon'), tokens, kind,
                   number(body['begins'], 'opening minute'), ident(body['steward'], 'steward'))

    def raw(self):
        wire = asdict(self)
        wire['offers'] = list(self.offers)
        return wire

def barcode(board, offer, total):
    body = dumps({'board': board, 'offer': offer, 'total': total}, sort_keys=True, separators=(',', ':')).encode('ascii')
    return blake2s(body, digest_size=12, person=b'PN-prc').hexdigest()
