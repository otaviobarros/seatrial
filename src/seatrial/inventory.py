"""The agent setup of a project: what a trial can mount, and which changed paths belong to it.

A setup has four parts: skills (the configured skills folder), instruction files (files a
host reads, such as AGENTS.md, plus any path an arm mounts with `files`), an MCP
configuration file (`.mcp.json`, or an arm's `mcp`), and the model of each enabled host
(`[hosts.models]`, else the adapter default). `seatrial check` sorts a branch's changes with
these rules; anything that lists or snapshots a project's setup reads the same ones.
"""
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
import subprocess
import tomllib

from seatrial import arms, config, workspace
from seatrial import hosts as registry

MCP_FILES = ('.mcp.json',)  # Project MCP files a host reads at the project root, besides any arm's `mcp`.


def adapters(cfg=None):
    """The adapters of the enabled hosts that are registered."""
    cfg = cfg or config.current()
    return [registry.get(h) for h in cfg.hosts if h in registry.available()]


def instruction_patterns(cfg=None):
    """Instruction-file patterns the enabled hosts read, relative to the project root."""
    return list(dict.fromkeys(p for a in adapters(cfg) for p in a.instruction_files))


def arm_paths(cfg=None):
    """Paths the configured arms mount with `files`."""
    cfg = cfg or config.current()
    return list(dict.fromkeys(f for setup in cfg.arms.values() for f in setup.get('files') or ()))


def is_instruction(rel, cfg=None):
    """True when a project-relative path is an instruction file or lies under an arm's `files` path.

    Patterns without a folder match the project root only: a nested AGENTS.md belongs to its folder,
    which no trial project has."""
    cfg = cfg or config.current()
    if any(rel == f or PurePosixPath(rel).is_relative_to(f) for f in arm_paths(cfg)):
        return True
    return any(fnmatchcase(rel, p) for p in instruction_patterns(cfg)) and not is_evaluation_input(rel)


def instruction_files(cfg=None):
    """Instruction files in the working tree, relative to the project root, sorted."""
    cfg = cfg or config.current()
    found = {p.relative_to(cfg.root).as_posix() for pattern in instruction_patterns(cfg)
             for p in cfg.root.glob(pattern) if p.is_file()}
    return sorted(r for r in found if not is_evaluation_input(r))


def mcp_candidates(cfg=None):
    """MCP configuration files a setup can mount: `.mcp.json` and every arm's `mcp`."""
    cfg = cfg or config.current()
    return list(dict.fromkeys([*MCP_FILES, *(s['mcp'] for s in cfg.arms.values() if s.get('mcp'))]))


def shared_mcp(cfg=None):
    """The MCP file every configured arm mounts, or None."""
    cfg = cfg or config.current()
    found = {s.get('mcp') or None for s in cfg.arms.values()}
    return found.pop() if len(found) == 1 and None not in found else None


def mounts_skills(cfg=None):
    """True unless the project has no skills or every configured arm turns them off."""
    cfg = cfg or config.current()
    return arms.has_skills(cfg) and not (cfg.arms and all(s.get('skills') is False for s in cfg.arms.values()))


def models(cfg=None, revision=None):
    """{host: model} for the enabled hosts: `[hosts.models]` at a commit, or in the active file when
    revision is None; the adapter default for a host the file leaves out."""
    cfg = cfg or config.current()
    listed = cfg.models if revision is None else _models_at(cfg, revision)
    return {a.name: listed.get(a.name) or a.default_model for a in adapters(cfg)}


def _models_at(cfg, revision):
    if not cfg.file:
        return {}
    try:
        top = Path(workspace.git('rev-parse', '--show-toplevel', cwd=cfg.root)).resolve()
        rel = Path(cfg.file).resolve().relative_to(top).as_posix()
        text = workspace.git('show', f'{revision}:{rel}', cwd=top, strip=False)
        listed = (tomllib.loads(text).get('hosts') or {}).get('models') or {}
    except (subprocess.CalledProcessError, OSError, ValueError, AttributeError):
        return {}
    return listed if isinstance(listed, dict) else {}


def is_evaluation_input(rel):
    """True for a path no arm may mount: the cases, the run state, the configuration, and graders' inputs."""
    try:
        workspace._check_inputs([rel])
    except ValueError:
        return True
    return False


def snapshot(cfg=None):
    """The setup in the working tree: {skills, instructions, mcp, models}."""
    cfg = cfg or config.current()
    from seatrial import setup
    return {'skills': setup.skill_names(cfg) if mounts_skills(cfg) else [],
            'instructions': instruction_files(cfg),
            'mcp': [m for m in mcp_candidates(cfg) if (cfg.root / m).is_file()],
            'models': models(cfg)}
