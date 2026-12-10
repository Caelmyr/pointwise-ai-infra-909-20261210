from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pinmarket.counter import Market
from pinmarket.examples import pin, ribbon


SAMPLES = Path(__file__).resolve().parents[1] / 'examples'


class CounterCase(TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='test-pins-')
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'market.sqlite'
        self.market = Market(self.path)
        self.seller(1)
        self.seller(2)

    def seller(self, vendor, **changes):
        terms = dict(vendor=vendor, name='林摊' if vendor == 1 else '石摊', counter='East', opens=10, closes=90)
        return self.market.dispatch('seller', terms | changes)

    def tray(self, raw=None, *, code='Tape', minute=20, counter='East', stride=5):
        if raw is None:
            raw = ribbon([pin(17, 1, 600, 450, '青枝'), pin(24, 2, 500, 330, '海铃')])
        parts = [raw[index:index + stride].hex() for index in range(0, len(raw), stride)]
        form = dict(ribbon=code, counter=counter, minute=minute, chunks=parts)
        return self.market.dispatch('ribbon', form)

    def report(self, view, **params):
        return self.market.report(view, params)

    def offer(self, code, *parts, **changes):
        lines = [{'pin': token, 'payout': price} for token, price in parts]
        form = dict(offer=code, ribbon='Tape', kind='single' if len(parts) == 1 else 'paired', authority='Clerk',
                    built=21, closes=70, lines=lines)
        return self.market.dispatch('offer', form | changes)

    def board(self, *offers, **changes):
        form = dict(board='Window', ribbon='Tape', mode='paired' if offers == ('Pair',) else 'single',
                    offers=list(offers), begins=22, steward='Clerk')
        return self.market.dispatch('board', form | changes)

    def singles(self):
        self.tray()
        self.offer('P17', (17, 600))
        self.offer('P24', (24, 500))
        return self.board('P17', 'P24')

    def paired(self):
        self.tray((SAMPLES / 'paired.pn').read_bytes())
        self.offer('Pair', (17, 460), (24, 360))
        return self.board('Pair')

    def purchase(self, code, **changes):
        basket = dict(payment='Paid', board='Window', code=code, minute=24, cash=600, buyer='Guest', clerk='Clerk')
        return self.market.dispatch('sale', basket | changes)
