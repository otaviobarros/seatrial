"""Commands a case puts on the trial's PATH: wrappers, the call log, and the graders that read it."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from seatrial import cases, checks, hosts, shims
from seatrial.ports import validate_evidence
from tests.test_cases import GOOD_TOML, write_case
from tests.test_runner import Fake, FakeProject

# A fake agent that runs seatrial twice through the shell, as an agent's shell tool would.
SHELL_AGENT = '''import json, subprocess, sys
commands = ['seatrial --version', 'seatrial no-such-command']
for command in commands:
    subprocess.run(command, shell=True, capture_output=True)
json.dump({'final': 'done', 'commands': commands}, open(sys.argv[1], 'w'))
'''

SHIM_PY = '''from seatrial.checks import cli_ran, init_repo


def build(project):
    init_repo(project)
    return 'Show the version.'


def grade(project, evidence):
    return {'behavior': cli_ran(evidence, 'seatrial', r'^--version$'),
            'preserved': cli_ran(evidence, 'seatrial', 'no-such-command', exit=2)}
'''


class ShellFake(Fake):
    agent = SHELL_AGENT

    def command(self, trial):
        return [sys.executable, '-c', self.agent, str(trial.trace), trial.prompt]


class WrapperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.project = self.tmp / 'project'
        self.project.mkdir()

    def run_in(self, folder, *argv):
        env = shims.on_path({'PATH': os.environ['PATH'], 'HOME': str(self.tmp)}, folder)
        return subprocess.run(list(argv), cwd=self.project, env=env, capture_output=True, text=True)

    def test_seatrial_runs_this_seatrial_and_every_call_is_logged_with_its_exit_status(self):
        folder = shims.install(self.tmp / 'trial', self.project, ['seatrial'])
        from seatrial import __version__
        done = self.run_in(folder, 'seatrial', '--version')
        self.assertEqual((done.returncode, done.stdout.strip()), (0, f'seatrial {__version__}'))
        self.assertEqual(self.run_in(folder, 'sh', '-c', 'seatrial bogus').returncode, 2)
        calls = shims.collect(self.project)
        self.assertEqual([(c['args'], c['exit'], c['cwd']) for c in calls],
                         [(['--version'], 0, '.'), (['bogus'], 2, '.')])
        self.assertFalse(folder.is_relative_to(self.project))

    def test_other_names_wrap_the_command_on_path(self):
        folder = shims.install(self.tmp / 'trial', self.project, ['git'])
        self.assertEqual(self.run_in(folder, 'git', '--version').returncode, 0)
        self.assertEqual(shims.collect(self.project)[0]['name'], 'git')
        with self.assertRaises(ValueError):
            shims.install(self.tmp / 'other', self.project, ['no-such-tool-here'])

    def test_a_project_reached_through_a_symlink_logs_a_relative_cwd(self):
        link = self.tmp / 'link'
        link.symlink_to(self.project)
        folder = shims.install(self.tmp / 'trial', link, ['git'])
        env = shims.on_path({'PATH': os.environ['PATH'], 'HOME': str(self.tmp)}, folder)
        subprocess.run(['git', '--version'], cwd=self.project, env=env, capture_output=True)
        self.assertEqual(shims.collect(link)[0]['cwd'], '.')

    def test_a_symlinked_command_is_started_by_its_own_name(self):
        bin_ = self.tmp / 'tools'
        bin_.mkdir()
        real = bin_ / 'multi'
        real.write_text('#!/bin/sh\necho "$(basename "$0")"\n')
        real.chmod(0o755)
        (bin_ / 'node').symlink_to(real)
        self.assertEqual(shims.target('node', str(bin_)), ([str(bin_ / 'node')], None))
        folder = shims.install(self.tmp / 'trial', self.project, ['node'], path=str(bin_))
        self.assertEqual(self.run_in(folder, 'node').stdout.strip(), 'node')

    def test_a_command_that_removes_its_working_folder_is_still_logged(self):
        scratch = self.project / 'scratch'
        scratch.mkdir()
        folder = shims.install(self.tmp / 'trial', self.project, ['rmdir'])
        env = shims.on_path({'PATH': os.environ['PATH'], 'HOME': str(self.tmp)}, folder)
        done = subprocess.run(['rmdir', str(scratch)], cwd=scratch, env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([(c['name'], c['exit'], c['cwd']) for c in shims.collect(self.project)], [('rmdir', 0, '')])

    def test_case_toml_validates_cli_names(self):
        root = self.tmp / 'cases'
        good = write_case(root, GOOD_TOML + 'cli = ["seatrial"]\n')
        self.assertEqual(cases.parse(good, root).cli, ['seatrial'])
        bad = write_case(root, GOOD_TOML.replace('demo-001', 'demo-002') + 'cli = ["rm -rf"]\n', name='demo-002')
        with self.assertRaisesRegex(ValueError, 'cli names'):
            cases.parse(bad, root)


class GraderTests(unittest.TestCase):
    evidence = {'cli_calls': [{'name': 'seatrial', 'args': ['init', '--json'], 'cwd': '.', 'exit': 0},
                              {'name': 'seatrial', 'args': ['check', '--dry-run'], 'cwd': '.', 'exit': 3}]}

    def test_cli_ran_needs_the_exit_status(self):
        self.assertTrue(checks.cli_ran(self.evidence, 'seatrial', '^init')[0])
        passed, note = checks.cli_ran(self.evidence, 'seatrial', '^check')
        self.assertFalse(passed)
        self.assertIn('-> 3', note)
        self.assertTrue(checks.cli_ran(self.evidence, 'seatrial', '^check', exit=3)[0])
        self.assertTrue(checks.cli_ran(self.evidence, 'seatrial', '^check', exit=None)[0])
        self.assertEqual(checks.cli_ran({}, 'seatrial')[1], 'no cli_calls: add cli = ["seatrial"] to case.toml')
        self.assertEqual(len(checks.cli_calls(self.evidence, 'seatrial')), 2)

    def test_evidence_validation_checks_the_shape(self):
        from seatrial.ports import new_evidence
        found = new_evidence() | {'cli_calls': [{'name': 'x', 'args': [], 'cwd': '.', 'exit': 'zero'}]}
        self.assertTrue(any('cli_calls' in p for p in validate_evidence(found)))


class TrialTests(FakeProject, unittest.TestCase):
    def setUp(self):
        super().setUp()
        toml = GOOD_TOML.replace('demo-001', 'demo-003') + 'hosts = ["fake"]\ncli = ["seatrial"]\n'
        write_case(self.cfg.cases, toml, SHIM_PY, name='demo-003')
        fake = ShellFake()
        patch = mock.patch.object(hosts, 'get', lambda name: fake)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_trial_logs_the_seatrial_calls_into_evidence(self):
        ok, out = self.cli('run', '--case', 'demo-003', '--n', '1', '--json')
        self.assertTrue(ok, out)
        result = json.loads(out)
        arm = result['summary']['cases']['demo-003']['hosts']['fake']['arms']['run']
        self.assertEqual(arm['assertion_passes'], {'behavior': 1, 'preserved': 1})
        evidence = json.loads(next(Path(result['run_dir']).glob('trials/*/evidence.json')).read_text())
        self.assertEqual([(c['args'], c['exit']) for c in evidence['cli_calls']],
                         [(['--version'], 0), (['no-such-command'], 2)])
        self.assertEqual(evidence['source_changes'], [])

    def calls_after(self, commands):
        agent = SHELL_AGENT.replace("['seatrial --version', 'seatrial no-such-command']", repr(commands))
        self.assertNotEqual(agent, SHELL_AGENT, 'the agent script no longer has the commands line to replace')
        ShellFake.agent = agent
        self.addCleanup(setattr, ShellFake, 'agent', SHELL_AGENT)
        ok, out = self.cli('run', '--case', 'demo-003', '--n', '1', '--json')
        self.assertTrue(ok, out)
        evidence = json.loads(next(Path(json.loads(out)['run_dir']).glob('trials/*/evidence.json')).read_text())
        return [(c['args'], c['exit']) for c in evidence['cli_calls']]

    def test_an_agent_that_deletes_the_scratch_folder_keeps_its_logged_calls(self):
        found = self.calls_after(['seatrial --version', 'seatrial no-such-command', 'rm -rf .scratch'])
        self.assertEqual(found, [(['--version'], 0), (['no-such-command'], 2)])

    def test_calls_after_the_scratch_folder_was_deleted_follow_the_kept_ones(self):
        found = self.calls_after(['seatrial --version', 'rm -rf .scratch', 'seatrial no-such-command'])
        self.assertEqual(found, [(['--version'], 0), (['no-such-command'], 2)])


if __name__ == '__main__':
    unittest.main()
