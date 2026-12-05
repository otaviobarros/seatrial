"""`seatrial ci`: write a GitHub Actions workflow that checks each pull request's setup change.

The workflow installs seatrial and the configured hosts' CLIs, signs each host in from a
repository secret, runs `seatrial check` with a cost cap, and posts the report as a pull
request comment. Each host adapter supplies its recipe (`ci_install`, `ci_secret`,
`ci_sign_in`), so this module names no host. Writing the file runs no trials.
"""
from pathlib import Path
import subprocess

from seatrial import __version__, config
from seatrial import hosts as registry

PATH = Path('.github/workflows/seatrial.yml')
DOCS = 'https://github.com/seatrial-sh/seatrial/blob/main/docs/ci.md'
SECRETS_PAGE = 'Settings > Secrets and variables > Actions > New repository secret'


class CiError(ValueError):
    """The workflow cannot be written as asked."""


def repository_root(start):
    """The Git top-level folder that holds start, or start itself outside a repository."""
    try:
        top = subprocess.run(['git', '-C', str(start), 'rev-parse', '--show-toplevel'],
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return Path(start).resolve()
    return Path(top).resolve()


def recipes(names):
    """Each host's CI recipe, in the given order; CiError names hosts without one."""
    found, missing = [], []
    for name in names:
        try:
            adapter = registry.get(name)
        except ValueError:
            missing.append(name)
            continue
        if adapter.ci_install is None or adapter.ci_secret is None:
            missing.append(name)
        else:
            found.append((name, adapter))
    if missing:
        raise CiError(f"no CI recipe for host {', '.join(missing)}; write the workflow by hand: {DOCS}")
    return found


def version_pin():
    """The seatrial release to install, so CI runs the version that wrote the workflow."""
    plain = __version__.replace('.', '').isdigit()
    return f'seatrial=={__version__}' if plain else 'seatrial'


def render(cfg, hosts, max_cost_usd, top):
    """The workflow text for these hosts."""
    found = recipes(hosts)
    folder = Path(cfg.root).resolve().relative_to(top).as_posix() if Path(cfg.root).resolve() != top else '.'
    summary = 'seatrial.md' if folder == '.' else f'{folder}/seatrial.md'
    lines = [
        '# Written by `seatrial ci`. On each pull request, seatrial checks the agent setup change',
        '# (skills, instruction files, MCP servers, model) against the base branch, posts the',
        '# verdict as a comment, and fails the job when a case regressed.',
        f'# How it works and how to change it: {DOCS}',
        'name: Agent setup',
        '',
        'on:',
        '  pull_request:',
        '',
        'permissions:',
        '  contents: read',
        '  pull-requests: write',
        '',
        'jobs:',
        '  check:',
        '    # Pull requests from forks get no secrets, so their trials could not sign in.',
        '    if: github.event.pull_request.head.repo.full_name == github.repository',
        '    runs-on: ubuntu-latest',
        '    timeout-minutes: 60',
    ]
    if folder != '.':
        lines += ['    defaults:', '      run:', f'        working-directory: {folder}']
    lines += [
        '    steps:',
        '      - uses: actions/checkout@v6',
        '        with:',
        '          fetch-depth: 0  # check reads the merge base',
        '      - name: Install seatrial and the agent CLIs',
        '        run: |',
        f'          pipx install {version_pin()}',
    ]
    lines += [f'          {line}' for _, adapter in found for line in adapter.ci_install]
    for name, adapter in found:
        if adapter.ci_sign_in:
            lines += [f'      - name: Sign in to {name}', '        env:',
                      f'          {adapter.ci_secret}: ${{{{ secrets.{adapter.ci_secret} }}}}',
                      '        run: |']
            lines += [f'          {line}' for line in adapter.ci_sign_in]
    lines += ['      - name: Check the setup change', '        env:']
    lines += [f'          {adapter.ci_secret}: ${{{{ secrets.{adapter.ci_secret} }}}}' for _, adapter in found]
    lines += [
        f'        run: seatrial check --max-cost-usd {max_cost_usd:g} --format comment --summary-file seatrial.md',
        '      - name: Comment on the pull request',
        f"        if: always() && hashFiles('{summary}') != ''",
        '        env:',
        '          GH_TOKEN: ${{ github.token }}',
        '          PR: ${{ github.event.pull_request.number }}',
        '        run: gh pr comment "$PR" --body-file seatrial.md',
    ]
    return '\n'.join(lines) + '\n', [{'name': adapter.ci_secret, 'host': name} for name, adapter in found]


def write(cfg, hosts=None, max_cost_usd=5.0, output=None, force=False, dry_run=False):
    """Write (or, with dry_run, only render) the workflow. Return a JSON-safe result."""
    hosts = list(hosts or cfg.hosts)
    if not hosts:
        raise CiError(f'no hosts to run; set [cases] hosts in {config.FILENAME}')
    if max_cost_usd < 0:
        raise CiError('--max-cost-usd must be 0 or more')
    top = repository_root(cfg.root)
    target = Path(output) if output else top / PATH
    target = target if target.is_absolute() else Path.cwd() / target
    content, secrets = render(cfg, hosts, max_cost_usd, top)
    try:
        shown = target.resolve().relative_to(top).as_posix()
    except ValueError:
        shown = str(target)
    existing = target.read_text() if target.is_file() else None
    if existing is not None and existing != content and not force and not dry_run:
        raise CiError(f'{shown} already exists and differs; pass --force to replace it, or --dry-run to see the new one')
    written = False
    if not dry_run and existing != content:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        written = True
    names = [s['name'] for s in secrets]
    names = names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]
    plural = 's' if len(secrets) > 1 else ''
    return {
        'ok': True, 'path': shown, 'written': written, 'unchanged': existing == content,
        'dry_run': dry_run, 'hosts': hosts, 'max_cost_usd': max_cost_usd, 'secrets': secrets,
        'secrets_page': SECRETS_PAGE, 'content': content,
        'next': (f'Add the repository secret{plural} {names} on GitHub ({SECRETS_PAGE}), then commit {shown}. '
                 'The first pull request that changes the agent setup runs the check; each run stops at '
                 f'${max_cost_usd:g} of host-reported cost.'),
    }
