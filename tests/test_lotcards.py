from pinmarket.examples import pin, ribbon

from support import CounterCase


class TestLotCards(CounterCase):
    def setUp(self):
        super().setUp()
        self.tray()

    def test_share_individually_meets_each_seller_floor(self):
        wrong = [(17, 620), (24, 290)]
        with self.assertRaisesRegex(ValueError, 'below the seller floor'):
            self.offer('Pair', *wrong)
        price = self.offer('Pair', (17, 450), (24, 330))
        self.assertEqual(price['price'], 780)
        self.assertEqual(self.report('price-compare', code='Pair')['list_margin'], 0)

    def test_price_singles_uses_original_amount(self):
        with self.assertRaisesRegex(ValueError, 'printed retail'):
            self.offer('Loose', (17, 599))
        actual = self.offer('Loose', (17, 600))
        self.assertEqual(actual['lines'][0]['label'], '青枝')
        self.assertEqual(self.report('seller-quote', code='Loose', vendor=1)['planned'], 600)

    def test_price_quote_rejects_cross_tape_or_repeated_item(self):
        with self.assertRaisesRegex(ValueError, 'twice'):
            self.offer('Pair', (17, 550), (17, 550))
        self.tray(ribbon([pin(7, 2, 450, 220, '异笼')]), code='Added')
        with self.assertRaisesRegex(ValueError, 'different physical packet'):
            self.offer('Pair', (17, 600), (7, 400))

    def test_no_offer_before_material_or_after_vendor_closing(self):
        with self.assertRaisesRegex(ValueError, 'predates'):
            self.offer('TooEarly', (17, 600), built=19)
        with self.assertRaisesRegex(ValueError, 'eligible'):
            self.offer('TooLate', (17, 600), closes=91)
        self.assertEqual(self.report('ribbon-prices', ribbon='Tape', minute=50)['offers'], [])

    def test_frozen_price_and_absolute_item_span(self):
        first = self.offer('Pair', (17, 460), (24, 360))
        self.assertEqual(first, self.offer('Pair', (17, 460), (24, 360)))
        with self.assertRaisesRegex(ValueError, 'different price terms'):
            self.offer('Pair', (17, 465), (24, 355))
        self.assertEqual(first['lines'][0]['origin'], self.report('pin', pin=17)['span'])
        comparison = self.report('price-compare', code='Pair')
        self.assertEqual((comparison['printed_total'], comparison['single_total'], comparison['saving']), (820, 1100, 280))

    def test_quote_expiry_without_sale_changes_proposal_view(self):
        self.offer('Spring', (17, 600), closes=22)
        self.offer('Summer', (24, 500), closes=30)
        self.assertEqual(self.report('ribbon-prices', ribbon='Tape', minute=22)['by_state'], {'ready': 2})
        self.assertEqual(self.report('ribbon-prices', ribbon='Tape', minute=23)['by_state'], {'expired': 1, 'ready': 1})
        offers = self.report('seller-offers', vendor=2, counter='East', at=23)['open_quotes']
        self.assertEqual([row['offer'] for row in offers], ['Summer'])

    def test_price_audit_shows_official_authority_time(self):
        self.offer('Pair', (17, 460), (24, 360), authority='Manual')
        found = self.report('quote-audit', ribbon='Tape', first=21, last=21)['quote_pages']
        self.assertEqual(found, [{'offer': 'Pair', 'by': 'Manual', 'minute': 21, 'saving': 280, 'payout': 820, 'kind': 'paired'}])
