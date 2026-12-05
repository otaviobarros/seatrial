"""`seatrial preregister`: lock cases and the plan, then detect any change to a locked case."""
import contextlib
import io
import json
import unittest

from seatrial import cli
from tests.test_runner import FakeProject


class PreregistrationTests(FakeProject, unittest.TestCase):
    def prereg(self, *argv):
        ok, out = self.cli('preregister', '--json', *argv)
        return ok, json.loads(out)

    def test_lock_then_verify_then_detect_a_grader_change(self):
        ok, data = self.prereg('--claim', 'demo-001', '--note', 'demo-001 should improve')
        self.assertTrue(ok, data)
        path = self.cfg.cases.parent / 'preregistration.json'
        self.assertEqual(data['file'], str(path))
        self.assertEqual({c: e['role'] for c, e in data['cases'].items()}, {'demo-001': 'claim', 'demo-002': 'guard'})
        self.assertEqual((data['plan']['claim_n'], data['plan']['guard_n'], data['plan']['correction']), (10, 5, 'holm'))
        self.assertEqual(set(data['cases']['demo-001']['identity']), {'version', 'grader_sha256', 'fixture_sha256'})
        ok, found = self.prereg('--verify')
        self.assertTrue(ok, found)
        self.assertEqual((found['changed'], found['missing']), ([], []))
        grader = self.cfg.cases / 'demo/demo-002/case.py'
        grader.write_text(grader.read_text() + '\n# tuned\n')
        ok, found = self.prereg('--verify')
        self.assertFalse(ok)
        self.assertEqual(found['changed'], [{'case': 'demo-002', 'role': 'guard', 'fields': ['grader_sha256']}])

    def test_a_locked_file_is_replaced_only_with_a_reason_and_keeps_the_amendment(self):
        self.assertTrue(self.prereg('--claim', 'demo-001')[0])
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            self.prereg('--claim', 'demo-002')
        ok, data = self.prereg('--claim', 'demo-002', '--reason', 'demo-001 was a typo')
        self.assertTrue(ok, data)
        self.assertEqual(data['amendments'][0]['reason'], 'demo-001 was a typo')
        self.assertEqual(data['amendments'][0]['cases'], ['demo-001', 'demo-002'])

    def test_an_amendment_keeps_the_note_and_what_it_replaced(self):
        self.assertTrue(self.prereg('--claim', 'demo-001', '--note', 'demo-001 should improve')[0])
        ok, data = self.prereg('--claim', 'demo-002', '--guard-n', '3', '--reason', 'typo')
        self.assertTrue(ok, data)
        self.assertEqual(data['note'], 'demo-001 should improve')
        before = data['amendments'][0]['before']
        self.assertEqual({c: e['role'] for c, e in before['cases'].items()}, {'demo-001': 'claim', 'demo-002': 'guard'})
        self.assertEqual(before['plan']['guard_n'], 5)

    def test_a_file_in_a_new_folder_is_written(self):
        path = self.root / 'locks' / 'prereg.json'
        ok, data = self.prereg('--claim', 'demo-001', '--file', str(path))
        self.assertTrue(ok, data)
        self.assertTrue(path.is_file())

    def test_a_claim_must_be_selected(self):
        with self.assertRaises(SystemExit) as stopped, contextlib.redirect_stdout(io.StringIO()):
            self.prereg('--case', 'demo-001', '--claim', 'demo-002')
        self.assertEqual(stopped.exception.code, cli.EXIT['usage'])


if __name__ == '__main__':
    unittest.main()
