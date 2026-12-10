from sqlite3 import connect

from pinmarket.counter import Market

from support import CounterCase


class TestMarketBook(CounterCase):
    def test_reopening_recovers_complete_sale_to_pin_chain(self):
        board = self.paired()
        receipt = self.purchase(board['labels'][0]['code'], cash=820)
        ledger = Market(self.path)
        fiscal = ledger.report('fiscal-chain', {'board': 'Window'})
        self.assertEqual(fiscal['receipts'], [receipt['receipt']])
        self.assertEqual(fiscal['seller_payouts'], {1: 460, 2: 360})
        trail = ledger.report('pin-trace', {'pin': 24})
        self.assertEqual(trail['pin']['ribbon'], 'Tape')
        self.assertEqual(trail['tape_hash'], fiscal['source_hash'])
        self.assertEqual(trail['sales'][0]['receipt'], receipt['receipt'])

    def test_failed_write_context_has_no_partial_new_pin(self):
        initial = self.report('healthz')['events']
        with self.assertRaisesRegex(RuntimeError, 'close drawer'):
            with self.market.book.sheet(writing=True) as (state, _):
                state['pins']['100'] = {'pin': 100}
                raise RuntimeError('close drawer')
        self.assertEqual(self.report('healthz')['events'], initial)
        with self.assertRaises(KeyError):
            self.report('pin', pin=100)

    def test_journal_rejects_update_of_frozen_seller(self):
        before = self.report('healthz')['events']
        with self.assertRaisesRegex(ValueError, 'immutable'):
            with self.market.book.sheet(writing=True) as (state, _):
                state['vendors']['1']['name'] = '改名'
        self.assertEqual(self.report('healthz')['events'], before)
        self.assertEqual(self.report('statement', vendor=1, through=20)['vendor']['name'], '林摊')

    def test_corrupt_event_stamp_blocks_state_replay(self):
        with connect(self.path) as db:
            db.execute("UPDATE countersheet SET sealed='x' WHERE revision=1")
        with self.assertRaisesRegex(OSError, 'invalid event stamp'):
            self.report('healthz')
        with self.assertRaisesRegex(OSError, 'invalid event stamp'):
            self.seller(3)

    def test_replays_do_not_add_journal_events(self):
        one = self.tray()
        measurement = self.report('healthz')['events']
        self.assertEqual(one, self.tray(stride=1))
        self.assertEqual(self.report('healthz')['events'], measurement)

    def test_readback_reconciliation_excludes_future_sale(self):
        board = self.paired()
        self.purchase(board['labels'][0]['code'], cash=820)
        case = self.report('reconcile', counter='East', at=24)
        self.assertEqual(case['cash_received'], 820)
        self.assertEqual(case['gross'], 820)
        self.assertEqual(case['alerts'], [])
        self.assertEqual(self.report('reconcile', counter='East', at=23)['gross'], 0)

    def test_unknown_future_schema_preserved(self):
        with connect(self.path) as db:
            db.execute('PRAGMA user_version=99')
        with self.assertRaisesRegex(ValueError, 'unsupported'):
            Market(self.path)
        with connect(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 99)

    def test_receipt_times_keep_each_cashier_view_at_its_cutoff(self):
        labels = self.singles()['labels']
        a = self.purchase(labels[0]['code'], minute=24, buyer='Guest', payment='First', cash=600)
        b = self.purchase(labels[1]['code'], minute=27, buyer='Guest', payment='Second', cash=500)
        book = Market(self.path)
        early = book.report('buyer', {'buyer': 'Guest', 'until': 26})
        late = book.report('buyer', {'buyer': 'Guest', 'until': 27})
        self.assertEqual(early['paid'], 600)
        self.assertEqual(late['paid'], 1100)
        self.assertEqual([row['receipt'] for row in late['purchased']], [a['receipt'], b['receipt']])
        self.assertEqual(book.report('reconcile', {'counter': 'East', 'at': 27})['twice_sold'], [])
