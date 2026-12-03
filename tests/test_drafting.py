"""new-case --from-commit: cases drafted from a real commit, checked with no model calls."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from seatrial import casecheck, cases, checks, cli, drafting
from seatrial.checks import git
from tests.support import ProjectCase

CALC = 'def add(a, b):\n    return a + b\n'
CALC_SUB = CALC + '\n\ndef sub(a, b):\n    return a - b\n'
TEST = '''import unittest

from calc import sub


class SubTests(unittest.TestCase):
    def test_sub(self):
        self.assertEqual(sub(5, 3), 2)
'''
MESSAGE = '''feat: add sub() to calc, which subtracts its second argument from the first (#12)

Callers need the difference of two numbers.

Co-Authored-By: Someone <someone@example.com>
'''


class DraftTests(ProjectCase, unittest.TestCase):
    layout = 'skills'

    def commit(self, files, message):
        for rel, text in files.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(text)
        git(self.root, 'add', '.')
        git(self.root, 'commit', '--quiet', '-m', message)
        return git(self.root, 'rev-parse', 'HEAD')

    def seed(self):
        self.commit({'calc.py': CALC, 'AGENTS.md': '# Rules\n'}, 'feat: calc')
        return self.commit({'calc.py': CALC_SUB, 'tests/test_calc.py': TEST, 'AGENTS.md': '# Rules\nMore.\n',
                            'skills/demo/SKILL.md': '---\nname: demo\ndescription: Demo.\n---\nChanged.\n'},
                           MESSAGE)

    def test_a_drafted_case_fails_on_the_parent_and_passes_on_the_commit(self):
        sha = self.seed()
        drafted = drafting.draft(self.cfg, 'HEAD', 'agent')
        self.assertEqual(drafted['commit'], sha)
        self.assertEqual(drafted['tests'], ['tests/test_calc.py'])
        self.assertEqual(drafted['command'], 'python3 -m unittest tests/test_calc.py')
        self.assertEqual(drafted['case'], 'agent-add-sub-to-calc-001')
        case = cases.discover()[drafted['case']]
        self.assertEqual((case.trigger, case.primary), ('auto', 'tests-pass'))
        result = casecheck.check(case)
        self.assertTrue(result['ok'], result)
        levels = {c['check']: c['level'] for c in result['checks']}
        self.assertEqual(levels['untouched'], 'ok')
        self.assertEqual(levels['reference'], 'ok')

    def test_the_request_is_the_message_without_trailers_number_or_type(self):
        self.assertEqual(drafting.request(MESSAGE), 'Add sub() to calc, which subtracts its second argument '
                                                    'from the first\n\nCallers need the difference of two numbers.')
        self.seed()
        drafted = drafting.draft(self.cfg, 'HEAD', 'agent')
        case = cases.discover()[drafted['case']]
        with tempfile.TemporaryDirectory() as folder:
            request = case.build(Path(folder) / 'p')
        self.assertTrue(request.startswith('Add sub() to calc'))
        self.assertTrue(request.endswith('Make this change in the repository. Do not commit.'))

    def test_the_snapshot_is_the_parent_without_setup_history_or_tests(self):
        self.seed()
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / 'p'
            left_out = checks.repo_snapshot(project, 'HEAD^')
            self.assertIn('AGENTS.md', left_out)
            self.assertIn('seatrial.toml', left_out)
            self.assertIn('skills/demo/SKILL.md', left_out)
            self.assertEqual((project / 'calc.py').read_text(), CALC)
            self.assertFalse((project / 'tests').exists())
            self.assertFalse((project / 'skills').exists())
            self.assertEqual(git(project, 'rev-list', '--count', 'HEAD'), '1')
            self.assertEqual(git(project, 'status', '--porcelain'), '')
            checks.apply_commit(project, 'HEAD')
            self.assertEqual((project / 'calc.py').read_text(), CALC_SUB)
            self.assertFalse((project / 'AGENTS.md').exists())

    def test_grading_leaves_the_project_as_the_trial_left_it(self):
        self.seed()
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / 'p'
            checks.repo_snapshot(project, 'HEAD^')
            passed, note = checks.commit_tests(project, 'HEAD', ['tests/test_calc.py'],
                                               'python3 -m unittest tests/test_calc.py')
            self.assertFalse(passed)
            self.assertIn('sub', note)
            self.assertFalse((project / 'tests').exists())

    def test_a_commit_without_tests_or_without_source_is_refused(self):
        self.commit({'calc.py': CALC_SUB}, 'feat: add sub')
        with self.assertRaisesRegex(ValueError, 'no test files'):
            drafting.draft(self.cfg, 'HEAD', 'agent')
        self.commit({'tests/test_calc.py': TEST}, 'test: cover sub')
        with self.assertRaisesRegex(ValueError, 'only tests or setup files'):
            drafting.draft(self.cfg, 'HEAD', 'agent')

    def test_named_tests_must_be_in_the_commit_and_a_command_can_be_given(self):
        self.seed()
        with self.assertRaisesRegex(ValueError, 'not added or changed'):
            drafting.draft(self.cfg, 'HEAD', 'agent', tests=['tests/test_other.py'])
        drafted = drafting.draft(self.cfg, 'HEAD', 'agent', 'agent-sub-001', 'make test', ['tests/test_calc.py'])
        self.assertEqual((drafted['case'], drafted['command']), ('agent-sub-001', 'make test'))
        self.assertIn("TEST_COMMAND = 'make test'", Path(drafted['written'][1]).read_text())

    def test_a_commit_outside_the_history_says_how_to_fetch_it(self):
        with self.assertRaisesRegex(ValueError, 'fetch-depth: 0'):
            drafting.draft(self.cfg, '0' * 40, 'agent')

    def test_the_test_command_follows_the_runner_the_repository_uses(self):
        self.seed()
        self.assertEqual(drafting.test_command(self.root, 'HEAD', ['tests/test_calc.py', 'tests/data.txt']),
                         'python3 -m unittest tests/test_calc.py')
        self.commit({'pyproject.toml': '[tool.pytest.ini_options]\n', 'src/pkg/__init__.py': ''}, 'chore: pytest')
        self.assertEqual(drafting.test_command(self.root, 'HEAD', ['tests/test_calc.py']),
                         'PYTHONPATH=src python3 -m pytest -q tests/test_calc.py')
        self.assertEqual(drafting.test_command(self.root, 'HEAD', ['a/b_test.go', 'c_test.go']), 'go test ./ ./a')
        self.assertIsNone(drafting.test_command(self.root, 'HEAD', ['web/app.test.ts']))

    def test_cli_drafts_with_json_and_refuses_test_flags_without_a_commit(self):
        self.seed()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(['--config', str(self.cfg.file), 'new-case', '--from-commit', 'HEAD', '--json'])
        self.assertEqual(code, cli.EXIT['ok'])
        data = json.loads(out.getvalue())
        self.assertEqual((data['skill'], data['tests']), ('agent', ['tests/test_calc.py']))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(['--config', str(self.cfg.file), 'new-case', '--skill', 'demo', '--id', 'demo-001', '--tests', 'tests/test_calc.py'])


if __name__ == '__main__':
    unittest.main()
