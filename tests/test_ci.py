"""`seatrial ci`: the pull request workflow it writes, with no model calls."""
import json
import unittest

from seatrial import ci
from tests.test_runner import FakeProject


class CiTests(FakeProject, unittest.TestCase):
    def ci(self, *argv):
        ok, out = self.cli('ci', '--json', *argv)
        return ok, json.loads(out)

    def workflow(self):
        return (self.root / ci.PATH).read_text()

    def test_writes_a_workflow_for_each_host(self):
        ok, data = self.ci('--host', 'claude', '--host', 'codex')
        self.assertTrue(ok)
        self.assertEqual((data['path'], data['written']), ('.github/workflows/seatrial.yml', True))
        self.assertEqual([s['name'] for s in data['secrets']], ['ANTHROPIC_API_KEY', 'OPENAI_API_KEY'])
        text = self.workflow()
        self.assertEqual(text, data['content'])
        self.assertIn('pipx install seatrial', text)
        self.assertIn('npm install --global @anthropic-ai/claude-code', text)
        self.assertIn('npm install --global @openai/codex', text)
        self.assertIn('codex login', text)  # Codex signs in once, before the check.
        self.assertIn('ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}', text)
        self.assertIn('seatrial check --max-cost-usd 5 --format comment --summary-file seatrial.md', text)
        self.assertIn('fetch-depth: 0', text)
        self.assertIn('ANTHROPIC_API_KEY and OPENAI_API_KEY', data['next'])

    def test_one_host_needs_no_sign_in_step(self):
        ok, data = self.ci('--host', 'claude', '--max-cost-usd', '2.5')
        self.assertTrue(ok)
        text = self.workflow()
        self.assertNotIn('codex', text)
        self.assertNotIn('Sign in', text)
        self.assertIn('--max-cost-usd 2.5 ', text)
        self.assertEqual(data['secrets'], [{'name': 'ANTHROPIC_API_KEY', 'host': 'claude'}])

    def test_dry_run_writes_nothing(self):
        ok, data = self.ci('--host', 'claude', '--dry-run')
        self.assertTrue(ok)
        self.assertFalse(data['written'])
        self.assertFalse((self.root / ci.PATH).exists())
        self.assertIn('name: Agent setup', data['content'])

    def test_never_replaces_a_different_workflow_without_force(self):
        target = self.root / ci.PATH
        target.parent.mkdir(parents=True)
        target.write_text('name: mine\n')
        ok, data = self.ci('--host', 'claude')
        self.assertFalse(ok)
        self.assertIn('--force', data['error'])
        self.assertEqual(target.read_text(), 'name: mine\n')
        ok, data = self.ci('--host', 'claude', '--force')
        self.assertTrue(ok and data['written'])

    def test_rewriting_the_same_workflow_is_a_no_op(self):
        self.assertTrue(self.ci('--host', 'claude')[0])
        ok, data = self.ci('--host', 'claude')
        self.assertTrue(ok)
        self.assertEqual((data['written'], data['unchanged']), (False, True))

    def test_a_host_without_a_recipe_is_an_error(self):
        ok, data = self.ci('--host', 'fake')
        self.assertFalse(ok)
        self.assertIn('no CI recipe for host fake', data['error'])
        self.assertFalse((self.root / ci.PATH).exists())

    def test_a_project_below_the_repository_root_runs_there(self):
        top = self.root.parent
        content, _ = ci.render(self.cfg, ['claude'], 5, top)
        folder = self.root.name
        self.assertIn(f'working-directory: {folder}', content)
        self.assertIn(f"hashFiles('{folder}/seatrial.md')", content)


if __name__ == '__main__':
    unittest.main()
