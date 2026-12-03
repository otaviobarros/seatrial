"""Setup, configuration, and the agent-facing CLI contract; no native calls."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from seatrial import cli, config, interactive, setup
from tests.support import ProjectCase, make_project
from tests.test_cases import GOOD_TOML, write_case


def call(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(['--no-color', *argv])
        except SystemExit as error:
            code = error.code
    return code, out.getvalue(), err.getvalue()


class ConfigTests(unittest.TestCase):
    def tearDown(self):
        config.deactivate()

    def test_unknown_keys_bad_layout_and_bad_limits_are_rejected(self):
        for data, reason in (({'skills': {'path': '.'}, 'extra': {}}, 'unknown keys'),
                             ({'skills': {'path': '.', 'colour': 1}}, 'skills.colour'),
                             ({'skills': {'path': '.', 'layout': 'flat'}}, 'layout'),
                             ({'skills': {'path': '.'}, 'limits': {'max_n': 0}}, 'max_n'),
                             ({'skills': {'path': '.'}, 'run': {'n': '3'}}, 'run.n must be a positive integer'),
                             ({'skills': {'path': '.'}, 'run': {'jobs': True}}, 'run.jobs'),
                             ({'skills': {'path': '.'}, 'cases': {'hosts': 'claude'}}, 'cases.hosts must be a list'),
                             ({'skills': {'path': '.'}, 'hosts': {'models': {'claude': 1}}}, 'hosts.models'),
                             ({'skills': {'path': 3}}, 'skills.path must be a string'),
                             ({}, 'path is required')):
            with self.subTest(reason=reason), self.assertRaisesRegex(config.ConfigError, reason):
                config.from_dict(data, '.')

    def test_named_arms_are_validated(self):
        skills = {'path': '.'}
        for arms, reason in (({'base': {'revision': 'main'}}, "arm name 'base'"),
                             ({'NONE': {'revision': 'main'}}, "arm name 'NONE'"),
                             ({'has space': {'revision': 'main'}}, 'arm name'),
                             ({'candidate': 'main'}, 'arms.candidate must be a table'),
                             ({'candidate': {}}, 'arms.candidate.revision is required'),
                             ({'candidate': {'revision': ''}}, 'arms.candidate.revision must be a non-empty string'),
                             ({'candidate': {'revision': 'main', 'colour': 'x'}}, 'arms.candidate.colour'),
                             ({'candidate': {'revision': 'main', 'model': 'x'}}, 'arms.candidate.model must be a table'),
                             ({'candidate': {'revision': 'main', 'model': {}}}, 'arms.candidate.model must be a table'),
                             ({'candidate': {'revision': 'main', 'model': {'claude': ''}}},
                              'arms.candidate.model must be a table')):
            with self.subTest(reason=reason), self.assertRaisesRegex(config.ConfigError, reason):
                config.from_dict({'skills': skills, 'arms': arms}, '.')
        cfg = config.from_dict({'skills': skills, 'arms': {'current': {'revision': 'main'}}}, '.')
        self.assertEqual(cfg.arms, {'current': {'revision': 'main'}})
        self.assertEqual(cfg.as_dict()['arms'], cfg.arms)

    def test_find_walks_up_and_paths_resolve_against_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / 'p'
            cfg = make_project(root)
            nested = root / 'a/b'
            nested.mkdir(parents=True)
            self.assertEqual(config.find(nested), root / config.FILENAME)
            self.assertEqual(cfg.skills, root / 'plugin')
            self.assertEqual(cfg.namespace, 'demo-plugin')


class InitTests(unittest.TestCase):
    def tearDown(self):
        config.deactivate()

    def test_init_detects_a_skills_folder_and_creates_a_runnable_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / 'greeter'
            (root / 'skills/greet').mkdir(parents=True)
            (root / 'skills/greet/SKILL.md').write_text('---\nname: greet\ndescription: Greets.\n---\n')
            code, out, _ = call('--config', str(root / config.FILENAME), 'init', '--yes', '--json')
            self.assertEqual(code, 0)
            result = json.loads(out)
            self.assertEqual((result['layout'], result['namespace'], result['skills_found']),
                             ('skills', 'greeter', ['greet']))
            code, out, _ = call('--config', str(root / config.FILENAME), 'list', '--json')
            self.assertEqual([c['id'] for c in json.loads(out)], ['greet-smoke-001'])
            code, _, err = call('--config', str(root / config.FILENAME), 'init', '--yes')
            self.assertEqual(code, cli.EXIT['config'])
            self.assertIn('--force', err)
            code, _, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--force', '--host', 'claude')
            self.assertEqual(code, 0, err)
            self.assertIn('hosts = ["claude"]', (root / config.FILENAME).read_text())
            code, out, err = call('--config', str(root / config.FILENAME), 'run', '--dry-run', '--json')
            self.assertEqual(code, 0, err)
            self.assertGreater(json.loads(out)['count'], 0)
            code, _, err = call('--config', str(root / config.FILENAME), 'compare', '--base', 'main', '--dry-run')
            self.assertEqual(code, cli.EXIT['usage'])
            self.assertIn('needs the skills folder in a Git checkout', err)

    def test_init_in_a_skills_project_writes_the_baseline_arms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / 'greeter'
            (root / 'skills/greet').mkdir(parents=True)
            (root / 'skills/greet/SKILL.md').write_text('---\nname: greet\ndescription: Greets.\n---\n')
            (root / 'AGENTS.md').write_text('# Rules\n')
            code, out, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--host', 'claude', '--json')
            self.assertEqual(code, 0, err)
            result = json.loads(out)
            self.assertEqual((result['setup'], result['arms'], result['files']),
                             ('skills', ['no-setup', 'current'], ['AGENTS.md']))
            self.assertIn('not a Git checkout', result['note'])
            text = (root / config.FILENAME).read_text()
            self.assertTrue(text.startswith('''# seatrial configuration. Paths are relative to this file.

[project]
name = "greeter"

[skills]
# The folder under evaluation. Compare mounts it from Git revisions.
path = "skills"
'''), text)
            self.assertIn('''
[arms.no-setup]
# No skills, instruction files, docs, or MCP servers.
revision = "NONE"

[arms.current]
# Skills: greet.
# Instruction files: AGENTS.md.
revision = "WORKTREE"
files = ["AGENTS.md"]
''', text)
            self.assertEqual(config.load(root / config.FILENAME).arms,
                             {'no-setup': {'revision': 'NONE'}, 'current': {'revision': 'WORKTREE', 'files': ['AGENTS.md']}})
            self.assertTrue((root / 'evals/cases/greet/greet-smoke-001/case.py').is_file())


class CommandTests(ProjectCase, unittest.TestCase):
    def run_cli(self, *argv):
        return call('--config', str(self.cfg.file), *argv)

    def test_doctor_json_reports_every_check(self):
        code, out, _ = self.run_cli('doctor', '--no-probe', '--json')
        report = json.loads(out)
        self.assertEqual(code, 0)
        self.assertTrue(report['ok'])
        checks = {c['check'] for c in report['checks']}
        self.assertTrue({'python', 'git', 'config', 'skills', 'cases', 'revisions', 'state'} <= checks)

    def test_doctor_says_user_claude_skills_cannot_load_with_either_login(self):
        config_dir = self.root / 'claude-home'
        (config_dir / 'skills' / 'personal').mkdir(parents=True)
        (config_dir / 'skills' / 'personal' / 'SKILL.md').write_text('---\nname: personal\n---\n')
        for key in ('', 'sk-test'):
            with self.subTest(api_key=bool(key)), mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(config_dir)):
                os.environ.pop('ANTHROPIC_API_KEY', None)
                if key:
                    os.environ['ANTHROPIC_API_KEY'] = key
                code, out, _ = self.run_cli('doctor', '--no-probe', '--json')
                check = next(c for c in json.loads(out)['checks'] if c['check'] == 'claude isolation')
                self.assertEqual((code, check['level']), (0, 'ok'))
                self.assertIn(f"1 user skill in {config_dir / 'skills'} cannot load", check['detail'])
                self.assertIn('Skills bundled with the Claude CLI stay visible', check['detail'])
                self.assertIn('foreign_skills in the records shows whether any ran', check['detail'])
                self.assertNotIn('may load', check['detail'])
        with mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(self.root / 'empty-home')):
            _, out, _ = self.run_cli('doctor', '--no-probe', '--json')
            self.assertNotIn('claude isolation', {c['check'] for c in json.loads(out)['checks']})

    def test_doctor_warns_that_managed_claude_skills_may_load(self):
        from seatrial.hosts import claude
        managed = self.root / 'managed' / '.claude' / 'skills'
        (managed / 'policy').mkdir(parents=True)
        (managed / 'policy' / 'SKILL.md').write_text('---\nname: policy\n---\n')
        with mock.patch.object(claude, 'managed_skills_folder', return_value=managed), \
                mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(self.root / 'empty-home')):
            _, out, _ = self.run_cli('doctor', '--no-probe', '--json')
        check = next(c for c in json.loads(out)['checks'] if c['check'] == 'claude managed skills')
        self.assertEqual(check['level'], 'warn')
        self.assertIn(f'1 managed skill in {managed} may load in Claude trials', check['detail'])
        self.assertEqual(claude.managed_skills_folder('linux'), Path('/etc/claude-code/.claude/skills'))
        self.assertIsNone(claude.managed_skills_folder('freebsd14'))

    def test_doctor_reports_instruction_files_outside_the_trial_project(self):
        from seatrial.hosts import claude, codex
        home = self.root / 'claude-home'
        home.mkdir()
        (home / 'CLAUDE.md').write_text('user memory\n')
        state = self.root / 'above' / 'state'
        state.mkdir(parents=True)
        (self.root / 'above' / 'CLAUDE.md').write_text('folder memory\n')
        managed = self.root / 'managed' / 'CLAUDE.md'
        managed.parent.mkdir()
        managed.write_text('managed memory\n')
        codex_home = self.root / 'codex-home'
        codex_home.mkdir()
        (codex_home / 'AGENTS.md').write_text('user instructions\n')
        self.cfg.file.write_text(self.cfg.file.read_text().replace(f'state_dir = "{self.root / ".state"}"',
                                                                   f'state_dir = "{state}"'))
        with mock.patch.object(claude, 'managed_memory', return_value=managed), \
                mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(home), CODEX_HOME=str(codex_home)):
            _, out, _ = self.run_cli('doctor', '--no-probe', '--json')
        checks = {c['check']: c for c in json.loads(out)['checks']}
        self.assertEqual(checks['claude user memory']['level'], 'ok')
        self.assertIn('cannot load', checks['claude user memory']['detail'])
        self.assertEqual(checks['claude folder memory']['level'], 'ok')
        self.assertIn(str(self.root / 'above' / 'CLAUDE.md'), checks['claude folder memory']['detail'])
        self.assertEqual(checks['claude managed memory']['level'], 'warn')
        self.assertIn('reaches both arms', checks['claude managed memory']['detail'])
        self.assertEqual(checks['codex user instructions']['level'], 'ok')
        self.assertIn('own CODEX_HOME', checks['codex user instructions']['detail'])
        self.assertEqual(claude.managed_memory('linux'), Path('/etc/claude-code/CLAUDE.md'))

    def test_doctor_reports_each_configured_host_adapters_own_checks(self):
        from seatrial import hosts as registry, ports

        class Noted(ports.HostAdapter):
            name, default_model = 'noted', 'm'

            def doctor_checks(self):
                return [ports.doctor_check('noted isolation', 'warn', 'a user-level file could load')]

        self.cfg.hosts = ['noted']
        with mock.patch.object(registry, 'available', return_value={'noted': Noted()}):
            results = setup.doctor(self.cfg, probe_hosts=False)
        self.assertIn({'check': 'noted isolation', 'level': 'warn', 'detail': 'a user-level file could load'},
                      results)
        with self.assertRaises(ValueError):
            ports.doctor_check('x', 'info', 'levels are ok, warn, or fail')

        class Broken(Noted):
            def doctor_checks(self):
                return [{'check': 'broken', 'level': 'info', 'detail': 'not a level'}]

        self.cfg.hosts = ['noted', 'noted']
        with mock.patch.object(registry, 'available', return_value={'noted': Broken()}):
            results = setup.doctor(self.cfg, probe_hosts=False)
        failed = [r for r in results if r['check'] == 'host noted checks']
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]['level'], 'fail')
        self.assertIn('ValueError', failed[0]['detail'])

        class Mixed(Noted):
            def version(self):
                raise NotImplementedError

            def doctor_checks(self):
                return [{'check': 'mixed bad', 'level': 'info', 'detail': 'x'},
                        ports.doctor_check('mixed path', 'warn', Path('/user/skills'))]

        self.cfg.hosts = ['noted']
        with mock.patch.object(registry, 'available', return_value={'noted': Mixed()}):
            results = setup.doctor(self.cfg, probe_hosts=True)
        by_check = {r['check']: r for r in results}
        self.assertEqual(by_check['host noted']['level'], 'fail')
        self.assertIn('NotImplementedError', by_check['host noted']['detail'])
        self.assertEqual(by_check['host noted checks']['level'], 'fail')
        self.assertEqual(by_check['mixed path'], {'check': 'mixed path', 'level': 'warn', 'detail': '/user/skills'})
        json.loads(setup.doctor_json(results))

    def test_doctor_checks_an_explicit_config_and_never_the_one_found_here(self):
        previous = os.getcwd()
        os.chdir(self.root)  # A valid seatrial.toml is found from here.
        self.addCleanup(os.chdir, previous)
        broken = self.root / 'broken.toml'
        broken.write_text('[skills\n')
        for path in (self.root / 'missing.toml', broken):
            with self.subTest(path=path.name):
                config.deactivate()
                code, out, _ = call('--config', str(path), 'doctor', '--no-probe', '--json')
                report = json.loads(out)
                self.assertEqual(code, cli.EXIT['config'])
                self.assertFalse(report['ok'])
                check = next(c for c in report['checks'] if c['check'] == 'config')
                self.assertEqual(check['level'], 'fail')
                self.assertIn(str(path), check['detail'])

    def test_malformed_case_metadata_is_a_json_usage_error(self):
        for field, toml in (('id', GOOD_TOML.replace('id = "demo-001"', 'id = 1')),
                            ('assertions', GOOD_TOML.replace('assertions = { behavior = "rate", preserved = "zero" }',
                                                             'assertions = ["behavior"]'))):
            directory = self.cfg.cases / 'demo' / 'demo-001'
            shutil.rmtree(directory, ignore_errors=True)
            write_case(self.cfg.cases, toml)
            for argv in (['list', '--json'], ['run', '--dry-run', '--json']):
                with self.subTest(field=field, argv=argv):
                    code, out, err = self.run_cli(*argv)
                    error = json.loads(out)
                    self.assertEqual((code, error['ok'], error['exit']), (cli.EXIT['usage'], False, 2))
                    self.assertIn('demo-001/case.toml', error['error'])
                    self.assertIn(f'{field} must be', error['error'])
                    self.assertNotIn('Traceback', err)

    def test_held_out_cases_are_listed_but_run_only_with_holdout(self):
        write_case(self.cfg.cases)
        write_case(self.cfg.cases, GOOD_TOML.replace('demo-001', 'demo-002') + 'holdout = true\n', name='demo-002')
        code, out, _ = self.run_cli('list', '--json')
        self.assertEqual([(c['id'], c['holdout']) for c in json.loads(out)],
                         [('demo-001', False), ('demo-002', True)])
        planned = {}
        for flag in ([], ['--holdout']):
            code, out, err = self.run_cli('run', '--dry-run', '--json', *flag)
            self.assertEqual(code, 0, err)
            planned[bool(flag)] = {t['case'] for t in json.loads(out)['trials']}
        self.assertEqual(planned, {False: {'demo-001'}, True: {'demo-002'}})
        code, out, _ = self.run_cli('run', '--case', 'demo-002', '--dry-run', '--json')
        self.assertEqual(code, cli.EXIT['usage'])
        self.assertIn('--holdout', json.loads(out)['error'])

    def test_a_case_that_cannot_load_stops_the_plan_and_is_flagged_in_list(self):
        write_case(self.cfg.cases)
        write_case(self.cfg.cases, GOOD_TOML.replace('demo-001', 'demo-002'),
                   'from missing_helpers import probe\n', name='demo-002')
        code, out, _ = self.run_cli('list', '--json')
        self.assertEqual(code, 0)
        errors = {c['id']: c['error'] for c in json.loads(out)}
        self.assertIsNone(errors['demo-001'])
        self.assertIn("demo-002: case.py cannot load: ModuleNotFoundError", errors['demo-002'])
        for command in (['run'], ['compare', '--base', 'HEAD']):
            with self.subTest(command=command):
                code, out, _ = self.run_cli(*command, '--dry-run', '--json')
                self.assertEqual(code, cli.EXIT['usage'])
                self.assertIn('demo-002: case.py cannot load', json.loads(out)['error'])
        self.assertFalse(self.cfg.state.exists())
        code, out, err = self.run_cli('run', '--case', 'demo-001', '--dry-run', '--json')
        self.assertEqual(code, 0, err)

    def test_interactive_menu_keeps_held_out_cases_apart(self):
        write_case(self.cfg.cases)
        write_case(self.cfg.cases, GOOD_TOML.replace('demo-001', 'demo-002') + 'holdout = true\n', name='demo-002')
        offered = []

        def choose(question, options, default=0):
            offered.append([value for value, _ in options])
            return answers.pop(0)
        with mock.patch.object(interactive.ui, 'choose', choose):
            answers = ['case', 'demo-001']
            self.assertEqual(interactive.pick_cases(), ['--case', 'demo-001'])
            answers = ['holdout']
            self.assertEqual(interactive.pick_cases(), ['--holdout'])
        self.assertEqual(offered[0], ['all', 'skill', 'case', 'holdout'])
        self.assertEqual(offered[1], ['demo-001'])

    def test_schema_lists_the_exit_codes_and_evidence_keys(self):
        code, out, _ = self.run_cli('schema', '--json')
        schema = json.loads(out)
        self.assertEqual(schema['exit_codes'], cli.EXIT)
        self.assertIn('final_message', schema['evidence_keys'])
        self.assertEqual(schema['evidence_keys']['tools'], 'list (optional)')
        self.assertEqual(schema['evidence_keys']['mcp_calls'], 'list (optional)')
        self.assertIn('mcp', schema['case_toml']['optional'])
        self.assertEqual(set(schema['case_toml']['mcp']), {'name', 'responses'})
        self.assertIn('responses', schema['mcp_responses']['<tool name>'])
        self.assertEqual(schema['report_formats'], ['table', 'markdown', 'comment'])
        self.assertIn('not_significant', schema['evidence_levels'])
        self.assertIn('trials_needed', schema['interpretation_fields'])

    def test_empty_project_lists_no_cases_and_runs_report_nothing(self):
        code, out, _ = self.run_cli('list', '--json')
        self.assertEqual((code, json.loads(out)), (0, []))
        code, out, _ = self.run_cli('runs', '--json')
        self.assertEqual((code, json.loads(out)), (0, []))
        code, _, err = self.run_cli('report')
        self.assertEqual(code, cli.EXIT['usage'])
        self.assertIn('no retained runs', err)

    def test_new_case_writes_quoted_text_as_valid_toml(self):
        summary = 'Says "hi" first.\\ Then stops.'
        code, _, err = self.run_cli('new-case', '--skill', 'demo', '--id', 'demo-002', '--summary', summary, '--json')
        self.assertEqual(code, 0, err)
        code, out, _ = self.run_cli('list', '--json')
        self.assertEqual(json.loads(out)[0]['summary'], summary)
        for number, text in (('004', 'Waves \U0001f44b first.'), ('005', 'Tab\tand delete\x7f.')):
            code, _, err = self.run_cli('new-case', '--skill', 'demo', '--id', f'demo-{number}', '--summary', text)
            self.assertEqual(code, 0, err)
        code, out, err = self.run_cli('list', '--json')
        self.assertEqual(code, 0, err)
        self.assertIn('Waves \U0001f44b first.', [case['summary'] for case in json.loads(out)])
        code, _, err = self.run_cli('new-case', '--skill', '../outside', '--id', 'demo-003', '--json')
        self.assertEqual(code, cli.EXIT['usage'])

    def test_unreadable_case_names_its_file(self):
        broken = self.cfg.cases / 'demo/demo-009'
        broken.mkdir(parents=True)
        (broken / 'case.toml').write_text('id = "demo-009\n')
        code, _, err = self.run_cli('list')
        self.assertEqual(code, cli.EXIT['usage'])
        self.assertIn('demo-009/case.toml', err)

    def test_errors_are_json_under_json(self):
        code, out, err = self.run_cli('run', '--n', '0', '--dry-run', '--json')
        self.assertEqual(code, cli.EXIT['usage'])
        self.assertEqual(json.loads(out), {'ok': False, 'exit': 2, 'error': json.loads(out)['error']})
        self.assertIn('--n', json.loads(out)['error'])
        self.assertEqual(err, '')
        code, out, _ = self.run_cli('list', '--no-such-flag', '--json')
        self.assertEqual((code, json.loads(out)['exit']), (2, 2))
        self.cfg.file.write_text(self.cfg.file.read_text().replace('n = 3', 'n = "3"'))
        code, out, _ = self.run_cli('list', '--json')
        self.assertEqual(code, cli.EXIT['config'])
        self.assertIn('run.n must be a positive integer', json.loads(out)['error'])

    def test_missing_configuration_exits_3(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            os.chdir(tmp)
            self.addCleanup(os.chdir, previous)
            code, _, err = call('list')
        self.assertEqual(code, cli.EXIT['config'])
        self.assertIn('seatrial init', err)



FAKE_HOST = Path(__file__).resolve().parent / 'fake-host'


def git_project(root, files):
    """A Git project with files committed, and no skills."""
    root.mkdir(parents=True)
    for name, text in files.items():
        (root / name).write_text(text)
    for argv in (['init', '-q'], ['add', '-A'],
                 ['-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-qm', 'Initial', '--allow-empty']):
        subprocess.run(['git', '-C', str(root), *argv], check=True, capture_output=True)
    return root


class InitBaselineTests(unittest.TestCase):
    """`init` takes an inventory of the agent setup and writes arms current and no-setup."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(config.deactivate)
        self.tmp = Path(self._tmp.name).resolve()
        state = mock.patch.dict(os.environ, {'SEATRIAL_STATE': str(self.tmp / 'state')})
        state.start()
        self.addCleanup(state.stop)

    def init(self, root, *argv):
        code, out, err = call('--config', str(root / config.FILENAME), 'init', '--json', *argv)
        self.assertEqual(code, 0, out + err)
        return json.loads(out)

    def doctor(self, root):
        code, out, _ = call('--config', str(root / config.FILENAME), 'doctor', '--no-probe', '--json')
        self.assertEqual(code, 0, out)
        return {c['check']: c for c in json.loads(out)['checks']}

    def test_agents_md_project_gets_baseline_arms_that_doctor_and_compare_accept(self):
        root = git_project(self.tmp / 'notes', {'AGENTS.md': '# Rules\n\nKeep a changelog. See [style](style.md).\n',
                                                'style.md': '# Style\n'})
        result = self.init(root, '--yes')
        self.assertEqual((result['setup'], result['arms'], result['files'], result['skills_found']),
                         ('instructions', ['no-setup', 'current'], ['AGENTS.md', 'style.md'], []))
        self.assertEqual((result['inventory']['instructions'], result['inventory']['docs']), (['AGENTS.md'], ['style.md']))
        cfg = config.load(root / config.FILENAME)
        self.assertEqual(cfg.arms, {'no-setup': {'revision': 'NONE'},
                                    'current': {'revision': 'HEAD', 'skills': False, 'files': ['AGENTS.md', 'style.md']}})
        self.assertEqual(cfg.skills, root)
        self.assertIsNone(result['note'])  # Claude Code and Codex both read AGENTS.md.
        # The smoke case passes with or without the setup, so it grades nothing; init offers no baseline yet.
        self.assertEqual((result['example_case'], result['baseline']['ready'], result['baseline']['command']),
                         ('agent-smoke-001', False, 'seatrial compare --base no-setup --head current --sequential'))
        checks = self.doctor(root)
        self.assertEqual(checks['skills']['level'], 'ok')
        case = (root / 'evals/cases/agent/agent-smoke-001/case.py').read_text()
        self.assertNotIn('skill', case.replace('skills', ''))
        self.assert_fake_host_passes(root, 'compare', '--base', 'no-setup', '--head', 'current',
                                     arms={'no-setup', 'current'})
        # A bare revision mounts no skills either: the project root is not a plugin, and no skill is invoked.
        self.assert_fake_host_passes(root, 'run', arms={'run'})

    def assert_fake_host_passes(self, root, *argv, arms):
        """Run argv with the stand-in claude CLI; every trial of every arm must pass with skills off."""
        with mock.patch.dict(os.environ, {'PATH': f'{FAKE_HOST}{os.pathsep}{os.environ["PATH"]}'}):
            code, out, err = call('--config', str(root / config.FILENAME), *argv, '--host', 'claude', '--n', '2',
                                  '--json')
        self.assertEqual(code, 0, out + err)
        result = json.loads(out)
        self.assertEqual(result['regressed'], [], out)
        run = Path(result['run_dir'])
        summary = json.loads((run / 'summary.json').read_text())
        found = summary['cases']['agent-smoke-001']['hosts']['claude']['arms']
        self.assertEqual(set(found), arms)
        for arm, data in found.items():
            self.assertEqual((data['trials'], data['all_pass']), (2, 2), (arm, data))
        records = [json.loads(line) for line in (run / 'records.jsonl').read_text().splitlines()]
        self.assertEqual(len(records), 2 * len(arms))
        for record in records:
            self.assertEqual((record['revision'].get('skills', False), record['revision'].get('tree'), record['pass']),
                             (False, None, True), record)

    def test_a_project_without_a_setup_gets_equal_arms_and_a_note(self):
        root = git_project(self.tmp / 'bare', {'README.md': '# Bare\n'})
        result = self.init(root, '--yes', '--host', 'codex')
        self.assertEqual((result['setup'], result['files'], result['mcp']), ('none', [], None))
        self.assertIn('no agent setup found', result['note'])
        cfg = config.load(root / config.FILENAME)
        self.assertEqual(cfg.arms, {'no-setup': {'revision': 'NONE'}, 'current': {'revision': 'HEAD', 'skills': False}})
        self.doctor(root)

    def test_instruction_files_missing_at_head_get_a_note(self):
        root = git_project(self.tmp / 'uncommitted', {'README.md': '# Notes\n'})
        (root / 'AGENTS.md').write_text('# Rules\n')  # In the working tree only: arm current cannot mount it.
        result = self.init(root, '--yes', '--host', 'codex')
        self.assertEqual(result['setup'], 'instructions')
        self.assertIn("files path 'AGENTS.md' is not in revision 'HEAD'", result['note'])
        self.assertIn('commit the setup', result['note'])

    def test_a_host_that_reads_none_of_the_files_gets_a_note(self):
        root = git_project(self.tmp / 'claude-only', {'CLAUDE.md': '# Rules\n'})
        result = self.init(root, '--yes', '--host', 'codex')
        self.assertIn('codex reads none of CLAUDE.md', result['note'])

    def test_docs_follow_imports_and_one_hop_of_links(self):
        root = git_project(self.tmp / 'docs', {
            'AGENTS.md': ('# Rules\nRead [the guide](docs/guide.md#start), @docs/style.md, and [the site](https://x.y/a.md).\n'
                          'Code: [main](src/main.py). Up: [x](../outside.md). Mail me@docs/mail.md.\n'
                          '```\n@docs/fenced.md\n```\nCases: [c](evals/cases/notes.md).\n'),
            'CLAUDE.md': '@AGENTS.md\n'})
        for name, text in (('docs/guide.md', '[deeper](deeper.md)\n'), ('docs/style.md', 'See @nested.md.\n'),
                           ('docs/nested.md', '@last.md\n'), ('docs/last.md', 'x\n'), ('docs/deeper.md', 'x\n'),
                           ('docs/fenced.md', 'x\n'), ('docs/mail.md', 'x\n'), ('src/main.py', 'x\n'),
                           ('evals/cases/notes.md', 'x\n')):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        (self.tmp / 'outside.md').write_text('x\n')
        result = self.init(root, '--yes', '--host', 'claude', '--no-example')
        # Imports go deep (style -> nested -> last); a link goes one hop (guide, not deeper).
        self.assertEqual(result['inventory']['docs'],
                         ['docs/guide.md', 'docs/last.md', 'docs/nested.md', 'docs/style.md'])
        self.assertEqual(result['files'], ['AGENTS.md', 'CLAUDE.md', 'docs/guide.md', 'docs/last.md', 'docs/nested.md',
                                           'docs/style.md'])

    def test_the_mcp_file_and_project_models_join_the_inventory(self):
        root = git_project(self.tmp / 'mcp', {
            '.mcp.json': json.dumps({'mcpServers': {'search': {'command': 'search-server',
                                                              'env': {'TOKEN': '${SEARCH_TOKEN}'}}}})})
        (root / '.claude').mkdir()
        (root / '.claude/settings.json').write_text('{"model": "big-model"}\n')
        (root / '.codex').mkdir()
        (root / '.codex/config.toml').write_text('model = "codex-big"\n')
        result = self.init(root, '--yes')
        self.assertEqual((result['setup'], result['mcp'], result['inventory']['mcp']), ('mcp', '.mcp.json', ['.mcp.json']))
        self.assertIn('MCP server search in .mcp.json reads SEARCH_TOKEN', result['note'])
        self.assertEqual(result['inventory']['project_models'], {'codex': 'codex-big', 'claude': 'big-model'})
        text = (root / config.FILENAME).read_text()
        self.assertIn('# [hosts.models]\n# codex = "codex-big"\n# claude = "big-model"\n', text)
        cfg = config.load(root / config.FILENAME)
        self.assertEqual(cfg.models, {})  # Trials keep the cheapest default models until the user opts in.
        self.assertEqual(cfg.arms['current'], {'revision': 'HEAD', 'skills': False, 'mcp': '.mcp.json'})

    def real_case(self, root):
        """Turn the smoke case into a case of the project's own, which the baseline grades."""
        source = root / 'evals/cases/agent/agent-smoke-001'
        target = source.parent / 'agent-real-001'
        source.rename(target)
        toml = target / 'case.toml'
        toml.write_text(toml.read_text().replace('agent-smoke-001', 'agent-real-001'))

    def test_init_grades_the_baseline_on_the_projects_own_cases(self):
        root = git_project(self.tmp / 'graded', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        fake = mock.patch.dict(os.environ, {'PATH': f'{FAKE_HOST}{os.pathsep}{os.environ["PATH"]}'})
        with fake:
            result = self.init(root, '--yes', '--host', 'claude', '--force', '--no-example')
        plan = result['baseline']
        self.assertEqual((plan['ready'], plan['cases'], plan['hosts'], plan['trials'], plan['cost_usd']),
                         (True, ['agent-real-001'], ['claude'], 20, None))
        self.assertEqual(plan['command'], 'seatrial compare --base no-setup --head current --sequential '
                                          '--case agent-real-001')
        code, out, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--force', '--baseline', '--json')
        self.assertEqual(code, cli.EXIT['usage'])
        self.assertIn('baseline.command', out + err)
        with fake:
            code, out, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--force', '--no-example',
                                  '--host', 'claude', '--baseline')
        self.assertEqual(code, 0, out + err)
        self.assertIn('Baseline: does your setup beat no setup at all?', out)
        self.assertIn('cost: unknown until the first trials', out)
        self.assertIn('No sign that your agent setup hurt', out)
        code, out, _ = call('--config', str(root / config.FILENAME), 'trend', '--json')
        self.assertEqual({row['arm'] for row in json.loads(out)}, {'no-setup', 'current'})
        with fake:  # The fake host reports a cost of 0, so the next estimate has data.
            result = self.init(root, '--yes', '--host', 'claude', '--force', '--no-example')
        self.assertEqual((result['baseline']['cost_usd'], result['baseline']['cost_known']), (0, ['claude']))

    def test_on_a_terminal_init_asks_before_the_baseline(self):
        root = git_project(self.tmp / 'asked', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        for answer in (False, True):
            with self.subTest(answer=answer), \
                    mock.patch.dict(os.environ, {'PATH': f'{FAKE_HOST}{os.pathsep}{os.environ["PATH"]}'}), \
                    mock.patch.object(cli.ui, 'interactive', return_value=True), \
                    mock.patch.object(setup.ui, 'ask', side_effect=lambda question, default: default), \
                    mock.patch.object(setup.ui, 'choose_many', return_value=['claude']), \
                    mock.patch.object(setup.ui, 'confirm', side_effect=[False, answer]) as confirm:
                code, out, err = call('--config', str(root / config.FILENAME), 'init', '--force')
            self.assertEqual(code, 0, out + err)
            self.assertIn('Grade the baseline now?', confirm.call_args_list[-1].args[0])
            self.assertEqual('seatrial compare --base no-setup --head current' in out, not answer)
            self.assertEqual('No sign that your agent setup hurt' in out, answer)


if __name__ == '__main__':
    unittest.main()
