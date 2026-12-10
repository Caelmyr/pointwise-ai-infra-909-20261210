from pinmarket.examples import pin, ribbon

from support import CounterCase, SAMPLES


class TestPinTrays(CounterCase):
    def test_same_ribbon_independent_of_user_chunking(self):
        one = self.tray(stride=1)
        two = self.tray(stride=17)
        self.assertEqual(one, two)
        self.assertEqual(self.report('stock', counter='East', at=20)['counts'], {'present': 2})
        total = self.report('supplier-tray', code='Tape', vendor=1)
        self.assertEqual((total['ticket_value'], total['reserve_total']), (600, 450))

    def test_truncated_ribbon_never_persists_its_prefix(self):
        raw = (SAMPLES / 'paired.pn').read_bytes()
        with self.assertRaisesRegex(ValueError, 'missing seal'):
            self.tray(raw[:-1])
        self.assertEqual(self.report('stock', counter='East', at=30)['pins'], [])
        with self.assertRaises(KeyError):
            self.report('ribbon', code='Tape')

    def test_owner_validation_rolls_back_new_batch(self):
        unwitnessed = ribbon([pin(18, 1, 80, 50, 'Y'), pin(30, 4, 90, 51, 'Z')])
        with self.assertRaises(KeyError):
            self.tray(unwitnessed)
        self.assertEqual(self.report('stock', counter='East', at=30)['counts'], {})
        with self.assertRaisesRegex(ValueError, 'not eligible'):
            self.tray(counter='West')

    def test_pin_serial_remains_unique_across_ribbons(self):
        self.tray()
        with self.assertRaisesRegex(ValueError, 'already present'):
            self.tray(ribbon([pin(17, 2, 500, 330, '复制品')]), code='Later')
        self.assertEqual(self.report('pin', pin=17)['vendor'], 1)

    def test_annotation_ranges_report_partial_byte_intersections(self):
        source = self.tray((SAMPLES / 'paired.pn').read_bytes())
        first, next_record = source['annotations'][:2]
        partial = self.report('annotation-strip', code='Tape', start=first['span'][0] + 1, end=next_record['span'][1])
        self.assertEqual([row['whole'] for row in partial['records']], [False, True])
        self.assertEqual(self.report('ribbon-marks', code='Tape')['quote_paper'], {'B': 2, 'Q': 4, 'K': 1, 'X': 1})

    def test_find_stock_exactly_after_sale_time(self):
        board = self.singles()
        self.purchase(board['labels'][0]['code'])
        early = self.report('vendor-stock', vendor=1, at=23)
        late = self.report('vendor-stock', vendor=1, at=24)
        self.assertEqual(early['remaining_retail'], 600)
        self.assertEqual(late['remaining_retail'], 0)
        self.assertFalse(self.report('search', counter='East', phrase='青', at=24)['matches'])
        self.assertEqual(self.report('search', counter='East', phrase='海', at=24)['matches'][0]['pin'], 24)

    def test_text_index_preserves_two_physical_marks_for_same_label(self):
        current = ribbon([pin(9, 1, 80, 50, '潮'), pin(8, 2, 85, 50, '潮')])
        self.tray(current)
        index = self.report('title-index', code='Tape')
        self.assertEqual(index['distinct_titles'], 1)
        self.assertEqual([r['pin'] for r in index['names'][0]['pieces']], [8, 9])
        arrival = self.report('receiving', counter='East', since=20, until=20)['arrivals'][0]
        self.assertEqual((arrival['pins'], arrival['retail']), (2, 165))

    def test_malformed_hex_is_rejected_and_cannot_reserve_a_tray_number(self):
        for chunks in (['a'], ['67 1'], ['hh'], [True], ['c2', '1']):
            params = {'ribbon': 'Tape', 'counter': 'East', 'minute': 20, 'chunks': chunks}
            with self.subTest(chunks=chunks), self.assertRaises(ValueError):
                self.market.dispatch('ribbon', params)
        stored = self.tray()
        self.assertEqual(stored['ribbon'], 'Tape')
        self.assertEqual(self.report('receiving', counter='East', since=20, until=20)['arrivals'][0]['pins'], 2)
