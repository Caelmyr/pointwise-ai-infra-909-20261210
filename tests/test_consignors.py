from support import CounterCase


class TestConsignors(CounterCase):
    def test_enrollment_replay_and_conflict(self):
        original = self.seller(1)
        self.assertEqual(self.seller(1), original)
        with self.assertRaisesRegex(ValueError, 'different terms'):
            self.seller(1, name='Different')
        self.assertEqual(self.report('vendors', counter='East', minute=11)['open_sellers'][0]['name'], '林摊')

    def test_sellers_active_only_in_window(self):
        self.assertEqual(self.report('vendors', counter='East', minute=9)['open_sellers'], [])
        for minute in (10, 90):
            with self.subTest(minute=minute):
                self.assertEqual(len(self.report('vendors', counter='East', minute=minute)['open_sellers']), 2)
        self.assertEqual(self.report('vendors', counter='West', minute=10)['open_sellers'], [])

    def test_exact_paired_shares_not_gross_per_seller(self):
        code = self.paired()['labels'][0]['code']
        self.purchase(code, cash=820)
        north = self.report('statement', vendor=1, through=30)
        south = self.report('statement', vendor=2, through=30)
        self.assertEqual((north['outstanding'], south['outstanding']), (460, 360))
        self.assertEqual(self.report('payable', counter='East', at=30)['total_payable'], 820)
        by_day = self.report('seller-totals', counter='East', start=24, end=24)['accounts']
        self.assertEqual([row['pins'] for row in by_day], [[17], [24]])

    def test_partial_remittance_idempotence_and_no_overdraw(self):
        code = self.singles()['labels'][0]['code']
        self.purchase(code)
        draft = dict(transfer='Clear1', vendor=1, amount=310, at=35, steward='Cashier')
        saved = self.market.dispatch('remittance', draft)
        self.assertEqual(self.market.dispatch('remittance', draft), saved)
        try_more = draft | {'transfer': 'Clear2', 'amount': 291, 'at': 36}
        with self.assertRaisesRegex(ValueError, 'exceeds recorded'):
            self.market.dispatch('remittance', try_more)
        self.assertEqual(self.report('statement', vendor=1, through=35)['outstanding'], 290)
        self.assertEqual(self.report('remit-register', steward='Cashier', first=30, through=35)['remitted'], 310)

    def test_history_does_not_use_future_sales_or_transfers(self):
        code = self.singles()['labels'][0]['code']
        self.purchase(code, minute=26)
        draft = dict(transfer='Clear1', vendor=1, amount=300, at=33, steward='Clerk')
        self.market.dispatch('remittance', draft)
        self.assertEqual(self.report('statement', vendor=1, through=25)['outstanding'], 0)
        self.assertEqual(self.report('statement', vendor=1, through=26)['outstanding'], 600)
        self.assertEqual(self.report('statement', vendor=1, through=33)['outstanding'], 300)

    def test_backdated_remittance_stays_outside_settled_history(self):
        code = self.singles()['labels'][0]['code']
        self.purchase(code)
        earlier = dict(transfer='Late', vendor=1, amount=100, at=29, steward='Clerk')
        self.market.dispatch('remittance', earlier | {'transfer': 'First', 'at': 30})
        with self.assertRaisesRegex(ValueError, 'closed settlement'):
            self.market.dispatch('remittance', earlier)
        paired = self.report('buyer-pins', vendor=1, start=24, through=24)
        self.assertEqual(paired['buyers']['Guest'], {'pieces': 1, 'payable': 600})

    def test_remittance_replay_with_changed_owner_does_not_shift_credit(self):
        code = self.paired()['labels'][0]['code']
        self.purchase(code, cash=820)
        deposit = {'transfer': 'ShiftEnd', 'vendor': 1, 'amount': 150, 'at': 31, 'steward': 'Counter'}
        self.market.dispatch('remittance', deposit)
        with self.assertRaisesRegex(ValueError, 'different terms'):
            self.market.dispatch('remittance', deposit | {'vendor': 2})
        one = self.report('statement', vendor=1, through=31)
        two = self.report('statement', vendor=2, through=31)
        self.assertEqual((one['remitted'], two['remitted']), (150, 0))
        self.assertEqual((one['outstanding'], two['outstanding']), (310, 360))
