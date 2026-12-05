"""The Claude Code and Codex plugin in plugins/seatrial, which ships the seatrial skill.

plugins/seatrial is one plugin with two manifests: .claude-plugin/plugin.json for Claude Code and
the portable Agent Plugins manifest plugin.json (https://agent-plugins.org), which Codex and other
clients read, with Codex listing data under extensions["com.openai"]. Each host has a marketplace at
the repository root: .claude-plugin/marketplace.json and .agents/plugins/marketplace.json.
release-please bumps both manifest versions with the package. Plugin directories scan only the
plugin folder, so it holds no code. These checks catch drift; CI also validates the files with each
host's CLI.
"""
import json
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
NAME = 'seatrial'
PLUGIN = ROOT / 'plugins' / NAME
SOURCE = './plugins/seatrial'


def load(relative, base=ROOT):
    return json.loads((base / relative).read_text())


class PluginManifestTest(unittest.TestCase):
    def setUp(self):
        self.version = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['version']
        self.claude = load('.claude-plugin/plugin.json', PLUGIN)
        self.portable = load('plugin.json', PLUGIN)
        self.openai = self.portable['extensions']['com.openai']

    def test_manifests_name_the_plugin_and_match_the_package_version(self):
        for manifest in (self.claude, self.portable):
            self.assertEqual(manifest['name'], NAME)
            self.assertEqual(manifest['version'], self.version)

    def test_manifests_agree_on_shared_metadata(self):
        for key in ('description', 'author', 'homepage', 'repository', 'license', 'keywords'):
            self.assertEqual(self.claude[key], self.portable[key], key)

    def test_release_please_bumps_both_manifests(self):
        extra = load('release-please-config.json')['packages']['.']['extra-files']
        bumped = {entry['path'] for entry in extra if entry.get('jsonpath') == '$.version'}
        self.assertEqual(bumped, {'plugins/seatrial/.claude-plugin/plugin.json', 'plugins/seatrial/plugin.json'})

    def test_plugin_files_exist(self):
        self.assertTrue((PLUGIN / 'skills' / NAME / 'SKILL.md').is_file())  # Both hosts read skills/.
        self.assertTrue((PLUGIN / self.openai['onboardingSkill']).is_file())
        interface = self.openai['interface']
        icons = {self.claude['icon'], *(interface[key] for key in ('logo', 'logoDark', 'composerIcon', 'composerIconDark'))}
        for icon in icons:
            self.assertTrue((PLUGIN / icon).is_file(), icon)

    def test_plugin_folder_holds_no_code(self):
        # Directory scans read only this folder; an unverified publisher may ship only these types.
        allowed = {'.md', '.json', '.png', ''}
        found = {p.suffix for p in PLUGIN.rglob('*') if p.is_file()}
        self.assertLessEqual(found, allowed)

    def test_portable_manifest_uses_only_schema_fields(self):
        # The Agent Plugins schema is closed: client data goes under extensions.
        allowed = {'$schema', 'name', 'version', 'description', 'author', 'homepage', 'repository',
                   'license', 'keywords', 'extensions'}
        self.assertEqual(self.portable['$schema'], 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json')
        self.assertLessEqual(set(self.portable), allowed)

    def test_codex_listing_fits_the_submission_limits(self):
        interface = self.openai['interface']
        self.assertLessEqual(len(interface['displayName']), 30)
        self.assertLessEqual(len(interface['shortDescription']), 30)
        self.assertLessEqual(len(interface['defaultPrompt']), 3)
        self.assertTrue(all(len(prompt) <= 128 for prompt in interface['defaultPrompt']))


class MarketplaceTest(unittest.TestCase):
    def test_claude_marketplace_lists_the_root_plugin(self):
        market = load('.claude-plugin/marketplace.json')
        self.assertEqual(market['name'], NAME)
        self.assertEqual([(p['name'], p['source']) for p in market['plugins']], [(NAME, SOURCE)])
        # Claude Code shows the entry's description, so it must say what the manifest says.
        manifest = load('.claude-plugin/plugin.json', PLUGIN)
        self.assertEqual(market['plugins'][0]['description'], manifest['description'])

    def test_codex_marketplace_lists_the_root_plugin(self):
        market = load('.agents/plugins/marketplace.json')
        self.assertEqual(market['name'], NAME)
        entries = [(p['name'], p['source']) for p in market['plugins']]
        self.assertEqual(entries, [(NAME, {'source': 'local', 'path': SOURCE})])


if __name__ == '__main__':
    unittest.main()
