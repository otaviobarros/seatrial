"""The agent setup of a project: what a trial can mount, and which changed paths belong to it.

A setup has four parts: skills (the configured skills folder), instruction files (files a
host reads, such as AGENTS.md, plus any path an arm mounts with `files`), an MCP
configuration file (`.mcp.json`, or an arm's `mcp`), and the model of each enabled host
(`[hosts.models]`, else the adapter default). Docs that the instruction files point to, with
a Markdown link or an `@path` import, belong to the instruction files. `seatrial check` sorts
a branch's changes with these rules, and `seatrial init` takes the baseline arms from
snapshot(); anything that lists or snapshots a project's setup reads the same ones.
"""
from fnmatch import fnmatchcase
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tomllib

from seatrial import arms, config, workspace
from seatrial import hosts as registry

MCP_FILES = ('.mcp.json',)  # Project MCP files a host reads at the project root, besides any arm's `mcp`.
# Docs an instruction file can point to. Other linked files, such as source code or package.json,
# belong to the project a case builds, not to the setup.
DOC_SUFFIXES = ('.md', '.mdx', '.markdown', '.txt', '.rst')
LINK = re.compile(r'\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)')  # [text](path "title")
# @path, as Claude Code imports it, including @./path and dot folders such as @.claude/notes.md.
IMPORT = re.compile(r'(?:^|(?<=\s))@([A-Za-z0-9_.][A-Za-z0-9_./-]*)')
FENCE = re.compile(r'^(```|~~~).*?^\1', re.M | re.S)
IMPORT_DEPTH = 5  # Hops of @imports a host follows from an instruction file.
MAX_DOCS = 50
MAX_NESTED = 100
NESTED_DEPTH = 6  # Folder levels below the root that the search for nested instruction files reaches.
MAX_BYTES = 1_000_000


def adapters(cfg=None):
    """The adapters of the enabled hosts that are registered."""
    cfg = cfg or config.current()
    return [registry.get(h) for h in cfg.hosts if h in registry.available()]


def instruction_patterns(cfg=None, every_host=False):
    """Instruction-file patterns the enabled hosts read, or every registered host, relative to the project root."""
    found = registry.available().values() if every_host else adapters(cfg)
    return list(dict.fromkeys(p for a in found for p in a.instruction_files))


def arm_paths(cfg=None):
    """Paths the configured arms mount with `files`."""
    cfg = cfg or config.current()
    return list(dict.fromkeys(f for setup in cfg.arms.values() for f in setup.get('files') or ()))


def is_instruction(rel, cfg=None):
    """True when a project-relative path is an instruction file or lies under an arm's `files` path.

    Patterns without a folder match the project root only: a nested AGENTS.md counts when an arm lists
    it, as `init` does in arm `current`, since a trial project built from a repository snapshot holds
    its folder."""
    cfg = cfg or config.current()
    if any(rel == f or PurePosixPath(rel).is_relative_to(f) for f in arm_paths(cfg)):
        return True
    return any(fnmatchcase(rel, p) for p in instruction_patterns(cfg)) and not is_evaluation_input(rel)


def instruction_files(cfg=None, every_host=False):
    """Instruction files in the working tree, relative to the project root, sorted. every_host also lists
    files that only a host the project does not enable reads, such as CLAUDE.md in a Codex project."""
    cfg = cfg or config.current()
    found = {p.relative_to(cfg.root).as_posix() for pattern in instruction_patterns(cfg, every_host)
             for p in cfg.root.glob(pattern) if p.is_file()}
    return sorted(r for r in found if not is_evaluation_input(r))


def nested_instruction_files(cfg=None, every_host=False):
    """Instruction files in subfolders that a host reads by name, such as pkg/AGENTS.md, relative to the
    project root, sorted; at most MAX_NESTED.

    A trial project built from a snapshot of the repository holds these folders, so an arm that should
    run without the setup must not get them: listing them in arm `current` leaves them out of the
    snapshot and gives them to that arm only. Folders a tool generates, linked worktrees, the skills
    folder, and evaluation inputs (case fixtures hold their own) are skipped."""
    cfg = cfg or config.current()
    from seatrial import setup
    names = [p for p in instruction_patterns(cfg, every_host) if '/' not in p]
    skills = cfg.skills if arms.has_skills(cfg) and cfg.skills != cfg.root else None
    found = []
    for current, directories, files in os.walk(cfg.root):
        here = Path(current)
        rel = here.relative_to(cfg.root)
        directories[:] = sorted(d for d in directories if d != '.git' and d not in setup.SKIP
                                and (not d.startswith('.') or d in setup.DOT_FOLDERS)
                                and not setup.linked_worktree(here / d)
                                and not (skills and (here / d).resolve() == skills)
                                and not is_evaluation_input((rel / d).as_posix()))
        if len(rel.parts) >= NESTED_DEPTH:
            directories[:] = []
        if not rel.parts:
            continue  # instruction_files() lists the root's own.
        found += [(rel / name).as_posix() for name in sorted(files)
                  if any(fnmatchcase(name, p) for p in names) and (here / name).is_file()
                  and not is_evaluation_input((rel / name).as_posix())]
        if len(found) >= MAX_NESTED:
            break
    return sorted(found[:MAX_NESTED])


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


