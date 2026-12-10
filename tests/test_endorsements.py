from struct import pack
from unittest import TestCase

from pinmarket.counter import Market
from pinmarket.examples import pin
from pinmarket.ribbonframing import RibbonError, scan

from support import CounterCase, SAMPLES


def payout_line(token, cents):
    return b'Q' + bytes([token]) + pack('>H', cents)


def proposal(number, lines, closer, total):
    body = b'B' + bytes([number]) + b''.join(payout_line(*line) for line in lines)
    return body + closer + bytes([number]) + pack('>H', total)


def tape(*segments, items=2, closes=1):
    return b'PN1' + b''.join(segments) + b'Z' + bytes([items, closes])


PINS = (pin(17, 1, 600, 450, '青枝'), pin(24, 2, 500, 330, '海铃'))


class TestProposalFraming(TestCase):
    def test_consented_and_withdrawn_proposals_keep_status_and_spans(self):
        raw = (SAMPLES / 'paired.pn').read_bytes()
        decoded = scan([raw])
        first, second = decoded['proposals']
        self.assertEqual((first['proposal'], first['status'], first['total']), (5, 'consented', 820))
        self.assertEqual((second['proposal'], second['status'], second['total']), (8, 'withdrawn', 910))
        self.assertEqual(first['span'], [31, 45])
        self.assertEqual(second['span'], [45, 59])
        self.assertEqual([line['span'] for line in first['lines']], [[33, 37], [37, 41]])
        self.assertEqual(raw[31], ord('B'))
        self.assertEqual(raw[44], 0x34)

    def test_proposal_records_agree_for_every_chunking(self):
        raw = (SAMPLES / 'paired.pn').read_bytes()
        target = scan([raw])['proposals']
        for cut in range(len(raw) + 1):
            with self.subTest(cut=cut):
                self.assertEqual(scan([raw[:cut], raw[cut:]])['proposals'], target)
        one_byte = scan([bytes([value]) for value in raw])
        self.assertEqual(one_byte['proposals'], target)

    def test_unclosed_proposal_fails_the_whole_ribbon(self):
        raw = tape(PINS[0], PINS[1], b'B\x05' + payout_line(17, 460) + payout_line(24, 360), closes=0)
        with self.assertRaisesRegex(RibbonError, 'never closed'):
            scan([raw])

    def test_nested_and_reused_proposal_numbers_fail(self):
        nested = tape(PINS[0], PINS[1], b'B\x05' + b'B\x06' + payout_line(17, 1) + payout_line(24, 1) + b'K\x06\x00\x02',
                      closes=1)
        with self.assertRaisesRegex(RibbonError, 'before the current one closes'):
            scan([nested])
        reused = tape(PINS[0], PINS[1],
                      proposal(5, [(17, 460), (24, 360)], b'K', 820) + proposal(5, [(17, 10), (24, 10)], b'X', 20),
                      closes=2)
        with self.assertRaisesRegex(RibbonError, 'already used'):
            scan([reused])

    def test_close_must_match_open_proposal_and_line_total(self):
        wrong_number = tape(PINS[0], PINS[1], b'B\x05' + payout_line(17, 460) + payout_line(24, 360) + b'K\x06\x03\x34')
        with self.assertRaisesRegex(RibbonError, 'different proposal'):
            scan([wrong_number])
        wrong_total = tape(PINS[0], PINS[1], proposal(5, [(17, 460), (24, 360)], b'K', 821))
        with self.assertRaisesRegex(RibbonError, 'total differs'):
            scan([wrong_total])

    def test_lines_and_endorsements_need_an_open_proposal(self):
        stray_line = tape(PINS[0], PINS[1], payout_line(17, 460), closes=0)
        with self.assertRaisesRegex(RibbonError, 'outside an open proposal'):
            scan([stray_line])
        stray_close = tape(PINS[0], PINS[1], b'K\x05\x03\x34')
        with self.assertRaisesRegex(RibbonError, 'without an open proposal'):
            scan([stray_close])

    def test_proposal_requires_two_distinct_registered_pins(self):
        lonely = tape(PINS[0], PINS[1], proposal(5, [(17, 460)], b'K', 460))
        with self.assertRaisesRegex(RibbonError, 'at least two distinct'):
            scan([lonely])
        repeated = tape(PINS[0], PINS[1], proposal(5, [(17, 300), (17, 160)], b'K', 460))
        with self.assertRaisesRegex(RibbonError, 'repeats inside one proposal'):
            scan([repeated])
        unknown = tape(PINS[0], PINS[1], proposal(5, [(17, 460), (99, 360)], b'K', 820))
        with self.assertRaisesRegex(RibbonError, 'unregistered pin'):
            scan([unknown])

    def test_physical_print_inside_open_proposal_fails(self):
        raw = tape(PINS[0], b'B\x05' + PINS[1] + payout_line(17, 460) + payout_line(24, 360) + b'K\x05\x03\x34')
        with self.assertRaisesRegex(RibbonError, 'inside an open proposal'):
            scan([raw])


