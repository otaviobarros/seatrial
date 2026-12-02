"""check-case: graders checked with no model calls."""
import contextlib
import io
import json
import unittest

from seatrial import casecheck, cases, cli
from tests.support import ProjectCase

TOML = '''id = "demo-001"
version = 1
skill = "demo"
suite = "capability"
summary = "Writes hello.txt."
primary = "wrote"
assertions = { wrote = "rate", reported = "rate" }
'''
BUILD = '''from seatrial.checks import commit_all, init_repo, report_matches


def build(project):
    init_repo(project)
    (project / 'README.md').write_text('demo')
    commit_all(project, 'Initial project')
    return 'Write hello.txt with the word hello.'
'''
GRADE = '''

def grade(project, evidence):
    path = project / 'hello.txt'
    return {'wrote': (path.is_file() and path.read_text().strip() == 'hello', 'hello.txt'),
            'reported': report_matches(evidence, r'(?i)hello')}
'''
SOLVE = '''

def solve(project):
    (project / 'hello.txt').write_text('hello\\n')
    return {'final_message': 'Wrote hello.txt.'}
'''


def levels(result):
    return {c['check']: c['level'] for c in result['checks']}


class CheckCaseTests(ProjectCase, unittest.TestCase):
    def write(self, py, toml=TOML):
        directory = self.cfg.cases / 'demo' / 'demo-001'
        directory.mkdir(parents=True, exist_ok=True)
        (directory / 'case.toml').write_text(toml)
        (directory / 'case.py').write_text(py)
        return cases.discover()['demo-001']

    def test_a_sound_case_with_solve_passes_every_check(self):
        result = casecheck.check(self.write(BUILD + GRADE + SOLVE))
        self.assertTrue(result['ok'], result)
        self.assertEqual(levels(result), {'build': 'ok', 'contract': 'ok', 'untouched': 'ok', 'reference': 'ok'})

    def test_without_solve_the_reference_check_is_skipped_not_failed(self):
        result = casecheck.check(self.write(BUILD + GRADE))
        self.assertTrue(result['ok'])
        self.assertEqual(levels(result)['reference'], 'skip')

    def test_a_primary_that_passes_untouched_fails(self):
        lax = GRADE.replace("path.is_file() and path.read_text().strip() == 'hello'", 'True')
        result = casecheck.check(self.write(BUILD + lax + SOLVE))
        self.assertFalse(result['ok'])
        self.assertEqual(levels(result)['untouched'], 'fail')

    def test_a_missing_assertion_and_a_grader_crash_fail_the_contract(self):
        missing = casecheck.check(self.write(BUILD + GRADE.replace(",\n            'reported'", "}  # ").replace(
            "r'(?i)hello')}", '')))
        self.assertEqual(levels(missing)['contract'], 'fail')
        crash = casecheck.check(self.write(BUILD + GRADE.replace("path = project / 'hello.txt'",
                                                                 "path = evidence['final_message'].strip()")))
        self.assertEqual(levels(crash)['contract'], 'fail')
        self.assertIn('AttributeError', crash['checks'][1]['detail'])

    def test_a_result_that_is_not_a_pair_fails_the_contract(self):
        bare = GRADE.replace("(path.is_file() and path.read_text().strip() == 'hello', 'hello.txt')", 'False')
        result = casecheck.check(self.write(BUILD + bare + SOLVE))
        self.assertEqual(levels(result)['contract'], 'fail')
        self.assertIn('(passed, note)', result['checks'][1]['detail'])
        self.assertEqual(levels(result)['reference'], 'fail')

    def test_files_the_untouched_grade_writes_are_not_changes_of_solve(self):
        grade = GRADE.replace("    path = project / 'hello.txt'",
                              "    (project / 'grader.log').write_text('graded')\n    path = project / 'hello.txt'")
        grade = grade.replace("'reported': report_matches(evidence, r'(?i)hello')",
                              "'reported': (evidence['source_changes'] == ['hello.txt'], str(evidence['source_changes']))")
        result = casecheck.check(self.write(BUILD + grade + SOLVE))
        self.assertTrue(result['ok'], result)

    def test_cli_leaves_held_out_cases_out_without_holdout(self):
        self.write(BUILD + GRADE + SOLVE, TOML + 'holdout = true\n')
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                cli.main(['--config', str(self.cfg.file), 'check-case', '--case', 'demo-001'])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(['--config', str(self.cfg.file), 'check-case', '--holdout', '--json'])
        self.assertEqual(code, cli.EXIT['ok'])
        self.assertEqual(json.loads(out.getvalue())['cases'][0]['case'], 'demo-001')

    def test_a_wrong_solve_fails_and_names_the_assertion(self):
        wrong = SOLVE.replace("write_text('hello", "write_text('goodbye")
        result = casecheck.check(self.write(BUILD + GRADE + wrong))
        self.assertFalse(result['ok'])
        detail = result['checks'][-1]['detail']
        self.assertIn('wrote', detail)
        self.assertNotIn('reported', detail)

    def test_solve_evidence_is_validated(self):
        bad = SOLVE.replace("{'final_message': 'Wrote hello.txt.'}", "{'final_mesage': 'typo'}")
        result = casecheck.check(self.write(BUILD + GRADE + bad))
        self.assertEqual(levels(result)['reference'], 'fail')
        self.assertIn('final_mesage', result['checks'][-1]['detail'])

    def test_solve_sees_the_files_it_changed(self):
        source = SOLVE.replace("return {'final_message'", "return {'commands': ['true'], 'final_message'")
        grade = GRADE.replace("'reported': report_matches(evidence, r'(?i)hello')",
                              "'reported': (evidence['source_changes'] == ['hello.txt'] and evidence['terminal'], "
                              "str(evidence['source_changes']))")
        result = casecheck.check(self.write(BUILD + grade + source))
        self.assertTrue(result['ok'], result)

    def test_a_build_error_stops_the_checks(self):
        result = casecheck.check(self.write(BUILD.replace("return 'Write", "raise RuntimeError('no')\n    return 'Write")
                                            + GRADE))
        self.assertEqual(levels(result), {'build': 'fail'})

    def test_cli_exit_codes_and_json(self):
        self.write(BUILD + GRADE + SOLVE)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(['--config', str(self.cfg.file), 'check-case', '--json'])
        self.assertEqual(code, cli.EXIT['ok'])
        data = json.loads(out.getvalue())
        self.assertTrue(data['ok'])
        self.assertEqual(data['cases'][0]['case'], 'demo-001')
        self.write(BUILD + GRADE.replace("path.is_file() and path.read_text().strip() == 'hello'", 'True'))
        with contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(['--config', str(self.cfg.file), 'check-case'])
        self.assertEqual(code, cli.EXIT['config'])


class ShippedCasesTests(unittest.TestCase):
    def test_examples_pass(self):
        from seatrial import config, setup
        for name in setup.example_names():
            cfg = config.activate(config.load(setup.examples_root() / name / config.FILENAME))
            try:
                for result in casecheck.check_all(cases.discover(cfg.cases).values()):
                    self.assertTrue(result['ok'], result)
                    self.assertEqual(result['checks'][-1]['level'], 'ok', result)
            finally:
                config.deactivate()


if __name__ == '__main__':
    unittest.main()
