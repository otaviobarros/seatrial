# Check setup changes in pull requests

Writing the workflow runs no trials. Do not run trials to test it; the first
pull request that changes the setup runs it.

## Pull request workflow

1. Confirm that `seatrial.toml` exists and that `seatrial status --json` lists
   `cases`. With no cases, the workflow has nothing to run: [cases](cases.md).
2. Read `[cases] hosts` in `seatrial.toml` for the host to install.
3. Write `.github/workflows/seatrial.yml`:

   ```yaml
   name: Agent setup

   on:
     pull_request:

   permissions:
     contents: read
     pull-requests: write

   jobs:
     check:
       runs-on: ubuntu-latest
       steps:
         - uses: actions/checkout@v6
           with:
             fetch-depth: 0  # check reads the merge base
         - name: Install seatrial and the host CLI
           run: |
             pipx install seatrial
             npm install -g @anthropic-ai/claude-code
         - name: Check the setup change
           env:
             ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
           run: seatrial check --max-cost-usd 5 --format comment --summary-file seatrial.md
         - name: Comment on the pull request
           if: always() && hashFiles('seatrial.md') != ''
           env:
             GH_TOKEN: ${{ github.token }}
             PR: ${{ github.event.pull_request.number }}
           run: gh pr comment "$PR" --body-file seatrial.md
   ```

   For Codex, install `@openai/codex` instead, and sign in before the check
   step with the `OPENAI_API_KEY` secret. Keep `CODEX_HOME` set for the check:

   ```yaml
         - name: Sign in to Codex
           env:
             OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
           run: |
             echo "CODEX_HOME=$RUNNER_TEMP/codex-home" >> "$GITHUB_ENV"
             mkdir -p "$RUNNER_TEMP/codex-home"
             printenv OPENAI_API_KEY | CODEX_HOME="$RUNNER_TEMP/codex-home" codex login -c 'cli_auth_credentials_store="file"' --with-api-key
   ```

4. Tell the user to add the API key as a repository secret, with its name.
   Never write a key into a file.
5. Say what the job does: on each pull request, `check` runs only the cases the
   change reaches, passes when nothing needs trials, fails the job when a case
   regresses (exit 4), and posts the report as a comment. Name the cost cap and
   offer to change it.

On GitHub, `check` reads the pull request's base branch by itself. On other
platforms, add `--base origin/main`.

## README status badge

Add a badge whenever the user asks for the status in the README. Pick the one
that works now:

- **Workflow badge**: works on GitHub with no remote, no run, and no URL.
  It shows whether the latest check passed. Use the workflow's file name:

```markdown
[![Agent setup](../../actions/workflows/seatrial.yml/badge.svg)](../../actions/workflows/seatrial.yml)
```

- **Verdict badge**: shows seatrial's verdict, but needs a public file and the
  repository's URL. Add it only when `git remote get-url origin` gives one,
  with the steps below; otherwise add the workflow badge and say the verdict
  badge can follow once the repository is public.

### Verdict badge

`seatrial report latest --format badge` prints a shields.io endpoint document
for the newest run. shields.io fetches it, so it must live at a public URL.

1. In the pull request job, after the check step, write the badge file and
   keep it as an artifact, or publish it from a job on the default branch:

   ```yaml
         - name: Write the badge
           if: always()
           run: mkdir -p .seatrial && seatrial report latest --format badge > .seatrial/badge.json
   ```

   Commit `.seatrial/badge.json` to the default branch, or publish it to GitHub
   Pages or a gist.
2. Add the badge to `README.md`, with `OWNER/REPO` from
   `git remote get-url origin`:

   ```markdown
   ![seatrial](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/OWNER/REPO/main/.seatrial/badge.json)
   ```

3. Tell the user the badge shows the newest run's verdict, and that the URL
   works only once the file is public.

For a page to share a run, `seatrial report latest --format html > report.html`
writes one self-contained HTML file.
