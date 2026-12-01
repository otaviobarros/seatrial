"""MCP servers attached to an arm with `mcp = "<path>"` under [arms.<name>]."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from seatrial import arm_mcp, cli, config, hosts
from seatrial.checks import commit_all
from seatrial.ports import Trial, mcp_servers
from tests.test_runner import Fake, FakeProject

# The example from docs/configuration.md: the bundled stub server serves the arm's tools.
EXAMPLE = {'mcpServers': {'tracker': {
    'command': '${SEATRIAL_PYTHON}',
    'args': ['-I', '${SEATRIAL_STUB_MCP}', 'tracker', 'evals/mcp/tracker.json', '${SEATRIAL_MCP_LOG}']}}}
RESPONSES = {'get_issue': {'description': 'Read one issue.',
                           'input_schema': {'type': 'object', 'properties': {'id': {'type': 'string'}}},
                           'responses': [{'match': {'id': '^42$'}, 'result': {'title': 'Login fails'}}]}}
ARMS = '''
[arms.with-server]
revision = "WORKTREE"
mcp = "evals/mcp.json"

[arms.without-server]
revision = "WORKTREE"
mcp = false
'''


def call_tools(command, args, env, calls):
    """Start one MCP server, as a host would, and send it tool calls; return the results."""
    messages = [{'jsonrpc': '2.0', 'id': 0, 'method': 'initialize', 'params': {}}]
    messages += [{'jsonrpc': '2.0', 'id': i + 1, 'method': 'tools/call', 'params': {'name': n, 'arguments': a}}
                 for i, (n, a) in enumerate(calls)]
    done = subprocess.run([command, *args], input=''.join(json.dumps(m) + '\n' for m in messages),
                          capture_output=True, text=True, env=env, timeout=30)
    return [json.loads(line) for line in done.stdout.splitlines()][1:], done


class Caller(Fake):
    """A fake host that loads its MCP servers and calls get_issue on each, as an agent would."""
    supports_mcp = True
    seen = {}

    def collect(self, trial):
        evidence = super().collect(trial)
        servers = mcp_servers(trial)
        self.seen[str(trial.directory)] = sorted(servers)
        evidence['tools'] = []
        for name, (command, args, _) in servers.items():
            call_tools(command, args, self.environment(trial, os.environ), [('get_issue', {'id': '42'})])
            evidence['tools'].append({'name': f'mcp__{name}__get_issue', 'input': {'id': '42'}})
        return evidence


class ArmMcpProject(FakeProject):
    def setUp(self):
        super().setUp()
        (self.root / 'evals/mcp').mkdir()
        (self.root / 'evals/mcp/tracker.json').write_text(json.dumps(RESPONSES))
        (self.root / 'evals/mcp.json').write_text(json.dumps(EXAMPLE))
        self.cfg.file.write_text(self.cfg.file.read_text() + ARMS)
        config.activate(config.load(self.cfg.file))
        self.cfg = config.current()
        self.host = Caller()
        self.host.seen = {}
        patch = mock.patch.object(hosts, 'get', lambda name: self.host)
        patch.start()
        self.addCleanup(patch.stop)

    def run_dir(self, out):
        return Path(out.split('run directory (local only): ')[1].strip())

    def usage_error(self, *argv):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err), \
                self.assertRaises(SystemExit) as raised:
            cli.main(['--no-color', '--config', str(self.cfg.file), *argv])
        self.assertEqual(raised.exception.code, cli.EXIT['usage'])
        return err.getvalue()


class ArmMcpCompareTests(ArmMcpProject, unittest.TestCase):
    def test_compare_registers_the_server_only_in_the_arm_that_sets_it(self):
        ok, out = self.cli('compare', '--base', 'without-server', '--head', 'with-server', '--case', 'demo-001',
                           '--host', 'fake', '--n', '2')
        self.assertTrue(ok, out)
        work = self.run_dir(out)
        records = [json.loads(line) for line in (work / 'records.jsonl').read_text().splitlines()]
        self.assertEqual(len(records), 4)
        for record in records:
            evidence = json.loads((Path(record['trial_dir']) / 'evidence.json').read_text())
            if record['arm'] == 'with-server':
                self.assertEqual(self.host.seen[record['trial_dir']], ['tracker'])
                self.assertEqual(evidence['tools'], [{'name': 'mcp__tracker__get_issue', 'input': {'id': '42'},
                                                      'server': 'tracker'}])
                self.assertEqual([(c['server'], c['tool'], c['matched']) for c in evidence['mcp_calls']],
                                 [('tracker', 'get_issue', True)])
            else:
                self.assertEqual(self.host.seen[record['trial_dir']], [])
                self.assertNotIn('mcp_calls', evidence)
        summary = json.loads((work / 'summary.json').read_text())
        self.assertEqual(summary['setups']['with-server']['mcp'], 'evals/mcp.json')
        self.assertIs(summary['setups']['without-server']['mcp'], False)
        self.assertRegex(summary['revisions']['with-server']['mcp'], '^[0-9a-f]{64}$')
        self.assertNotIn('mcp', summary['revisions']['without-server'])
        self.assertEqual(summary['label'], 'a/b')  # The same skill files, but only one arm has servers.
        copy = work / 'p1-mcp/repo'
        self.assertTrue((copy / 'evals/mcp/tracker.json').is_file())
        self.assertFalse((copy / 'evals/cases').exists())  # Graders never reach a server's copy.
        self.assertFalse((copy / config.FILENAME).exists())
        rows = json.loads(self.cli('trend', '--json')[1])
        self.assertEqual({r['arm']: r['mcp'] for r in rows}, {'with-server': summary['revisions']['with-server']['mcp'],
                                                               'without-server': None})

    def test_dry_run_prints_the_mcp_file(self):
        ok, out = self.cli('compare', '--base', 'without-server', '--head', 'with-server', '--case', 'demo-001',
                           '--host', 'fake', '--n', '1', '--dry-run')
        self.assertTrue(ok, out)
        self.assertIn('arm with-server: revision=WORKTREE mcp=evals/mcp.json', out)
        self.assertIn('arm without-server: revision=WORKTREE\n', out)

    def test_a_server_file_change_changes_the_identity_and_trend_marks_it(self):
        argv = ('run', '--rev', 'with-server', '--case', 'demo-001', '--host', 'fake', '--n', '1')
        self.assertTrue(self.cli(*argv)[0])
        self.assertTrue(self.cli(*argv)[0])
        changed = dict(RESPONSES, list_issues={'responses': [{'result': []}]})
        (self.root / 'evals/mcp/tracker.json').write_text(json.dumps(changed))
        self.assertTrue(self.cli(*argv)[0])
        rows = json.loads(self.cli('trend', '--json', '--arm', 'with-server')[1])
        self.assertEqual([[c['field'] for c in r['changes']] for r in rows], [[], [], ['mcp']])

    def test_a_committed_revision_reads_the_file_and_servers_at_that_revision(self):
        commit_all(self.root, 'Add the tracker server')
        (self.root / 'evals/mcp.json').write_text('not json')
        self.cfg.file.write_text(self.cfg.file.read_text() + '\n[arms.committed]\nrevision = "HEAD"\n'
                                 'mcp = "evals/mcp.json"\n')
        ok, out = self.cli('run', '--rev', 'committed', '--case', 'demo-001', '--host', 'fake', '--n', '1')
        self.assertTrue(ok, out)
        record = json.loads((self.run_dir(out) / 'records.jsonl').read_text())
        self.assertEqual(self.host.seen[record['trial_dir']], ['tracker'])
        self.assertIn("arm 'with-server': mcp 'evals/mcp.json'", self.usage_error(
            'run', '--rev', 'with-server', '--case', 'demo-001', '--host', 'fake', '--dry-run'))

    def test_a_name_shared_with_a_case_stub_is_a_usage_error_and_doctor_reports_it(self):
        directory = self.cfg.cases / 'demo' / 'demo-001'
        (directory / 'tracker.json').write_text(json.dumps(RESPONSES))
        toml = directory / 'case.toml'
        toml.write_text(toml.read_text() + '[[mcp]]\nname = "tracker"\nresponses = "tracker.json"\n')
        err = self.usage_error('run', '--rev', 'with-server', '--case', 'demo-001', '--host', 'fake', '--dry-run')
        self.assertIn('MCP server tracker has the name of a [[mcp]] stub in case demo-001', err)
        self.assertTrue(self.cli('run', '--rev', 'without-server', '--case', 'demo-001', '--host', 'fake',
                                 '--dry-run')[0])
        self.assertIn('with-server: server tracker has the name of a [[mcp]] stub in case demo-001',
                      self.cli('doctor', '--no-probe')[1])

    def test_a_variable_missing_from_pass_env_is_a_usage_error_and_doctor_reports_it(self):
        example = json.loads(json.dumps(EXAMPLE))
        example['mcpServers']['tracker']['env'] = {'TRACKER_TOKEN': '${TRACKER_TOKEN}'}
        (self.root / 'evals/mcp.json').write_text(json.dumps(example))
        argv = ('run', '--rev', 'with-server', '--case', 'demo-001', '--host', 'fake', '--n', '1')
        self.assertIn('server tracker reads TRACKER_TOKEN, which [run] pass_env does not list',
                      self.usage_error(*argv))
        self.assertIn('with-server: server tracker reads TRACKER_TOKEN, which [run] pass_env does not list',
                      self.cli('doctor', '--no-probe')[1])
        self.cfg.file.write_text(self.cfg.file.read_text().replace('[run]\n', '[run]\npass_env = ["TRACKER_*"]\n'))
        with mock.patch.dict(os.environ):
            os.environ.pop('TRACKER_TOKEN', None)
            self.assertIn('with-server: server tracker reads TRACKER_TOKEN, which is not set here',
                          self.cli('doctor', '--no-probe')[1])
            os.environ['TRACKER_TOKEN'] = 'token'
            self.assertIn('with-server (tracker)', self.cli('doctor', '--no-probe')[1])
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            os.environ.pop('TRACKER_TOKEN', None)
            code = cli.main(['--no-color', '--config', str(self.cfg.file), *argv])
        self.assertNotEqual(code, 0)
        self.assertIn('arm MCP servers read unset variables: TRACKER_TOKEN', out.getvalue() + err.getvalue())
        self.assertFalse(self.cfg.state.exists() and any(self.cfg.state.glob('*/records.jsonl')))

    def test_a_host_without_mcp_support_is_a_usage_error(self):
        self.host.supports_mcp = False
        self.assertIn('fake does not support MCP servers (arm with-server', self.usage_error(
            'run', '--rev', 'with-server', '--case', 'demo-001', '--host', 'fake', '--dry-run'))


class ArmMcpConfigTests(unittest.TestCase):
    def test_arm_mcp_values_are_validated(self):
        from seatrial import arms
        self.assertEqual(arms.validate({'a': {'revision': 'HEAD', 'mcp': False}}, 'x')['a']['mcp'], False)
        for value in (True, '', 3):
            with self.subTest(value=value), self.assertRaisesRegex(config.ConfigError, 'arms.a.mcp must be'):
                arms.validate({'a': {'revision': 'HEAD', 'mcp': value}}, 'x')
        self.assertEqual(arms.fields({'revision': 'HEAD', 'mcp': False}), {'revision': 'HEAD'})

    def test_parse_names_the_first_problem(self):
        cases = {'{}': 'must be a JSON object whose "mcpServers"',
                 '{"mcpServers": {"Docs": {"command": "x"}}}': 'names start with a lowercase letter',
                 '{"mcpServers": {"a__b": {"command": "x"}}}': 'names start with a lowercase letter',
                 '{"mcpServers": {"docs": {"url": "https://x"}}}': r"unknown keys \['url'\]",
                 '{"mcpServers": {"docs": {"type": "http", "command": "x"}}}': 'type must be "stdio"',
                 '{"mcpServers": {"docs": {"args": []}}}': 'command must be a non-empty string',
                 '{"mcpServers": {"docs": {"command": "x", "args": "y"}}}': 'args must be a list of strings',
                 '{"mcpServers": {"docs": {"command": "x", "env": {"A": 1}}}}': 'env must map'}
        for text, message in cases.items():
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                arm_mcp.parse(text, 'f')
        server = arm_mcp.parse('{"mcpServers": {"docs": {"command": "${BIN}", "args": ["${SEATRIAL_STUB_MCP}"], '
                               '"env": {"T": "${TOKEN}", "MODE": "test"}}}}', 'f')['docs']
        self.assertEqual(arm_mcp.references(server), ['BIN', 'TOKEN'])


class LauncherTests(unittest.TestCase):
    def test_launcher_runs_the_server_from_the_copy_with_expanded_variables(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / 'repo'
            (repo / 'servers').mkdir(parents=True)
            (repo / 'servers/tracker.json').write_text(json.dumps(RESPONSES))
            server = {'command': '${SEATRIAL_PYTHON}',
                      'args': ['-I', '${SEATRIAL_STUB_MCP}', '${SERVER_NAME}', 'servers/tracker.json',
                               '${SEATRIAL_MCP_LOG}'], 'env': {}}
            (root / 'servers.json').write_text(json.dumps({'cwd': str(repo), 'servers': {'tracker': server}}))
            trial = Trial(root / 'trial', root / 'project', None, '', 'm', 'low', 60,
                          servers=[{'name': 'tracker', 'spec': str(root / 'servers.json'), 'forward': ['SERVER_NAME']}])
            command, args, forward = mcp_servers(trial)['tracker']
            self.assertEqual(forward, ('SERVER_NAME',))
            env = {'PATH': os.environ.get('PATH', ''), 'SERVER_NAME': 'tracker'}
            results, _ = call_tools(command, args, env, [('get_issue', {'id': '42'})])
            self.assertEqual(results[0]['result']['structuredContent'], {'title': 'Login fails'})
            log = arm_mcp.log_path(trial, 'tracker').read_text().splitlines()
            self.assertEqual(json.loads(log[0])['tool'], 'get_issue')
            results, done = call_tools(command, args, {'PATH': os.environ.get('PATH', '')}, [])
            self.assertNotEqual(done.returncode, 0)
            self.assertIn('${SERVER_NAME} is not set in the trial environment', done.stderr)


if __name__ == '__main__':
    unittest.main()
