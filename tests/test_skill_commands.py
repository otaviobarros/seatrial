"""Drift between what the skill and the docs tell an agent to run and what the CLI accepts.

Every `seatrial ...` command in skills/**/*.md, README.md, and docs/*.md must parse with the real
argparse parser: no unknown command, no unknown flag, no bad choice. Values that are placeholders,
such as `--n N` or `--case <id>`, count as valid. No model calls; it runs in CI on every push.

The journey check makes the skill name every command of the journey. It is off until the skill
rewrite lands: set REQUIRE_JOURNEY to True then. Never edit the skill only to pass this test.
"""
import argparse
from pathlib import Path
import re
import shlex
import tempfile
import unittest
from unittest import mock

from seatrial import cli

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / 'skills'
DOCS = [ROOT / 'README.md', *sorted((ROOT / 'docs').glob('*.md'))]
# The commands the skill must teach: set up, see where the project is, write and check cases, check a
# change, and read a result.
JOURNEY = ('init', 'status', 'new-case', 'check-case', 'check', 'report')
REQUIRE_JOURNEY = False

# A command is a shell segment that starts with `seatrial` (or `uvx seatrial`, pinned or not).
START = re.compile(r'^(?:uvx\s+)?seatrial(?:@\S+)?(?=\s|$)')
SEGMENT = re.compile(r'\$\(|&&|\|\||[;|`(]')
CODE_SPAN = re.compile(r'`([^`\n]+)`')
FENCE = re.compile(r'^\s*(```|~~~)')
TEMPLATE = re.compile(r'\$\{\{[^}]*\}\}|\$\{[^}]*\}')  # CI expressions and shell variables are values.
STOP = re.compile(r'\s(?:>|2>|#)')  # Redirects and comments end a command.
PLACEHOLDER = re.compile(r'^(?:<[^>]+>|\[[^\]]*\]|[A-Z][A-Z0-9_]*(?:=[A-Z][A-Z0-9_,]*)?|\.\.\.|…)$')


class ParseError(Exception):
    pass


def snippets(path):
    """(line number, text) of each code span and each line inside a fenced block."""
    inside = False
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if FENCE.match(line):
            inside = not inside
            continue
        if inside:
            yield number, line.strip().removeprefix('$ ')
        else:
            for span in CODE_SPAN.findall(line):
                yield number, span


def commands(path):
    """(line number, argv after `seatrial`) for each seatrial command in a Markdown file."""
    for number, text in snippets(path):
        for segment in SEGMENT.split(text):
            match = START.match(segment.strip())
            if not match:
                continue
            rest = STOP.split(segment.strip()[match.end():] + ' ', maxsplit=1)[0].replace('\\', ' ')
            rest = TEMPLATE.sub('VALUE', rest)
            try:
                argv = shlex.split(rest)
            except ValueError:
                argv = rest.split()
            yield number, argv



def check(argv):
    """Raise ParseError when the parser refuses argv for a reason other than a placeholder value."""
    def refuse(self, message):
        raise ParseError(message)

    filled = ['1' if PLACEHOLDER.match(token) and index and argv[index - 1].startswith('--') else token
              for index, token in enumerate(argv)]
    filled = [token for token in filled if not PLACEHOLDER.match(token) or token.startswith('-')]
    with mock.patch.object(cli.Parser, 'error', refuse), mock.patch.object(argparse.ArgumentParser, 'exit'), \
            mock.patch('sys.stdout'), mock.patch('sys.stderr'):
        cli.build_parser().parse_args(filled)


def problems(paths):
    found, named = [], set()
    for path in paths:
        for number, argv in commands(path):
            where = f'{path.relative_to(ROOT)}:{number}: seatrial {shlex.join(argv)}'
            words = [a for a in argv if not a.startswith('-') and not PLACEHOLDER.match(a)]
            if words:
                named.add(words[0])
            try:
                check(argv)
            except ParseError as error:
                # A bare command in prose, such as "runs `seatrial compare`", names it; it is not a command line.
                if len(argv) == 1 and 'arguments are required' in str(error):
                    continue
                found.append(f'{where}: {error}')
    return found, named


class SkillCommandTests(unittest.TestCase):
    def test_the_extractor_reads_spans_blocks_and_stops_at_pipes(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        sample = Path(folder.name) / 'sample.md'
        sample.write_text('Run `seatrial check --dry-run --json | jq .count`.\n\n```sh\n'
                          'uvx seatrial@0.6.0 compare --base main --n N   # plan first\n```\n')
        self.assertEqual([argv for _, argv in commands(sample)],
                         [['check', '--dry-run', '--json'], ['compare', '--base', 'main', '--n', 'N']])
        check(['compare', '--base', 'main', '--n', 'N'])
        with self.assertRaisesRegex(ParseError, 'unrecognized'):
            check(['check', '--no-such-flag'])
        with self.assertRaisesRegex(ParseError, 'invalid choice'):
            check(['no-such-command'])

    def test_every_command_in_the_skills_parses(self):
        found, _ = problems(sorted(SKILLS.rglob('*.md')))
        self.assertEqual(found, [], 'the skill names commands or flags the CLI does not accept')

    def test_every_command_in_the_docs_parses(self):
        found, _ = problems(DOCS)
        self.assertEqual(found, [], 'the docs name commands or flags the CLI does not accept')

    def test_the_skill_teaches_every_journey_command(self):
        if not REQUIRE_JOURNEY:
            self.skipTest('enable REQUIRE_JOURNEY once the skill rewrite lands')
        _, named = problems(sorted(SKILLS.rglob('*.md')))
        self.assertEqual([c for c in JOURNEY if c not in named], [], 'journey commands the skill never mentions')

    def test_journey_commands_exist(self):
        for command in JOURNEY:
            check([command, '--help']) if command != 'report' else check(['report'])


if __name__ == '__main__':
    unittest.main()
