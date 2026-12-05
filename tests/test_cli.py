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

from seatrial import cli, config, history, interactive, setup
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

    def test_find_skills_looks_inside_dot_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'p/linked').mkdir(parents=True)
            (Path(tmp) / 'p/linked/.git').write_text('gitdir: /repo/.git/worktrees/linked\n')
            (Path(tmp) / 'p/vendor').mkdir()
            (Path(tmp) / 'p/vendor/.git').write_text('gitdir: ../.git/modules/vendor\n')
            for folder in ('.claude/skills/greet', '.worktrees/copy/.claude/skills/greet', '.scratch/skills/greet',
                           '.claude/worktrees/wt/skills/greet', 'linked/skills/greet', 'vendor/skills/greet',
                           'vendor/skills/wave'):
                skill = Path(tmp) / 'p' / folder
                skill.mkdir(parents=True)
                (skill / 'SKILL.md').write_text('---\nname: greet\ndescription: Greets.\n---\n')
            found = setup.find_skills(Path(tmp) / 'p')
            base = (Path(tmp) / 'p').resolve()
            self.assertEqual([f['path'] for f in found], [base / 'vendor/skills', base / '.claude/skills'])

    def test_find_skills_prefers_a_plugin_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_project(Path(tmp) / 'p')
            found = setup.find_skills(Path(tmp) / 'p')
            self.assertEqual(found[0]['layout'], 'plugin')
            self.assertEqual(found[0]['skills'], ['demo', 'other'])

    def test_baseline_flags_that_cannot_apply_are_usage_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = str(Path(tmp) / config.FILENAME)
            for argv, reason in ((['--no-baseline', '--max-cost-usd', '1'], '--max-cost-usd'),
                                 (['--json', '--max-cost-usd', '1'], '--max-cost-usd'),
                                 (['--example', 'skill', '--baseline'], '--baseline')):
                with self.subTest(argv=argv):
                    code, out, err = call('--config', target, 'init', *argv)
                    self.assertEqual(code, cli.EXIT['usage'])
                    self.assertIn(reason, out + err)
            self.assertFalse(Path(target).exists())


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
        self.assertEqual(schema['report_formats'], ['table', 'markdown', 'comment', 'badge', 'html'])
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
                         ('agent-smoke-001', False, 'seatrial compare --base no-setup --head current --sequential --pilot --looks 5,10 --correction holm'))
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
        # Equal arms make an A/A run, so init offers no baseline, even with a case of the project's own.
        self.real_case(root)
        result = self.init(root, '--yes', '--host', 'codex', '--force', '--no-example')
        self.assertFalse(result['baseline']['ready'])
        self.assertIn('arms current and no-setup are the same', result['baseline']['reason'])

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

    def test_an_import_after_a_link_and_dot_paths_are_followed(self):
        # AGENTS.md links style.md before CLAUDE.md imports it: the import must still follow style.md's imports.
        root = git_project(self.tmp / 'order', {'AGENTS.md': 'See [style](docs/style.md).\n',
                                                'CLAUDE.md': '@docs/style.md\n@.claude/notes.md\n@./docs/dot.md\n'})
        for name in ('docs/style.md', 'docs/nested.md', 'docs/dot.md', '.claude/notes.md'):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text('@nested.md\n' if name == 'docs/style.md' else 'x\n')
        result = self.init(root, '--yes', '--host', 'claude', '--no-example')
        self.assertEqual(result['inventory']['docs'],
                         ['.claude/notes.md', 'docs/dot.md', 'docs/nested.md', 'docs/style.md'])

    def test_a_linked_doc_a_case_fixture_holds_stays_out_of_arm_current(self):
        # The example case's fixture holds README.md, so mounting the project's README.md too would fail doctor.
        root = git_project(self.tmp / 'readme', {'AGENTS.md': 'See [the readme](README.md) and [c](CONTRIBUTING.md).\n',
                                                 'README.md': '# Project\n', 'CONTRIBUTING.md': '# Contributing\n'})
        result = self.init(root, '--yes', '--host', 'claude')
        self.assertEqual(result['inventory']['docs'], ['CONTRIBUTING.md', 'README.md'])
        self.assertEqual(result['files'], ['AGENTS.md', 'CONTRIBUTING.md'])
        self.assertIn('arm current leaves out README.md', result['note'])
        checks = self.doctor(root)
        self.assertNotIn('arm files', checks)
        self.assertIn('Docs they point to: 1.', (root / config.FILENAME).read_text())

    def test_a_rerun_still_leaves_out_the_example_case(self):
        root = git_project(self.tmp / 'rerun', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude')
        result = self.init(root, '--yes', '--host', 'claude', '--force')
        self.assertEqual((result['example_case'], result['baseline']['ready'], result['baseline']['cases']),
                         ('agent-smoke-001', False, []))
        self.assertIn('no cases to grade it on yet', result['baseline']['reason'])

    def test_nested_instruction_files_join_arm_current(self):
        root = git_project(self.tmp / 'nested', {'AGENTS.md': '# Rules\n'})
        for name in ('pkg/AGENTS.md', 'pkg/api/CLAUDE.md', 'pkg/notes.md', 'node_modules/x/AGENTS.md',
                     '.hidden/AGENTS.md', '.claude/CLAUDE.md', 'evals/cases/demo/AGENTS.md'):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text('# x\n')
        (root / 'pkg/AGENTS.md').write_text('See [notes](notes.md).\n')
        subprocess.run(['git', '-C', str(root), 'add', '-A'], check=True)
        subprocess.run(['git', '-C', str(root), '-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-qm',
                        'nested'], check=True)
        result = self.init(root, '--yes', '--host', 'claude')
        # Case fixtures under evals/ hold their own; generated and hidden folders are not the setup.
        self.assertEqual(result['inventory']['instructions'],
                         ['AGENTS.md', '.claude/CLAUDE.md', 'pkg/AGENTS.md', 'pkg/api/CLAUDE.md'])
        self.assertEqual(result['inventory']['docs'], ['pkg/notes.md'])
        self.assertEqual(config.load(root / config.FILENAME).arms['current']['files'],
                         ['AGENTS.md', '.claude/CLAUDE.md', 'pkg/AGENTS.md', 'pkg/api/CLAUDE.md', 'pkg/notes.md'])
        self.assertIsNone(result['note'])
        self.assertNotIn('arm files', self.doctor(root))

    def test_more_nested_instruction_files_than_the_search_lists_get_a_note(self):
        root = git_project(self.tmp / 'many', {'AGENTS.md': '# Rules\n'})
        for folder in 'abc':
            (root / folder).mkdir()
            (root / folder / 'AGENTS.md').write_text(f'# {folder}\n')
        subprocess.run(['git', '-C', str(root), 'add', '-A'], check=True)
        subprocess.run(['git', '-C', str(root), '-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-qm',
                        'nested'], check=True)
        from seatrial import inventory
        with mock.patch.object(inventory, 'MAX_NESTED', 2):
            result = self.init(root, '--yes', '--host', 'claude')
        self.assertEqual(result['inventory']['instructions'], ['AGENTS.md', 'a/AGENTS.md', 'b/AGENTS.md'])
        self.assertIn('2 instruction files or more lie in subfolders', result['note'])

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
        self.assertEqual(plan['command'], 'seatrial compare --base no-setup --head current --sequential --pilot --looks 5,10 --correction holm '
                                          '--case agent-real-001 --host claude')
        # The command plans the same trials as init's own run, not run.n = 3 in one look.
        with fake:
            code, out, err = call('--config', str(root / config.FILENAME), *plan['command'].split()[1:], '--dry-run',
                                  '--json')
        self.assertEqual((code, json.loads(out)['count']), (0, plan['trials']), out + err)
        code, out, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--force', '--baseline', '--json')
        self.assertEqual(code, cli.EXIT['usage'])
        self.assertIn('baseline.command', out + err)
        with fake:
            code, out, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--force', '--no-example',
                                  '--host', 'claude', '--baseline')
        self.assertEqual(code, 0, out + err)
        self.assertIn('Baseline: does your setup beat no setup at all?', out)
        self.assertIn('cost: no past run on these models reported a cost', out)
        self.assertIn('Pilot:\n› claude: 2 trials cost 0.0000 USD', out)
        self.assertIn('No sign that your agent setup hurt', out)
        code, out, _ = call('--config', str(root / config.FILENAME), 'trend', '--json')
        self.assertEqual({row['arm'] for row in json.loads(out)}, {'no-setup', 'current'})
        with fake:  # The fake host reports a cost of 0, so the next estimate has data.
            result = self.init(root, '--yes', '--host', 'claude', '--force', '--no-example')
        self.assertEqual((result['baseline']['cost_usd'], result['baseline']['cost_known']), (0, ['claude']))

    def test_a_baseline_compare_would_refuse_is_not_ready(self):
        fake = mock.patch.dict(os.environ, {'PATH': f'{FAKE_HOST}{os.pathsep}{os.environ["PATH"]}'})
        # An MCP file only in the working tree: arm current mounts HEAD, which lacks it.
        root = git_project(self.tmp / 'mcp-head', {'README.md': '# Notes\n'})
        (root / '.mcp.json').write_text(json.dumps({'mcpServers': {'s': {'command': 'true'}}}))
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        with fake:
            plan = self.init(root, '--yes', '--host', 'claude', '--force', '--no-example')['baseline']
        self.assertFalse(plan['ready'])
        self.assertIn("mcp '.mcp.json' is not in revision 'HEAD'", plan['reason'])
        with fake:  # --baseline asked for trials that cannot run: exit 3, not 0.
            code, out, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--force', '--no-example',
                                  '--host', 'claude', '--baseline')
        self.assertEqual(code, cli.EXIT['config'], out + err)
        self.assertIn('compare refuses it', out)
        # A server variable that [run] pass_env does not list never reaches the trial.
        root = git_project(self.tmp / 'mcp-env', {
            '.mcp.json': json.dumps({'mcpServers': {'s': {'command': 'true', 'env': {'T': '${S_TOKEN}'}}}})})
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        with fake:
            plan = self.init(root, '--yes', '--host', 'claude', '--force', '--no-example')['baseline']
        self.assertFalse(plan['ready'])
        self.assertIn('S_TOKEN', plan['reason'])
        # More trials than [limits] max_runs allows.
        root = git_project(self.tmp / 'many', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        source = root / 'evals/cases/agent/agent-real-001'
        for index in range(2, 7):
            target = source.parent / f'agent-real-00{index}'
            shutil.copytree(source, target)
            (target / 'case.toml').write_text((source / 'case.toml').read_text().replace('agent-real-001', target.name))
        with fake:
            plan = self.init(root, '--yes', '--host', 'claude', '--force', '--no-example')['baseline']
        self.assertEqual((plan['ready'], plan['trials']), (False, 120))
        self.assertIn('above max_runs = 100', plan['reason'])

    def test_an_instruction_file_a_case_fixture_holds_stays_out_of_arm_current(self):
        root = git_project(self.tmp / 'fixture-agents', {'AGENTS.md': '# Rules\n', 'CLAUDE.md': '# Claude\n'})
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        (root / 'evals/cases/agent/agent-real-001/fixture/AGENTS.md').write_text('# The fixture project\n')
        result = self.init(root, '--yes', '--host', 'claude', '--force', '--no-example')
        self.assertEqual(result['files'], ['CLAUDE.md'])
        self.assertIn('arm current leaves out AGENTS.md', result['note'])
        self.assertNotIn('arm files', self.doctor(root))

    def test_an_mcp_file_seatrial_cannot_attach_stays_out(self):
        root = git_project(self.tmp / 'http-mcp', {'AGENTS.md': '# Rules\n', '.mcp.json': json.dumps(
            {'mcpServers': {'remote': {'type': 'http', 'url': 'https://example.com/mcp'}}})})
        result = self.init(root, '--yes', '--host', 'claude')
        self.assertEqual((result['mcp'], result['setup']), (None, 'instructions'))
        self.assertIn('arm current leaves out .mcp.json', result['note'])
        self.assertNotIn('mcp', config.load(root / config.FILENAME).arms['current'])

    def test_hosts_that_read_no_mounted_file_leave_the_plan(self):
        root = git_project(self.tmp / 'claude-md', {'CLAUDE.md': '# Rules\n'})
        self.init(root, '--yes')
        self.real_case(root)
        case = root / 'evals/cases/agent/agent-real-001/case.toml'
        case.write_text(case.read_text() + 'hosts = ["claude", "codex"]\n' if 'hosts' not in case.read_text()
                        else case.read_text())
        with mock.patch.object(cli, 'answers', return_value=True):
            plan = self.init(root, '--yes', '--force', '--no-example')['baseline']
        self.assertNotIn('codex', plan['hosts'])  # Codex reads no CLAUDE.md: its two arms would be the same.
        with mock.patch.object(cli, 'answers', return_value=True):
            plan = self.init(root, '--yes', '--force', '--no-example', '--host', 'codex')['baseline']
        self.assertFalse(plan['ready'])
        self.assertIn('no host here reads the instruction files', plan['reason'])

    def test_an_empty_skills_folder_is_no_setup(self):
        root = git_project(self.tmp / 'empty-skills', {'README.md': '# x\n'})
        (root / 'skills').mkdir()
        result = self.init(root, '--yes', '--skills', 'skills', '--host', 'claude')
        self.assertEqual(result['setup'], 'none')
        self.assertFalse(result['baseline']['ready'])

    def test_gitignored_and_uncommitted_setup_get_notes(self):
        root = git_project(self.tmp / 'local', {'AGENTS.md': '# Rules\n', '.gitignore': 'AGENTS.override.md\n'})
        (root / 'AGENTS.override.md').write_text('# Mine\n')
        (root / 'AGENTS.md').write_text('# Rules, edited\n')
        result = self.init(root, '--yes', '--host', 'codex')
        self.assertEqual(result['files'], ['AGENTS.md'])
        self.assertIn('arm current leaves out AGENTS.override.md: Git ignores it', result['note'])
        self.assertIn('leaves out uncommitted changes to AGENTS.md', result['note'])

    def test_an_unreadable_case_leaves_no_seatrial_toml(self):
        root = git_project(self.tmp / 'broken', {'AGENTS.md': '# Rules\n'})
        (root / 'evals/cases/agent/agent-bad-001').mkdir(parents=True)
        (root / 'evals/cases/agent/agent-bad-001/case.toml').write_text('id = "agent-bad-001"\n')
        code, out, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--json')
        self.assertNotEqual(code, 0)
        self.assertFalse((root / config.FILENAME).exists())

    def test_a_project_model_that_raises_is_ignored(self):
        from seatrial import inventory
        adapter = mock.Mock()
        adapter.project_model.side_effect = RuntimeError('broken adapter')
        self.assertIsNone(inventory._project_model(adapter, self.tmp))
        adapter.project_model.side_effect, adapter.project_model.return_value = None, 3
        self.assertIsNone(inventory._project_model(adapter, self.tmp))

    def test_a_host_adapter_that_raises_counts_as_not_answering(self):
        with mock.patch.object(cli.registry, 'get') as get:
            get.return_value.version.side_effect = RuntimeError('broken adapter')
            self.assertFalse(cli.answers('third-party'))

    def test_typical_cost_skips_rows_it_cannot_read(self):
        root = git_project(self.tmp / 'costs', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude', '--no-example')
        (self.tmp / 'state').mkdir(exist_ok=True)
        rows = ['[1, 2]', '7', 'not json', json.dumps({'host': 'claude', 'model': 'm', 'cost_usd_median': True}),
                json.dumps({'host': 'claude', 'model': 'm', 'cost_usd_median': 0.25}),
                json.dumps({'host': 'claude', 'model': 'm', 'cost_usd_median': 0.75})]
        (self.tmp / 'state/history.jsonl').write_text('\n'.join(rows) + '\n')
        self.assertEqual(history.typical_cost('claude', 'm'), 0.5)

    def test_interactive_setup_goes_on_when_the_baseline_stops_early(self):
        # init returns the baseline compare's exit code; a written seatrial.toml still means setup worked.
        root = git_project(self.tmp / 'menu', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude', '--no-example')
        with mock.patch.object(interactive.config, 'find', side_effect=[None, root / config.FILENAME]), \
                mock.patch.object(interactive, 'run', return_value=cli.EXIT['failed']), \
                mock.patch.object(interactive.ui, 'confirm', return_value=True), \
                mock.patch.object(interactive.ui, 'choose', return_value='quit'), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(interactive.main(), cli.EXIT['ok'])

    def test_on_a_terminal_init_asks_before_the_baseline_and_after_the_pilot(self):
        root = git_project(self.tmp / 'asked', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        # Answers after "create an example case?": grade the baseline?, then run the rest after the pilot?
        for answers, graded, piloted in (([False], False, False), ([True, True], True, True),
                                         ([True, False], False, True)):
            with self.subTest(answers=answers), \
                    mock.patch.dict(os.environ, {'PATH': f'{FAKE_HOST}{os.pathsep}{os.environ["PATH"]}'}), \
                    mock.patch.object(cli.ui, 'interactive', return_value=True), \
                    mock.patch.object(setup.ui, 'ask', side_effect=lambda question, default: default), \
                    mock.patch.object(setup.ui, 'choose_many', return_value=['claude']), \
                    mock.patch.object(setup.ui, 'confirm', side_effect=[False, *answers]) as confirm:
                code, out, err = call('--config', str(root / config.FILENAME), 'init', '--force')
            self.assertEqual(code, 0, out + err)
            self.assertIn('Grade the baseline now?', confirm.call_args_list[1].args[0])
            self.assertEqual('seatrial compare --base no-setup --head current' in out, not answers[0])
            self.assertEqual('Pilot:' in out, piloted)
            self.assertEqual('No sign that your agent setup hurt' in out, graded)
            if piloted and not graded:
                self.assertIn('Stopped after the pilot.', out)
                records = (Path(json.loads(call('--config', str(root / config.FILENAME), 'runs', '--json')[1])[0]
                                ['path']) / 'records.jsonl').read_text().splitlines()
                self.assertEqual(len(records), 2)

    def test_init_baseline_on_a_terminal_does_not_ask_after_the_pilot(self):
        root = git_project(self.tmp / 'unasked', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        with mock.patch.dict(os.environ, {'PATH': f'{FAKE_HOST}{os.pathsep}{os.environ["PATH"]}'}), \
                mock.patch.object(cli.ui, 'interactive', return_value=True), \
                mock.patch.object(cli.ui, 'confirm') as confirm:
            code, out, err = call('--config', str(root / config.FILENAME), 'init', '--yes', '--force', '--no-example',
                                  '--host', 'claude', '--baseline')
        self.assertEqual(code, 0, out + err)
        confirm.assert_not_called()
        self.assertIn('Pilot:', out)
        self.assertIn('No sign that your agent setup hurt', out)

    def test_the_pilot_stops_when_its_projection_exceeds_the_cap(self):
        root = git_project(self.tmp / 'capped', {'AGENTS.md': '# Rules\n'})
        self.init(root, '--yes', '--host', 'claude')
        self.real_case(root)
        argv = ('--config', str(root / config.FILENAME), 'compare', '--base', 'no-setup', '--head', 'current',
                '--sequential', '--pilot', '--host', 'claude', '--json')
        code, out, err = call('--config', str(root / config.FILENAME), 'compare', '--base', 'no-setup', '--head',
                              'current', '--pilot', '--dry-run')
        self.assertEqual(code, cli.EXIT['usage'])
        self.assertIn('--pilot needs --sequential', err)
        expensive = {'claude': {'trials': 2, 'planned': 20, 'cost_usd': 0.5, 'per_trial_usd': 0.25,
                                'projected_usd': 5.0, 'tokens_per_trial': None}}
        with mock.patch.dict(os.environ, {'PATH': f'{FAKE_HOST}{os.pathsep}{os.environ["PATH"]}'}), \
                mock.patch.object(cli, 'pilot_projection', return_value=expensive):
            code, out, err = call(*argv, '--max-cost-usd', '1')
        self.assertEqual(code, 0, out + err)
        result = json.loads(out)
        records = (Path(result['run_dir']) / 'records.jsonl').read_text().splitlines()
        self.assertEqual(len(records), 2)
        self.assertIn('above --max-cost-usd 1; stopping after the pilot', err)
        code, out, _ = call('--config', str(root / config.FILENAME), 'trend', '--json')
        self.assertEqual(json.loads(out), [])  # A pilot judges nothing, so the trend history stays empty.
        with mock.patch.dict(os.environ, {'PATH': f'{FAKE_HOST}{os.pathsep}{os.environ["PATH"]}'}):
            code, out, err = call(*argv, '--max-cost-usd', '1')  # The fake host reports a cost of 0: under the cap.
        self.assertEqual(code, 0, out + err)
        records = [json.loads(line) for line in (Path(json.loads(out)['run_dir']) / 'records.jsonl').read_text().splitlines()]
        self.assertEqual(len(records), 6, [(r['arm'], r['trial_index'], r['status']) for r in records])


if __name__ == '__main__':
    unittest.main()
