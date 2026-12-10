from pinmarket.counter import Market

from support import CounterCase


class TestShowcase(CounterCase):
    def test_exclusive_board_mode_for_physical_pins(self):
        self.paired()
        self.offer('P17', (17, 600))
        self.offer('P24', (24, 500))
        with self.assertRaisesRegex(ValueError, 'another mode'):
            self.board('P17', 'P24', board='Other')
        self.assertEqual(self.report('exposures', counter='East', at=23)['duplicated_pins'], [])

    def test_reject_duplicate_by_matching_two_cards(self):
        self.tray()
        self.offer('One', (17, 600))
        self.offer('Other', (17, 600))
        with self.assertRaisesRegex(ValueError, 'cannot be offered twice'):
            self.board('One', 'Other')
        self.assertEqual(self.report('unaccounted', counter='East', at=23)['not_displayed'][0]['pieces'], 2)

    def test_board_must_cover_all_arrived_pins(self):
        self.tray()
        self.offer('Solo', (17, 600))
        with self.assertRaisesRegex(ValueError, 'account for every pin'):
            self.board('Solo')
        self.assertEqual(self.report('stands', counter='East', at=24)['stands'], [])

    def test_printed_pair_has_one_scan_and_two_pins(self):
        board = self.paired()
        tags = board['labels']
        self.assertEqual(len(tags), 1)
        sign = self.report('sticker', board='Window', code=tags[0]['code'])
        self.assertEqual(sign['lines'], ['17 / 青枝', '24 / 海铃'])
        self.assertEqual(sign['sale'], 820)
        located = self.report('listed-pin', board='Window', pin=17, now=23)['listings'][0]
        self.assertFalse(located['available_alone'])
        self.assertEqual(located['included'], [17, 24])

    def test_budget_and_expiry_use_display_time(self):
        self.singles()
        below = self.report('budget', board='Window', now=22, maximum=550)
        self.assertEqual([row['pins'] for row in below['affordable']], [[24]])
        self.assertEqual(below['too_expensive'][0]['balance'], -50)
        self.assertEqual(self.report('signs', board='Window', now=71)['printable'], [])
        self.assertEqual(self.report('labels', board='Window', now=21)['tags'][0]['state'], 'pending')

    def test_sale_removes_only_one_of_two_separate_labels(self):
        items = self.singles()['labels']
        self.purchase(items[0]['code'])
        cold = Market(self.path).report('labels', {'board': 'Window', 'now': 25})
        self.assertEqual([tag['state'] for tag in cold['tags']], ['sold', 'on_sale'])
        self.assertEqual(self.report('signs', board='Window', now=25)['printable'][0]['straight_text'], '海铃 | 500 cents')

    def test_published_labels_replay_exactly_after_reopen(self):
        prior = self.singles()
        self.market = Market(self.path)
        self.assertEqual(prior, self.board('P17', 'P24'))
        with self.assertRaisesRegex(ValueError, 'different offer terms'):
            self.board('P17', 'P24', begins=25)
        self.assertEqual(self.report('board', name='Window')['labels'], prior['labels'])

    def test_combined_sign_expiry_cannot_be_overridden_by_counter(self):
        self.tray()
        self.offer('Pair', (17, 460), (24, 360), closes=26)
        self.board('Pair')
        at_last = self.report('labels', board='Window', now=26)['tags'][0]
        self.assertEqual(at_last['state'], 'on_sale')
        self.assertEqual(self.report('labels', board='Window', now=27)['tags'][0]['state'], 'expired')
        with self.assertRaisesRegex(ValueError, 'offer time'):
            self.purchase(at_last['code'], cash=820, minute=27)
        self.assertEqual(self.report('stock', counter='East', at=27)['counts'], {'present': 2})
        self.assertEqual(self.report('drawer', counter='East', first=22, last=27)['sales'], 0)
