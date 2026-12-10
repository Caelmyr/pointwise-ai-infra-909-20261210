from dataclasses import asdict, dataclass

from ..consignors import form, ident, number


@dataclass(frozen=True, slots=True)
class Share:
    pin: int
    payout: int

    @classmethod
    def parse(cls, body):
        form(body, 'pin payout')
        return cls(number(body['pin'], 'pin', 1, 255), number(body['payout'], 'payout', 1, 65535))


@dataclass(frozen=True, slots=True)
class Paper:
    offer: str
    ribbon: str
    kind: str
    authority: str
    built: int
    closes: int
    lines: tuple[Share, ...]

    @classmethod
    def parse(cls, body):
        form(body, 'offer ribbon kind authority built closes lines')
        mode = body['kind']
        if mode not in ('paired', 'single'):
            raise ValueError('offer type must be paired or single')
        lines = body['lines']
        smallest, largest = (2, 12) if mode == 'paired' else (1, 1)
        if not isinstance(lines, list) or not smallest <= len(lines) <= largest:
            raise ValueError(f'{mode} offer requires {smallest} to {largest} lines')
        ready = number(body['built'], 'offer built minute')
        parsed = tuple(Share.parse(row) for row in lines)
        if len({row.pin for row in parsed}) != len(parsed):
            raise ValueError('a pin cannot appear twice on a price card')
        return cls(ident(body['offer'], 'offer'), ident(body['ribbon'], 'ribbon'), mode,
                   ident(body['authority'], 'authorization'), ready, number(body['closes'], 'offer closing', ready), parsed)

    def terms(self):
        data = asdict(self)
        data['lines'] = [asdict(item) for item in self.lines]
        return data