def linked_docs(files, cfg=None):
    """Docs the instruction files point to, relative to the project root, sorted; at most MAX_DOCS.

    An `@path` import loads with the file that names it, so imports are followed through the docs
    they name, up to IMPORT_DEPTH hops. A Markdown link is followed one hop, from an instruction file
    only: a doc's own links lead the agent further only if it reads them. Links inside fenced code,
    URLs, paths outside the project, files under the skills folder, and evaluation inputs are left out."""
    cfg = cfg or config.current()
    # followed: files whose imports are queued. A doc first reached by a link is listed but not followed;
    # an import of it later must still follow its own imports.
    listed, followed, found = set(files), set(files), []
    queue = [(rel, 0) for rel in files]
    while queue and len(found) < MAX_DOCS:
        rel, depth = queue.pop(0)
        try:
            path = cfg.root / rel
            if path.stat().st_size > MAX_BYTES:
                continue
            text = FENCE.sub('', path.read_text(errors='replace'))
        except OSError:
            continue
        targets = [(m, True) for m in IMPORT.findall(text)]
        if depth == 0:
            targets += [(m, False) for m in LINK.findall(text)]
        for raw, imported in targets:
            target = _doc(raw, rel, cfg)
            if target is None:
                continue
            if target not in listed:
                listed.add(target)
                found.append(target)
            if imported and target not in followed and depth + 1 < IMPORT_DEPTH:
                followed.add(target)
                queue.append((target, depth + 1))
    return sorted(found[:MAX_DOCS])


def _doc(raw, source, cfg):
    """The project-relative path a link in `source` names when it is a doc the setup holds, else None."""
    raw = raw.split('#', 1)[0].split('?', 1)[0].rstrip('.,;:!')  # "see @docs/a.md." ends a sentence.
    if not raw or ':' in raw or raw.startswith(('/', '~')) or not raw.lower().endswith(DOC_SUFFIXES):
        return None
    rel = os.path.normpath(PurePosixPath(source).parent / raw)
    rel = PurePosixPath(rel.replace(os.sep, '/'))
    if rel.is_absolute() or '..' in rel.parts or '.git' in rel.parts or not (cfg.root / rel).is_file():
        return None
    if arms.has_skills(cfg) and cfg.skills != cfg.root and (cfg.root / rel).resolve().is_relative_to(cfg.skills):
        return None  # The skills folder mounts as a plugin, not as files.
    rel = rel.as_posix()
    return None if is_evaluation_input(rel) else rel


def project_models(cfg=None):
    """{host: model or None}: the model each enabled host's own project settings choose."""
    cfg = cfg or config.current()
    return {a.name: _project_model(a, cfg.root) for a in adapters(cfg)}


def _project_model(adapter, root):
    """adapter.project_model(root) as a non-empty string, or None. A third-party adapter's error stops nothing."""
    try:
        value = adapter.project_model(root)
    except Exception:
        return None
    return value if isinstance(value, str) and value else None


def snapshot(cfg=None, every_host=False):
    """The setup in the working tree: {skills, instructions, docs, mcp, models, project_models}.

    models are what trials run; project_models are what the project's own host settings choose.
    every_host lists instruction files for every registered host, not only the enabled ones."""
    cfg = cfg or config.current()
    from seatrial import setup
    instructions = list(dict.fromkeys(instruction_files(cfg, every_host) + nested_instruction_files(cfg, every_host)))
    return {'skills': setup.skill_names(cfg) if mounts_skills(cfg) else [],
            'instructions': instructions,
            'docs': linked_docs(instructions, cfg),
            'mcp': [m for m in mcp_candidates(cfg) if (cfg.root / m).is_file()],
            'models': models(cfg), 'project_models': project_models(cfg)}
