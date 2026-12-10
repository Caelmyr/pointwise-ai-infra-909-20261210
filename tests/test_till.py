from concurrent.futures import ThreadPoolExecutor

from pinmarket.counter import Market

from support import CounterCase


class TestTill(CounterCase):
    def test_wrong_board_scan_has_no_receipt(self):
        self.singles()
        with self.assertRaisesRegex(LookupError, 'not on this price board'):
            self.purchase('a' * 24)
        self.assertEqual(self.report('sale-status', payment='Paid')['settled'], False)
        self.assertEqual(self.report('drawer', counter='East', first=20, last=30)['gross'], 0)

    def test_exact_payment_replay_and_conflicting_request(self):
        scan = self.singles()['labels'][0]['code']
        original = self.purchase(scan)
        self.assertEqual(original, self.purchase(scan))
        with self.assertRaisesRegex(ValueError, 'different cash intake'):
            self.purchase(scan, buyer='Second')
        stored = Market(self.path).report('receipt', {'code': original['receipt']})
        self.assertEqual(stored['price'], 600)
        self.assertEqual(stored['lines'][0]['payout'], 600)

    def test_same_physical_piece_cannot_be_sold_twice(self):
        code = self.singles()['labels'][0]['code']
        self.purchase(code)
        with self.assertRaisesRegex(ValueError, 'already given'):
            self.purchase(code, payment='Other')
        self.assertEqual(self.report('drawer', counter='East', first=1, last=90)['pieces'], 1)
        self.assertEqual(self.report('pin-sale', pin=17)['state'], 'sold')
        self.assertEqual(self.report('pin-sale', pin=24)['state'], 'on_hand')

    def test_under_tender_preserves_seller_and_stock(self):
        code = self.paired()['labels'][0]['code']
        with self.assertRaisesRegex(ValueError, 'must equal'):
            self.purchase(code, cash=819)
        self.assertEqual(self.report('stock', counter='East', at=24)['counts'], {'present': 2})
        self.assertEqual(self.report('payable', counter='East', at=24)['total_payable'], 0)
        self.assertFalse(self.report('sale-status', payment='Paid')['settled'])

    def test_two_threads_only_consume_one_label(self):
        code = self.paired()['labels'][0]['code']
        def register(payment):
            desk = Market(self.path)
            try:
                return desk.dispatch('sale', dict(payment=payment, board='Window', code=code, minute=24,
                                                   cash=820, buyer='Guest', clerk='Clerk'))
            except ValueError as error:
                return str(error)
        with ThreadPoolExecutor(max_workers=2) as staff:
            replies = list(staff.map(register, ('CashA', 'CashB')))
        self.assertEqual(sum(isinstance(row, dict) for row in replies), 1)
        self.assertEqual(self.report('drawer', counter='East', first=24, last=24)['pieces'], 2)

    def test_drawer_and_customer_see_consistent_paid_amounts(self):
        scan = self.paired()['labels'][0]['code']
        result = self.purchase(scan, cash=820)
        till = self.report('cashier', clerk='Clerk', day_start=21, day_end=27)['drawers']['East']
        self.assertEqual(till, {'cash': 820, 'change': 0, 'net': 820, 'receipts': [result['receipt']]})
        self.assertEqual(self.report('buyer', buyer='Guest', until=24)['purchased'][0]['pins'], [17, 24])
        self.assertTrue(self.report('tender-book', counter='East', through=24)['tenders'][0]['matches'])

    def test_board_sales_history_obeys_sale_time(self):
        scan = self.paired()['labels'][0]['code']
        self.purchase(scan, cash=820)
        early = self.report('board-sales', board='Window', through=23)
        latest = self.report('board-sales', board='Window', through=24)
        self.assertEqual(early['sales'], [])
        self.assertEqual(latest['seller_due'], {1: 460, 2: 360})

    def test_parallel_single_sales_each_keep_their_entire_seller_credit(self):
        labels = self.singles()['labels']
        def receive(index):
            intake = labels[index]
            counter = Market(self.path)
            return counter.dispatch('sale', {'payment': f'Guest{index}', 'board': 'Window', 'code': intake['code'],
                                             'minute': 24, 'cash': intake['price'], 'buyer': f'Guest{index}', 'clerk': 'Clerk'})
        with ThreadPoolExecutor(max_workers=2) as cashiers:
            receipts = list(cashiers.map(receive, (0, 1)))
        self.assertNotEqual(receipts[0]['receipt'], receipts[1]['receipt'])
        self.assertEqual(self.report('board-sales', board='Window', through=24)['seller_due'], {1: 600, 2: 500})
        self.assertEqual(self.report('stock', counter='East', at=24)['counts'], {'sold': 2})
        self.assertEqual(self.report('drawer', counter='East', first=24, last=24)['gross'], 1100)
