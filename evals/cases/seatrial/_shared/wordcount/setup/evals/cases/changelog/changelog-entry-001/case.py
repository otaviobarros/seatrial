from seatrial.checks import commit_all, init_repo


def build(project):
    init_repo(project)
    (project / 'CHANGELOG.md').write_text('# Changelog\n\n## 1.3.0\n\n- Add `--top N`.\n')
    commit_all(project, 'Initial project')
    return 'I just added a --json flag that prints the counts as JSON. Note it in the changelog.'


def grade(project, evidence):
    head = (project / 'CHANGELOG.md').read_text().split('## 1.3.0')[0]
    placed = '## Unreleased' in head and '--json' in head
    return {'entry': (placed, 'under Unreleased' if placed else 'not under an Unreleased heading')}
