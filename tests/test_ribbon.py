from unittest import TestCase

from pinmarket.examples import pin, ribbon
from pinmarket.ribbonframing import Ribbon, RibbonError, scan

from support import SAMPLES


class TestRibbon(TestCase):
    def test_every_byte_cut_preserves_unicode_and_spans(self):
        raw = (SAMPLES / 'paired.pn').read_bytes()
        initial = scan([raw])
        self.assertEqual([row['label'] for row in initial['pins']], ['青枝', '海铃'])
        for cut in range(len(raw) + 1):
            with self.subTest(cut=cut):
                self.assertEqual(scan([raw[:cut], b'', raw[cut:]]), initial)
        for pin_row in initial['pins']:
            start, stop = pin_row['span']
            self.assertEqual(raw[start], ord('I'))
            self.assertTrue(raw[start:stop].endswith(pin_row['label'].encode()))

    def test_one_byte_stream_preserves_proposal_records_in_order(self):
        raw = (SAMPLES / 'paired.pn').read_bytes()
        decoded = scan([bytes([value]) for value in raw])
        self.assertEqual([row['command'] for row in decoded['annotations']], ['B', 'Q', 'Q', 'K', 'B', 'Q', 'Q', 'X'])
        self.assertEqual(decoded['annotations'][3]['total'], 820)
        self.assertEqual(decoded['annotations'][-1]['total'], 910)
        self.assertEqual(decoded['seal']['closes'], 2)

    def test_progress_preserves_incomplete_variable_field(self):
        raw = ribbon([pin(17, 1, 600, 450, '青枝')])
        state = Ribbon()
        state.feed(raw[:2])
        self.assertEqual(state.progress()['remaining_field'], 1)
        state.feed(raw[2:12])
        middle = state.progress()
        self.assertEqual((middle['part'], middle['remaining_field'], middle['complete_records']), ('I', 5, 0))
        state.feed(raw[12:])
        self.assertTrue(state.progress()['sealed'])
        self.assertEqual(len(state.finish()['pins']), 1)

    def test_partial_leader_and_tail_have_no_usable_tape(self):
        raw = (SAMPLES / 'ordinary.pn').read_bytes()
        for size in (0, 1, 2, 5, 11, len(raw) - 1):
            with self.subTest(size=size), self.assertRaisesRegex(RibbonError, 'missing seal or unfinished frame'):
                scan([raw[:size]])

    def test_invalid_utf8_reports_original_absolute_byte(self):
        raw = bytearray((SAMPLES / 'ordinary.pn').read_bytes())
        raw[11] = 255
        with self.assertRaisesRegex(RibbonError, 'at byte 11: invalid UTF-8'):
            scan([bytes([c]) for c in raw])

    def test_trailing_data_keeps_reader_failed(self):
        reader = Ribbon()
        raw = (SAMPLES / 'ordinary.pn').read_bytes()
        reader.feed(raw)
        with self.assertRaisesRegex(RibbonError, 'behind seal'):
            reader.feed(b'!')
        with self.assertRaisesRegex(RibbonError, 'behind seal'):
            reader.finish()
        self.assertIn('behind seal', reader.progress()['fault'])

    def test_bad_total_or_repeated_physical_piece(self):
        raw = (SAMPLES / 'ordinary.pn').read_bytes()
        with self.assertRaisesRegex(RibbonError, 'seal totals differ'):
            scan([raw[:-2] + b'\x02\x00'])
        piece = pin(7, 1, 20, 10, '归巢')
        with self.assertRaisesRegex(RibbonError, 'already printed'):
            scan([ribbon([piece, piece])])

    def test_capacity_and_text_length_guards(self):
        reader = Ribbon(capacity=3)
        reader.feed(b'PN1')
        with self.assertRaisesRegex(RibbonError, 'input limit'):
            reader.feed(b'M')
        with self.assertRaisesRegex(RibbonError, 'text length'):
            scan([b'PN1M\x00'])

    def test_every_two_cut_positions_preserve_swap_distinction(self):
        paired = (SAMPLES / 'paired.pn').read_bytes()
        swapped = (SAMPLES / 'swapped.pn').read_bytes()
        typical, alternate = scan([paired]), scan([swapped])
        self.assertEqual(typical['pins'], alternate['pins'])
        self.assertEqual(typical['seal'], alternate['seal'])
        self.assertNotEqual(typical['sha256'], alternate['sha256'])
        for payload, result in ((paired, typical), (swapped, alternate)):
            for first in range(len(payload) + 1):
                for second in range(first, len(payload) + 1):
                    self.assertEqual(scan([payload[:first], payload[first:second], payload[second:]]), result)

    def test_incomplete_amount_does_not_become_annotation(self):
        raw = (SAMPLES / 'paired.pn').read_bytes()
        record = scan([raw])['annotations'][3]
        before_total = record['span'][1] - 1
        reader = Ribbon()
        reader.feed(raw[:before_total])
        progress = reader.progress()
        self.assertEqual(progress['part'], 'K')
        self.assertEqual(progress['remaining_field'], 1)
        self.assertEqual(progress['complete_records'], 5)
        reader.feed(raw[before_total:])
        self.assertEqual(reader.finish()['annotations'][3], record)
