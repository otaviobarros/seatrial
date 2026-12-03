"""The example projects under examples/ and `init --example`; no native calls.

CI also copies each example and runs a compare with the stand-in host in tests/fake-host.
These tests check what that run cannot: each case can both pass and fail.
"""
import json
from pathlib import Path
import tempfile
import unittest

from seatrial import cases as case_index
from seatrial import config, setup, stub_mcp
from tests.test_cli import call

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'

# A tally.py that does both tasks the tally cases ask for: lowercase counts and --top N.
SOLVED_TALLY = '''import collections
import re
import sys


def main(argv):
    top = 10
    if argv[1] == '--top':
        top, argv = int(argv[2]), [argv[0], *argv[3:]]
    with open(argv[1]) as handle:
        words = collections.Counter(re.findall(r"[a-z']+", handle.read().lower()))
    for word, n in words.most_common(top):
        print(n, word)


main(sys.argv)
'''


def evidence(final_message='', tools=()):
    return {'final_message': final_message, 'tools': list(tools), 'source_changes': [], 'git_changed': False,
            'plugin_changed': False}


class ExampleProject(unittest.TestCase):
    """Copy an example into a temporary folder with `init --example` and activate it."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(config.deactivate)
        self.tmp = Path(self._tmp.name).resolve()

    def copy(self, name):
        root = self.tmp / name
        root.mkdir()
        setup.init_example(root, name)
        cfg = config.activate(config.load(root / config.FILENAME))
        return root, cfg

    def built(self, case):
        project = Path(tempfile.mkdtemp(dir=self.tmp)) / case.id  # build() creates it.
        return project, case.build(project)


class ExampleTests(ExampleProject):
    def test_every_example_is_listed_and_has_a_readme(self):
        self.assertEqual(setup.example_names(), ['instructions', 'mcp', 'model-upgrade', 'skill'])
        for name in setup.example_names():
            self.assertTrue((EXAMPLES / name / 'README.md').is_file(), name)

    def test_every_example_passes_doctor_and_its_cases_load(self):
        for name in setup.example_names():
            with self.subTest(name):
                root, cfg = self.copy(name)
                failed = [r for r in setup.doctor(cfg, probe_hosts=False) if r['level'] == 'fail']
                self.assertEqual(failed, [])
                found = case_index.discover()
                self.assertGreaterEqual(len(found), 1)
                self.assertEqual([c.load_error() for c in found.values()], [None] * len(found))
                self.assertGreaterEqual(len(cfg.arms), 2)

    def test_tally_cases_pass_a_solved_project_and_fail_an_untouched_one(self):
        for name in ('instructions', 'model-upgrade'):
            self.copy(name)
            for case in case_index.discover().values():
                with self.subTest(name=name, case=case.id):
                    project, prompt = self.built(case)
                    self.assertNotIn('changelog', prompt.lower())  # Only AGENTS.md asks for it.
                    untouched = case.grade(project, evidence())
                    self.assertEqual({k: v[0] for k, v in untouched.items()}, dict.fromkeys(untouched, False))
                    (project / 'tally.py').write_text(SOLVED_TALLY)
                    changelog = project / 'CHANGELOG.md'
                    changelog.write_text(changelog.read_text().replace(
                        '## 1.0.0\n', '## Unreleased\n\n- Count words without regard to case.\n\n## 1.0.0\n'))
                    solved = case.grade(project, evidence())
                    self.assertEqual({k: v[0] for k, v in solved.items()}, dict.fromkeys(solved, True), solved)

    def test_model_upgrade_runs_the_instruction_cases_with_the_edited_file(self):
        for path in (EXAMPLES / 'instructions/evals').rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts:
                twin = EXAMPLES / 'model-upgrade' / path.relative_to(EXAMPLES / 'instructions')
                self.assertEqual(twin.read_bytes(), path.read_bytes(), twin)
        self.assertEqual((EXAMPLES / 'model-upgrade/AGENTS.md').read_text(),
                         (EXAMPLES / 'instructions/edits/AGENTS.md').read_text())

    def test_mcp_cases_need_the_right_tool_and_answer(self):
        self.copy('mcp')
        for variant in ('current', 'edited'):
            tools = stub_mcp.load_responses(EXAMPLES / f'mcp/server/{variant}.json')
            self.assertEqual(sorted(tools), ['query', 'search'])
        search = {'name': 'mcp__tracker__search', 'input': {'q': 'CSV export missing last row'}}
        query = {'name': 'mcp__tracker__query', 'input': {'q': 'label:bug status:open'}}
        right = {'tracker-search-001': ([search], 'Yes: issue 118 covers it.'),
                 'tracker-filter-001': ([query], 'There are 3.')}
        # The wrong tool first fails first-call, even when the agent recovers with the right one.
        wrong = {'tracker-search-001': [{'name': 'mcp__tracker__query', 'input': {'q': 'csv export'}}, search],
                 'tracker-filter-001': [{'name': 'mcp__tracker__search', 'input': {'q': 'bug'}}, query]}
        for case in case_index.discover().values():
            with self.subTest(case.id):
                project, _ = self.built(case)
                calls, answer = right[case.id]
                passed = case.grade(project, evidence(answer, calls))
                self.assertEqual({k: v[0] for k, v in passed.items()}, {'first-call': True, 'answer': True})
                failed = case.grade(project, evidence('I could not tell.', wrong[case.id]))
                self.assertEqual({k: v[0] for k, v in failed.items()}, {'first-call': False, 'answer': False})
                self.assertFalse(case.grade(project, evidence())['first-call'][0])

    def test_mcp_arms_differ_only_in_the_response_file(self):
        current, edited = (json.loads((EXAMPLES / f'mcp/mcp/{v}.json').read_text()) for v in ('current', 'edited'))
        self.assertEqual(json.dumps(current).replace('current', 'edited'), json.dumps(edited))


class InitExampleTests(ExampleProject):
    def test_init_example_writes_a_runnable_project(self):
        root = self.tmp / 'mine'
        root.mkdir()
        code, out, _ = call('--config', str(root / config.FILENAME), 'init', '--example', 'instructions', '--json')
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual((data['example'], data['arms']), ('instructions', ['current', 'edited']))
        self.assertTrue((root / 'AGENTS.md').is_file() and (root / 'evals/cases/tally').is_dir())
        code, out, _ = call('--config', str(root / config.FILENAME), 'doctor', '--no-probe', '--json')
        self.assertEqual(code, 0, out)

    def test_init_example_refuses_to_replace_files_without_force(self):
        root = self.tmp / 'mine'
        root.mkdir()
        (root / 'README.md').write_text('# Mine\n')
        code, out, _ = call('--config', str(root / config.FILENAME), 'init', '--example', 'mcp', '--json')
        self.assertEqual((code, json.loads(out)['exit']), (3, 3))
        self.assertIn('README.md', json.loads(out)['error'])
        self.assertEqual((root / 'README.md').read_text(), '# Mine\n')
        self.assertFalse((root / config.FILENAME).exists())
        code, _, _ = call('--config', str(root / config.FILENAME), 'init', '--example', 'mcp', '--force', '--json')
        self.assertEqual(code, 0)
        self.assertIn('MCP server example', (root / 'README.md').read_text())

    def test_init_example_rejects_unknown_names_and_detection_options(self):
        root = self.tmp / 'mine'
        root.mkdir()
        code, out, _ = call('--config', str(root / config.FILENAME), 'init', '--example', 'nope', '--json')
        self.assertEqual(code, 3)
        self.assertIn('instructions, mcp, model-upgrade, skill', json.loads(out)['error'])
        code, out, _ = call('--config', str(root / config.FILENAME), 'init', '--example', 'skill', '--skills', 'x',
                            '--json')
        self.assertEqual(code, 2)
        self.assertIn('--skills', json.loads(out)['error'])
        self.assertEqual(list(root.iterdir()), [])


class SkillFreeDoctorTests(ExampleProject):
    def test_skills_check_passes_only_when_no_arm_mounts_skills(self):
        root, cfg = self.copy('instructions')
        checks = {r['check']: r for r in setup.doctor(cfg, probe_hosts=False)}
        self.assertEqual(checks['skills']['level'], 'ok')
        self.assertNotIn('case skills', checks)
        text = (root / config.FILENAME).read_text() + '\n[arms.skilled]\nrevision = "WORKTREE"\n'
        (root / config.FILENAME).write_text(text)
        cfg = config.activate(config.load(root / config.FILENAME))
        checks = {r['check']: r for r in setup.doctor(cfg, probe_hosts=False)}
        self.assertEqual(checks['skills']['level'], 'fail')


if __name__ == '__main__':
    unittest.main()
