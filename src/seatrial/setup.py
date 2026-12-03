"""Project setup (`init`) and environment checks (`doctor`)."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

from seatrial import config, ui
from seatrial import cases as case_index
from seatrial import hosts as registry
from seatrial.ports import doctor_check, reads_instructions
from seatrial.templates import (CASE_PY, CASE_TOML, EXAMPLE_PY, FIXTURE_README, SETUP_ABOUT, SETUP_PY,
                                toml_string)

SKIP = {'node_modules', 'venv', '__pycache__', 'dist', 'build', 'worktrees'}
# Hidden folders that hold a project's own agent skills. Other dot folders hold copies:
# worktrees, scratch space, and release staging.
DOT_FOLDERS = {'.claude', '.agents', '.codex', '.github'}


def linked_worktree(folder):
    """A linked worktree's .git file points into <repo>/.git/worktrees; a submodule's into modules."""
    marker = folder / '.git'
    try:
        return marker.is_file() and '/worktrees/' in marker.read_text(errors='replace')
    except OSError:
        return False


def find_skills(root, depth=5):
    """Candidate skill folders under root: (path, layout, namespace, skill names)."""
    root = Path(root).resolve()
    found = {}
    for current, directories, files in os.walk(root):
        rel = Path(current).relative_to(root)
        directories[:] = [d for d in directories if d not in SKIP and (not d.startswith('.') or d in DOT_FOLDERS)
                          and not linked_worktree(Path(current) / d)]
        if len(rel.parts) >= depth:
            directories[:] = []
        if 'SKILL.md' in files:
            skill = Path(current)
            folder = skill.parent
            plugin = folder.parent if folder.name == 'skills' else None
            if plugin and (plugin / '.claude-plugin/plugin.json').is_file():
                key, layout = plugin, 'plugin'
            else:
                key, layout = folder, 'skills'
            entry = found.setdefault(key, {'path': key, 'layout': layout, 'skills': []})
            entry['skills'].append(skill.name)
            directories[:] = []
    result = []
    for entry in found.values():
        namespace = config.plugin_name(entry['path'], entry['layout']) or entry['path'].name
        if entry['layout'] == 'skills' and entry['path'].name == 'skills':
            namespace = entry['path'].parent.name  # A folder named skills says nothing; use its project.
        result.append({**entry, 'namespace': namespace, 'skills': sorted(entry['skills'])})
    return sorted(result, key=lambda e: (-len(e['skills']), str(e['path'])))


def skill_names(cfg):
    base = cfg.skills / 'skills' if cfg.layout == 'plugin' else cfg.skills
    return sorted(p.parent.name for p in base.glob('*/SKILL.md'))


def relative(path, root):
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix() or '.'
    except ValueError:
        return str(path)


# What a project without skills can compare, for the init question. A fourth answer, None,
# writes arms that differ in nothing yet.
SETUPS = {'instructions': 'Instruction files', 'mcp': 'MCP servers', 'model': 'Model upgrade'}
SMOKE_GROUP = 'agent'  # The case group of the skill-free smoke case; no skill has this name.


def init(root, skills=None, layout=None, namespace=None, cases='evals/cases', hosts=None,
         name=None, example=True, force=False, prompt=False):
    """Write seatrial.toml and an example case. Return a dict describing what was written.

    Without skills to find, write arms that turn skills off instead: see init_without_skills."""
    root = Path(root).resolve()
    target = root / config.FILENAME
    if target.exists() and not force:
        raise config.ConfigError(f'{target} exists; pass --force to replace it')
    candidates = find_skills(root)
    if skills is None:
        if not candidates:
            return init_without_skills(root, cases, hosts, name, example, prompt)
        chosen = candidates[0]
        if prompt and len(candidates) > 1:
            chosen = ui.choose('Which folder holds the skills to evaluate?',
                               [(c, f"{relative(c['path'], root)}  {ui.style(c['layout'], 'cyan')}  "
                                    f"{ui.style(str(len(c['skills'])) + ' skills', 'dim')}") for c in candidates])
        skills, layout = relative(chosen['path'], root), layout or chosen['layout']
        namespace = namespace or chosen['namespace']
    path = (root / skills).resolve()
    if not path.is_dir():
        raise config.ConfigError(f'skills folder {path} does not exist')
    if layout is None:
        layout = 'plugin' if (path / 'skills').is_dir() else 'skills'
    namespace = namespace or config.plugin_name(path, layout) or path.name
    available = sorted(registry.available())
    hosts = hosts or [h for h in ('codex', 'claude') if h in available]
    if prompt:
        namespace = ui.ask('Plugin namespace for Claude (/<namespace>:<skill>)', namespace)
        cases, hosts, example = ask_common(cases, hosts, example, available)
    check_hosts(hosts, available)
    target.write_text(config.render(name or root.name, skills, layout, namespace, cases, hosts))
    written = [str(target)]
    cfg = config.activate(config.load(target))
    cfg.cases.mkdir(parents=True, exist_ok=True)
    names = skill_names(cfg)
    example_id = f'{names[0]}-smoke-001' if names else None
    if (example and names and case_index.ID.match(example_id)
            and example_id not in case_index.discover(cfg.cases)):
        written += new_case(cfg, names[0], example_id, example=True)
    return {'config': str(target), 'setup': 'skills', 'skills': str(path), 'layout': layout, 'namespace': namespace,
            'skills_found': names, 'cases': str(cfg.cases), 'hosts': hosts, 'arms': [], 'files': [],
            'note': None, 'written': written}


def ask_common(cases, hosts, example, available):
    """The init questions every project gets: case folder, hosts, and the example case."""
    cases = ui.ask('Folder for eval cases', cases)
    detected = [h for h in available if shutil.which(h)]
    hosts = ui.choose_many('Which agent CLIs (hosts) should run the cases?',
                           [(h, h + (ui.style('  installed', 'green') if h in detected else
                                     ui.style('  not found on PATH', 'dim'))) for h in available],
                           preselected=detected or hosts)
    example = ui.confirm('Create a runnable example case?', example)
    return cases, hosts, example


def check_hosts(hosts, available):
    unknown = [h for h in hosts if h not in available]
    if unknown:
        raise config.ConfigError(f'unknown hosts {unknown}; registered: {available}')


def instruction_files(root):
    """Instruction files in root that some registered host reads, such as AGENTS.md, sorted."""
    patterns = dict.fromkeys(p for a in registry.available().values() for p in a.instruction_files)
    return sorted({p.relative_to(root).as_posix() for pattern in patterns for p in root.glob(pattern)
                   if p.is_file()})


def init_without_skills(root, cases, hosts, name, example, prompt):
    """Write a seatrial.toml for a project with no SKILL.md: two arms with skills off.

    The setup is what the arms compare: instruction files, MCP servers, or models. On a
    terminal the user picks it; otherwise it is instruction files when root has some."""
    files = instruction_files(root)
    available = sorted(registry.available())
    hosts = hosts or [h for h in ('codex', 'claude') if h in available]
    chosen = 'instructions' if files else None
    if prompt:
        print(ui.info(f'No SKILL.md under {root}. seatrial can compare other agent setups instead, '
                      'or run init again with --skills PATH if your skills live elsewhere.'))
        found = ui.style('  ' + ', '.join(files) if files else '  none found', 'dim')
        chosen = ui.choose('What do you want to compare?',
                           [('instructions', SETUPS['instructions'] + found), ('mcp', SETUPS['mcp']),
                            ('model', SETUPS['model'])])
        cases, hosts, example = ask_common(cases, hosts, example, available)
    check_hosts(hosts, available)
    if chosen == 'instructions' and not files:
        chosen = None
    arms, text, note = skill_free_arms(chosen, files, hosts)
    target = root / config.FILENAME
    target.write_text(config.render(name or root.name, '.', 'skills', None, cases, hosts, arms=text))
    written = [str(target)]
    cfg = config.activate(config.load(target))
    note = '; '.join(filter(None, [note, head_problem(cfg, files)]))
    cfg.cases.mkdir(parents=True, exist_ok=True)
    case_id = f'{SMOKE_GROUP}-smoke-001'
    if (example and case_id not in case_index.discover(cfg.cases)
            and not (cfg.cases / SMOKE_GROUP / case_id).exists()):
        written += setup_case(cfg, case_id, chosen)
    return {'config': str(target), 'setup': chosen or 'none', 'skills': str(cfg.skills), 'layout': 'skills',
            'namespace': None, 'skills_found': [], 'cases': str(cfg.cases), 'hosts': hosts, 'arms': arms,
            'files': files, 'note': note or None, 'written': written}


def head_problem(cfg, files):
    """Why an arm on HEAD cannot run yet, such as files not committed or no Git checkout; else None."""
    if not any(arm['revision'] == 'HEAD' for arm in cfg.arms.values()):
        return None
    from seatrial import workspace
    try:
        workspace.check_revision('HEAD')
        if files:
            workspace.arm_files('HEAD', files)
    except ValueError as error:
        return f'arm current mounts HEAD: {error}; commit the project before a compare'
    return None


def skill_free_arms(chosen, files, hosts):
    """(arm names, their TOML, a note on what to add or None) for a setup without skills."""
    listed = f'files = [{", ".join(toml_string(f) for f in files)}]' if files else None
    note = None
    if chosen == 'mcp':
        names = ['current', 'edited']
        lines = ['# Each arm loads an MCP configuration file ({"mcpServers": {...}}), relative to this file.',
                 '# Set mcp in both arms, then compare: seatrial compare --base current --head edited']
        extra = {'current': ['# mcp = "mcp/current.json"'], 'edited': ['# mcp = "mcp/edited.json"']}
        revisions = {'current': 'WORKTREE', 'edited': 'WORKTREE'}
        note = 'set mcp in each arm of seatrial.toml to an MCP configuration file'
    elif chosen == 'model':
        names = ['current', 'upgraded']
        models = '{ ' + ', '.join(f'{h} = {toml_string(registry.get(h).default_model)}' for h in hosts) + ' }'
        lines = ['# Both arms mount the same setup; only the model differs.',
                 '# Compare: seatrial compare --base current --head upgraded']
        extra = {'current': [f'model = {models}'],
                 'upgraded': ['# Set the newer model for each host.', f'model = {models}']}
        revisions = {'current': 'WORKTREE', 'upgraded': 'WORKTREE'}
        note = 'set the newer model in arms.upgraded of seatrial.toml'
    else:
        names = ['current', 'edited']
        lines = ['# current mounts the committed files; edited mounts the ones in your working tree.',
                 '# Edit a file, then compare: seatrial compare --base current --head edited']
        extra = {'current': [], 'edited': []}
        revisions = {'current': 'HEAD', 'edited': 'WORKTREE'}
        if chosen is None:
            lines.append('# Give both arms what to compare: files = [...], mcp = "...", or model = { host = "..." }.')
            note = ('no instruction files found; add files, mcp, or model to both arms of seatrial.toml, '
                    'or create AGENTS.md and run init again with --force')
    for arm in names:
        lines += ['', f'[arms.{arm}]', f'revision = "{revisions[arm]}"', 'skills = false',
                  *([listed] if listed else []), *extra[arm]]
    if files:  # The same check doctor makes; say it now, before the first compare.
        adapters = registry.available()
        deaf = [h for h in hosts if not any(reads_instructions(adapters[h], f) for f in files)]
        for host in deaf:
            reads = ', '.join(adapters[host].instruction_files) or 'no instruction files'
            note = '; '.join(filter(None, [note, f'{host} reads none of {", ".join(files)} (it reads {reads}), '
                                           'so its trials ignore them']))
    return names, '\n' + '\n'.join(lines) + '\n', note


def setup_case(cfg, case_id, chosen):
    """Write the skill-free smoke case; return the written paths."""
    summary = 'The agent answers and leaves the project unchanged.'
    text = CASE_TOML.format(id=toml_string(case_id), skill=toml_string(SMOKE_GROUP),
                            summary=toml_string(summary), primary='answered')
    tomllib.loads(text)
    directory = cfg.cases / SMOKE_GROUP / case_id
    (directory / 'fixture').mkdir(parents=True)
    (directory / 'case.toml').write_text(text)
    (directory / 'case.py').write_text(SETUP_PY.replace('{about}', SETUP_ABOUT[chosen]))
    (directory / 'fixture/README.md').write_text(FIXTURE_README)
    return [str(directory / name) for name in ('case.toml', 'case.py', 'fixture/README.md')]


def examples_root():
    """The folder of example projects: packaged with seatrial, or examples/ in a source checkout."""
    package = Path(__file__).resolve().parent
    installed = package / 'examples'
    return installed if installed.is_dir() else package.parents[1] / 'examples'


def example_names():
    root = examples_root()
    return sorted(p.parent.name for p in root.glob(f'*/{config.FILENAME}')) if root.is_dir() else []


def init_example(root, name, force=False):
    """Copy the example project `name` into root. Return a dict describing what was written.

    Refuse to replace a file that exists, unless force is set."""
    names = example_names()
    if name not in names:
        raise config.ConfigError(f'no example named {name!r}; examples: {", ".join(names) or "none installed"}')
    root, source = Path(root).resolve(), examples_root() / name
    files = sorted(p for p in source.rglob('*') if p.is_file()
                   and not any(part == '__pycache__' or part.endswith('.pyc') for part in p.relative_to(source).parts))
    clashes = [p.relative_to(source).as_posix() for p in files if (root / p.relative_to(source)).exists()]
    if clashes and not force:
        raise config.ConfigError(f'{root} already has {", ".join(clashes[:5])}{" ..." if len(clashes) > 5 else ""}; '
                                 'run in an empty folder, or pass --force to replace them')
    written = []
    for path in files:
        target = root / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        written.append(str(target))
    target = root / config.FILENAME
    cfg = config.load(target)
    return {'example': name, 'config': str(target), 'readme': str(root / 'README.md'),
            'cases': str(cfg.cases), 'hosts': cfg.hosts, 'arms': sorted(cfg.arms), 'written': written}


def new_case(cfg, skill, case_id, summary=None, example=False):
    """Create a case folder; return the written paths."""
    if not case_index.ID.match(case_id):
        raise ValueError('a case id looks like name-001')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', skill) or skill.startswith('..'):
        raise ValueError('a skill name uses letters, digits, hyphens, underscores, and dots')
    if case_id in case_index.discover(cfg.cases):
        raise ValueError(f'case {case_id} already exists')
    primary = 'skill-loaded' if example else 'behavior'
    summary = summary or ('The host loads the skill and leaves the project unchanged.' if example
                          else 'TODO: one sentence on the behavior this case checks.')
    text = CASE_TOML.format(id=toml_string(case_id), skill=toml_string(skill),
                            summary=toml_string(summary), primary=primary)
    tomllib.loads(text)
    directory = cfg.cases / skill / case_id
    (directory / 'fixture').mkdir(parents=True)
    (directory / 'case.toml').write_text(text)
    (directory / 'case.py').write_text(EXAMPLE_PY if example else CASE_PY)
    (directory / 'fixture/README.md').write_text(FIXTURE_README)
    return [str(directory / name) for name in ('case.toml', 'case.py', 'fixture/README.md')]


def doctor(cfg=None, probe_hosts=True, path=None):
    """Run environment checks. Each result is {check, level, detail}; level is ok, warn, or fail.

    Without cfg, load path, else the configuration found from the working directory."""
    results = []

    def add(check, level, detail):
        results.append({'check': check, 'level': level, 'detail': detail})

    add('python', 'ok' if sys.version_info >= (3, 11) else 'fail', sys.version.split()[0])
    git = shutil.which('git')
    add('git', 'ok' if git else 'fail', git or 'git is not on PATH')
    if cfg is None:
        path = path or config.find()
        if path is None:
            add('config', 'fail', f'no {config.FILENAME} here or above; run `seatrial init`')
            return results
        try:
            cfg = config.activate(config.load(path))
        except config.ConfigError as error:
            add('config', 'fail', str(error))
            return results
    add('config', 'ok', str(cfg.file or cfg.root))
    names = skill_names(cfg) if cfg.skills.is_dir() else []
    from seatrial import arms as named
    # A project that measures instruction files, MCP servers, or models may have no skills.
    skill_free = not names and bool(cfg.arms) and not any(named.mounts_skills(a) for a in cfg.arms.values())
    if skill_free:
        add('skills', 'ok', 'none; every arm sets skills = false or revision = "NONE"')
    else:
        add('skills', 'ok' if names else 'fail',
            f'{ui.count(len(names), "skill")} in {relative(cfg.skills, cfg.root)} ({cfg.layout}, '
            f'/{cfg.namespace}:<skill>)' if names else f'no <name>/SKILL.md under {cfg.skills}')
    found = {}
    try:
        found = case_index.discover()
        unknown = sorted({c.skill for c in found.values()} - set(names))
        add('cases', 'ok' if found else 'warn',
            f'{ui.count(len(found), "case")} in {relative(cfg.cases, cfg.root)}' if found else
            'no cases yet; run `seatrial new-case`')
        unknown = [s for s in unknown if s != SMOKE_GROUP]  # Setup-wide cases, such as drafted ones.
        if unknown and not skill_free:
            add('case skills', 'warn', 'cases name skills that are not in the skills folder: ' + ', '.join(unknown))
        tuned = [c for c in found.values() if not c.holdout]  # Held-out cases stay unread, as in check-case.
        if tuned:
            from seatrial import casecheck
            checked = casecheck.check_all(tuned)
            failed = [r['case'] for r in checked if not r['ok']]
            warned = [r['case'] for r in checked if r['ok'] and any(c['level'] == 'warn' for c in r['checks'])]
            add('case checks', 'warn' if failed else 'ok',
                f'{ui.count(len(failed), "case")} failed with no model calls: {", ".join(failed)}; '
                'run `seatrial check-case` for details' if failed else
                f'no case fails; {ui.count(len(warned), "case")} with warnings: {", ".join(warned)}; '
                'run `seatrial check-case` for details' if warned else
                'every case builds, fails untouched, and passes its solve() where it has one')
    except (ValueError, OSError) as error:
        add('cases', 'fail', str(error))
    try:
        top = subprocess.run(['git', '-C', str(cfg.skills), 'rev-parse', '--show-toplevel'], check=True,
                             capture_output=True, text=True).stdout.strip()
        add('revisions', 'ok', f'Git checkout {top}; compare can mount revisions')
    except (subprocess.CalledProcessError, OSError):
        add('revisions', 'warn', 'skills are not in a Git checkout; only WORKTREE runs work')
    listed = {}  # The files each arm with `files` mounts, for the host checks below.
    if cfg.arms:
        from seatrial import arms, workspace
        broken = []
        for name, arm in cfg.arms.items():
            try:
                workspace.check_revision(arm['revision'])
                if arm.get('files'):
                    listed[name] = workspace.arm_files(arm['revision'], arm['files'])
            except ValueError as error:
                broken.append(f'{name}: {error}')
        add('arms', 'warn' if broken else 'ok', '; '.join(broken) if broken else
            ', '.join(f'{name} ({arms.describe(arm)})' for name, arm in cfg.arms.items()))
        clashes = [f'{name}: {case.id} writes {", ".join(paths)}' for name, files in listed.items()
                   for case in found.values() if (paths := arms.fixture_conflicts(case, files))]
        if clashes:
            add('arm files', 'fail', 'case fixtures write files that arms mount; a trial cannot hold both: '
                + '; '.join(clashes))
        attached = {name: arm for name, arm in cfg.arms.items()
                    if arm.get('mcp') and not any(b.startswith(f'{name}: ') for b in broken)}
        if attached:
            add('arm mcp', *arm_servers(cfg, attached))
    try:
        cfg.state.mkdir(parents=True, exist_ok=True)
        add('state', 'ok' if os.access(cfg.state, os.W_OK) else 'fail', str(cfg.state))
    except OSError as error:
        add('state', 'fail', f'{cfg.state}: {error}')
    try:
        adapters = registry.available()
    except (ImportError, ValueError) as error:
        add('hosts', 'fail', str(error))
        return results
    for host in dict.fromkeys(cfg.hosts):
        if host not in adapters:
            add(f'host {host}', 'fail', f'no adapter named {host}; registered: {", ".join(sorted(adapters))}')
            continue
        # A host adapter may come from a third-party module; its errors must not stop doctor.
        try:
            version = adapters[host].version() if probe_hosts else 'not probed'
            add(f'host {host}', 'ok' if version else 'warn',
                f'{version}; model {registry.model(host)}' if version else f'{host} CLI not found or not working')
        except Exception as error:
            add(f'host {host}', 'fail', f'{host} adapter failed: {error!r}')
        try:
            rows = list(adapters[host].doctor_checks())
        except Exception as error:
            add(f'host {host} checks', 'fail', f'doctor_checks() failed: {error!r}')
            rows = []  # The arm file checks below must still run.
        for row in rows:  # One bad row must not hide the adapter's other rows.
            try:
                results.append(doctor_check(row['check'], row['level'], row['detail']))
            except Exception as error:
                add(f'host {host} checks', 'fail', f'doctor_checks() returned a bad row {row!r}: {error!r}')
        for name, files in listed.items():
            adapter = adapters[host]
            if not any(reads_instructions(adapter, f) for f in files):
                reads = ', '.join(adapter.instruction_files) or 'no instruction files it declares'
                add(f'arm {name} on {host}', 'warn', f'{host} reads none of the files arm {name} mounts '
                    f'({", ".join(files[:5])}{" ..." if len(files) > 5 else ""}); it reads {reads}, so its '
                    'trials ignore the change')
    return results


def arm_servers(cfg, attached):
    """(level, detail) for the MCP servers of the arms that set `mcp`."""
    from seatrial import arm_mcp
    try:
        stubs = {s['name']: c.id for c in case_index.discover().values() for s in c.mcp}
    except (ValueError, OSError):
        stubs = {}
    problems, found = [], []
    for name, arm in attached.items():
        try:
            servers = arm_mcp.read(arm)[0]
        except ValueError as error:
            problems.append(f'{name}: {error}')
            continue
        found.append(f'{name} ({", ".join(servers)})')
        problems += [f'{name}: server {server} has the name of a [[mcp]] stub in case {stubs[server]}'
                     for server in servers if server in stubs]
        problems += [f'{name}: server {server} reads {", ".join(variables)}, which [run] pass_env does not list'
                     for server, variables in arm_mcp.unlisted(servers, arm_mcp.pass_patterns()).items()]
        problems += [f'{name}: server {server} reads {", ".join(unset)}, which is not set here'
                     for server, unset in ((server, [v for v in arm_mcp.references(spec) if v not in os.environ])
                                           for server, spec in servers.items()) if unset]
    return ('warn', '; '.join(problems)) if problems else ('ok', ', '.join(found))


def doctor_text(results):
    marks = {'ok': ui.ok, 'warn': ui.warn, 'fail': ui.bad}
    return '\n'.join(marks[r['level']](f"{ui.style(r['check'], 'bold')}  {r['detail']}") for r in results)


def doctor_json(results):
    return json.dumps({'ok': not any(r['level'] == 'fail' for r in results), 'checks': results}, indent=2)