class TestEndorsementCounter(CounterCase):
    def quote(self, number, **changes):
        form = dict(offer='Pair5', ribbon='Tape', proposal=number, authority='Clerk', built=21, closes=75)
        return self.market.dispatch('quote', form | changes)

    def test_failed_import_leaves_no_sellable_stock_or_board(self):
        broken = tape(PINS[0], PINS[1], b'B\x05' + payout_line(17, 460) + payout_line(24, 360), closes=0)
        with self.assertRaisesRegex(ValueError, 'never closed'):
            self.tray(broken)
        self.assertEqual(self.report('stock', counter='East', at=30)['pins'], [])
        with self.assertRaises(KeyError):
            self.quote(5)

    def test_endorsements_report_marks_sellable_and_blocked(self):
        self.tray((SAMPLES / 'paired.pn').read_bytes(), stride=1)
        found = self.report('endorsements', code='Tape')['proposals']
        self.assertEqual([(row['proposal'], row['verdict']) for row in found], [(5, 'ok'), (8, 'withdrawn')])
        self.assertEqual(found[0]['lines'][0]['meets_floor'], True)

    def test_swapped_endorsements_report_marks_withdrawn_and_below_floor(self):
        self.tray((SAMPLES / 'swapped.pn').read_bytes(), stride=1)
        found = self.report('endorsements', code='Tape')['proposals']
        self.assertEqual([(row['proposal'], row['verdict']) for row in found], [(5, 'withdrawn'), (8, 'below_floor')])
        self.assertFalse(found[1]['lines'][1]['meets_floor'])

    def test_same_ribbon_reimport_keeps_records_and_byte_ranges(self):
        raw = (SAMPLES / 'paired.pn').read_bytes()
        whole = self.tray(raw, stride=len(raw))
        events = self.report('healthz')['events']
        bytewise = self.tray(raw, stride=1)
        self.assertEqual(whole, bytewise)
        self.assertEqual(self.report('healthz')['events'], events)
        self.assertEqual(self.report('endorsements', code='Tape')['proposals'][0]['span'], [31, 45])

    def test_quote_derives_offer_from_ribbon_without_recopied_lines(self):
        self.tray((SAMPLES / 'paired.pn').read_bytes(), stride=1)
        offer = self.quote(5)
        self.assertEqual((offer['kind'], offer['price']), ('paired', 820))
        self.assertEqual([(line['pin'], line['payout']) for line in offer['lines']], [(17, 460), (24, 360)])
        self.assertEqual(self.quote(5), offer)
        with self.assertRaisesRegex(ValueError, 'different price terms'):
            self.quote(5, closes=74)
        with self.assertRaises(LookupError):
            self.quote(9)

    def test_withdrawn_or_below_floor_proposal_cannot_be_priced(self):
        self.tray((SAMPLES / 'swapped.pn').read_bytes())
        with self.assertRaisesRegex(ValueError, 'withdrawn'):
            self.quote(5)
        with self.assertRaisesRegex(ValueError, 'below the seller floor'):
            self.quote(8, offer='Pair8')
        self.assertEqual(self.report('ribbon-prices', ribbon='Tape', minute=30)['offers'], [])
        self.assertEqual(len(self.report('endorsements', code='Tape')['proposals']), 2)

    def test_paired_sale_with_change_survives_restart_and_retry(self):
        self.tray((SAMPLES / 'paired.pn').read_bytes(), stride=1)
        self.quote(5)
        board = self.board('Pair5', mode='paired')
        code = board['labels'][0]['code']
        self.market = Market(self.path)
        tender = dict(payment='Walkup', board='Window', code=code, minute=24, cash=850, buyer='Guest', clerk='Clerk')
        sale = self.market.dispatch('sale', tender)
        self.assertEqual((sale['cash'], sale['price'], sale['change']), (850, 820, 30))
        self.market = Market(self.path)
        replay = self.market.dispatch('sale', tender)
        self.assertEqual(replay, sale)
        self.assertEqual(self.report('stock', counter='East', at=24)['counts'], {'sold': 2})
        self.assertEqual(self.report('statement', vendor=1, through=30)['outstanding'], 460)
        self.assertEqual(self.report('statement', vendor=2, through=30)['outstanding'], 360)
        check = self.report('reconcile', counter='East', at=24)
        self.assertEqual((check['cash_received'], check['cash_returned'], check['gross']), (850, 30, 820))
        self.assertEqual(check['alerts'], [])
        slip = self.report('slip', code=sale['receipt'])
        self.assertIn('CHANGE 30', slip['lines'])

    def test_exact_amount_sale_books_zero_change(self):
        self.tray((SAMPLES / 'paired.pn').read_bytes())
        self.quote(5)
        board = self.board('Pair5', mode='paired')
        sale = self.purchase(board['labels'][0]['code'], cash=820)
        self.assertEqual((sale['cash'], sale['change']), (820, 0))
        self.assertTrue(self.report('tender-book', counter='East', through=24)['tenders'][0]['matches'])

    def test_swapped_ribbon_falls_back_to_single_sales(self):
        self.tray((SAMPLES / 'swapped.pn').read_bytes(), stride=1)
        self.offer('Solo17', (17, 600))
        self.offer('Solo24', (24, 500))
        board = self.board('Solo17', 'Solo24')
        scan17 = board['labels'][0]['code']
        sale = self.purchase(scan17, cash=630)
        self.assertEqual((sale['price'], sale['change']), (600, 30))
        self.assertEqual(self.report('statement', vendor=1, through=30)['outstanding'], 600)
        tags = self.report('labels', board='Window', now=25)['tags']
        self.assertEqual([row['state'] for row in tags], ['sold', 'on_sale'])
        budget = self.report('budget', board='Window', now=25, maximum=820)
        self.assertEqual([row['pins'] for row in budget['affordable']], [[24]])
        self.assertEqual(sum(row['price'] for row in board['labels']), 1100)
