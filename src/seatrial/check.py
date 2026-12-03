"""`seatrial check`: what changed against the base branch, and the two arms that measure it.

One command, no flags: find the base branch, list what the branch changed since its merge
base (committed, staged, unstaged, and untracked), and sort it into the parts of an agent
setup that a trial mounts: skills, instruction files, an MCP configuration file, and the
model of each host in `[hosts.models]`. The base arm is the merge base; the head arm is the
working tree. Both arms share every other setting, so they differ only where the branch did.

Cases are picked by what they depend on: a skill change selects that skill's cases; a change
to instruction files, the MCP file, or a model selects every case. Changes to cases alone
leave the setup the same on both sides, so they are checked without model calls.
"""
import os
from pathlib import Path
import subprocess

from seatrial import arms, config, inventory, workspace
from seatrial import cases as case_index
from seatrial.workspace import WORKTREE

# Trials per arm at each look: stop at 5 when the verdict is clear, else go on to 10.
LOOKS = (5, 10)
# Reasons from cases.affected() that mean the mounted setup changed, not only a case.
SETUP_REASONS = ('skill ', 'skills file ')


def base_branch(cfg=None):
    """The ref to compare against: the pull request base in CI, else the remote default branch, else main.

    Raise ValueError when no candidate is a commit in the repository."""
    cfg = cfg or config.current()
    tried = []
    target = os.environ.get('GITHUB_BASE_REF')
    if target:
        tried += [f'origin/{target}', target]
    try:
        head = workspace.git('symbolic-ref', '--quiet', '--short', 'refs/remotes/origin/HEAD', cwd=cfg.root)
        tried.append(head)
    except (subprocess.CalledProcessError, OSError):
        pass
    tried += ['origin/main', 'origin/master', 'main', 'master']
    for ref in dict.fromkeys(tried):
        if not _commit(ref, cfg):
            continue
        local = ref.removeprefix('origin/')
        # A remote-tracking branch that a fetch has not updated lags the local one: take the newer.
        if local != ref and _commit(local, cfg) and _ancestor(ref, local, cfg):
            return local
        return ref
    raise ValueError('cannot find the base branch: no origin/HEAD, main, or master in this repository; '
                     'pass --base REF')


def _commit(ref, cfg):
    try:
        workspace.git('rev-parse', '--verify', '--quiet', ref + '^{commit}', cwd=cfg.root)
        return True
    except (subprocess.CalledProcessError, OSError):
        return False


def _ancestor(older, newer, cfg):
    try:
        workspace.git('merge-base', '--is-ancestor', older, newer, cwd=cfg.root)
        return True
    except (subprocess.CalledProcessError, OSError):
        return False


def detect(ref, cfg=None):
    """What the branch changed since its merge base with ref.

    Return {base, ref, top, paths, unseen, instructions, mcp, mcp_changed, models}: instructions
    are the instruction files to mount, relative to the project root, with `changed` listing the
    ones the branch touched; mcp is the MCP file to mount or None; models is {host: [base, head]}
    for each enabled host whose configured model changed."""
    cfg = cfg or config.current()
    found = workspace.changes(ref, flag='--base')
    top, base = found['top'], found['base']
    rels = [_relative(p, cfg.root) for p in found['paths']]
    rels = [r for r in rels if r is not None]
    changed = sorted(r for r in rels if inventory.is_instruction(r, cfg))
    instructions = []
    if changed or inventory.arm_paths(cfg):
        present = inventory.instruction_files(cfg) if changed else []
        instructions = sorted(set(inventory.arm_paths(cfg)) | set(changed) | set(present))
    mcp, mcp_changed = mcp_file(cfg, rels)
    return {'ref': ref, 'base': base, 'top': top, 'paths': found['paths'], 'unseen': found['unseen'],
            'instructions': instructions, 'instructions_changed': changed, 'mcp': mcp,
            'mcp_changed': mcp_changed, 'models': model_changes(cfg, base)}


def _relative(path, root):
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return None


def mcp_file(cfg, rels):
    """(path, changed) of the MCP file to mount: the one the branch changed, else the one every arm shares."""
    changed = [c for c in inventory.mcp_candidates(cfg) if c in rels]
    if len(changed) > 1:
        raise ValueError(f'several MCP files changed ({", ".join(changed)}); one check measures one; '
                         'compare them with `seatrial compare` and named arms')
    if changed:
        return changed[0], True
    return inventory.shared_mcp(cfg), False


def model_changes(cfg, base):
    """{host: [base model, head model]} for enabled hosts whose model changed since base."""
    before, after = inventory.models(cfg, base), inventory.models(cfg)
    return {host: [before[host], after[host]] for host in after if before[host] != after[host]}


def setups(found, cfg=None):
    """[base setup, head setup] for the detected change, each validated like a named arm."""
    cfg = cfg or config.current()
    skills = inventory.mounts_skills(cfg)
    sides = []
    short = workspace.git('rev-parse', '--short=12', found['base'], cwd=found['top'])
    for role, revision in (('base', short), ('head', WORKTREE)):
        setup = {'name': None, 'role': role, 'revision': revision}
        if not skills:
            setup['skills'] = False
        if found['instructions']:
            setup['files'] = [f for f in found['instructions'] if _present(revision, f)]
        if found['mcp'] and _present_mcp(revision, found['mcp']):
            setup['mcp'] = found['mcp']
        if found['models']:
            setup['model'] = {host: pair[0 if role == 'base' else 1] for host, pair in found['models'].items()}
        arms.check(setup)
        sides.append(setup)
    return sides


def _present(revision, path):
    try:
        workspace.arm_files(revision, [path])
        return True
    except ValueError:
        return False


def _present_mcp(revision, path):
    if revision == WORKTREE:
        return (config.current().root / path).is_file()
    try:
        from seatrial import arm_mcp
        arm_mcp.read({'revision': revision, 'mcp': path})
        return True
    except ValueError as error:
        if 'is not in revision' in str(error):
            return False
        raise


def reasons(cases, found):
    """{case id: reasons} for the cases the change affects: cases.affected() plus setup-wide changes."""
    because = case_index.affected(cases, found['paths'], found['top'])
    if not inventory.mounts_skills():  # Trials mount no skills folder, so its files change nothing they run.
        because = {case_id: kept for case_id, found_reasons in because.items()
                   if (kept := [r for r in found_reasons if not r.startswith(SETUP_REASONS)])}
    every = []
    if found['instructions_changed']:
        every.append('instruction files ' + ', '.join(found['instructions_changed']))
    if found['mcp_changed']:
        every.append(f'MCP file {found["mcp"]}')
    for host, (old, new) in found['models'].items():
        every.append(f'model {host}: {old} -> {new}')
    if every:
        for case_id in cases:
            because.setdefault(case_id, [])
            because[case_id] += [r for r in every if r not in because[case_id]]
    return because


def setup_changed(reasons_of_case, found):
    """True when a case's reasons include a change to what the trials mount, not only to the case."""
    if found['instructions_changed'] or found['mcp_changed'] or found['models']:
        return True
    return any(r.startswith(SETUP_REASONS) for r in reasons_of_case)


def looks(cap):
    """The sequential looks under the project's max_n."""
    return sorted({min(n, cap) for n in LOOKS})


def describe(found):
    """Short phrases for what changed, for the line that opens a check."""
    parts = []
    if found['instructions_changed']:
        parts.append('instruction files (' + ', '.join(found['instructions_changed']) + ')')
    if found['mcp_changed']:
        parts.append(f'MCP file {found["mcp"]}')
    for host, (old, new) in found['models'].items():
        parts.append(f'{host} model {old} -> {new}')
    return parts
