from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from json import loads
from unittest import TestCase

from pinmarket.__main__ import main, query
from pinmarket.probes import data, replay, timing


class TestCLI(TestCase):
    def test_demo_outputs_real_printed_slip(self):
        stream = StringIO()
        with redirect_stdout(stream):
            self.assertEqual(main(['demo']), 0)
        receipt = loads(stream.getvalue())
        self.assertTrue(receipt['reopened'])
        self.assertEqual(receipt['seller_due'], 600)
        self.assertIn('CHANGE 0', receipt['slip']['lines'])

    def test_rule_rejects_duplicate_query_arguments(self):
        with self.assertRaisesRegex(ValueError, 'distinct'):
            query(['pin=1', 'pin=2'])

    def test_probe_is_local_seeded_and_chunk_stable(self):
        target = data(27, 36)
        data(90, 51)
        self.assertEqual(target, data(27, 36))
        self.assertNotEqual(target, data(27, 37))
        result = replay(31, 19, 82)
        self.assertEqual(result['identical'], 19)
        self.assertEqual(timing(22, 13, 2)['pins'], 22)

    def test_bad_limit_has_machine_readable_error(self):
        errors = StringIO()
        with redirect_stderr(errors):
            self.assertEqual(main(['fuzz', '--rows', '512']), 2)
        self.assertIn('pins per tape', loads(errors.getvalue())['error'])
