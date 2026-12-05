# Check setup changes in pull requests

Writing the workflow runs no trials. Do not run trials to test it; the first
pull request that changes the setup runs it.

## Pull request workflow

1. Confirm that `seatrial.toml` exists and that `seatrial status --json` lists
   `cases`. With no cases, the workflow has nothing to run: [cases](cases.md).
2. Run `seatrial ci --json`. It writes `.github/workflows/seatrial.yml` for the
   hosts in `[cases] hosts` and runs no trials. The job installs seatrial and
   each host's CLI, runs `check` with a $5 cost cap, and posts the report as a
   pull request comment.
   - To use other hosts, add `--host HOST` for each one. To change the cap,
     add `--max-cost-usd N`.
   - When the file already exists and differs, the command exits 2 and writes
     nothing. Show the user the new version with `seatrial ci --dry-run`, and
     add `--force` only when they agree to replace their file.
3. Tell the user, from the JSON:
   - which secrets to add, by name (`secrets`), and where (`secrets_page`).
     Never ask for a key, and never write one into a file;
   - to commit `path`;
   - what the job does: on each pull request, `check` runs only the cases the
     change reaches, passes when nothing needs trials, fails the job when a
     case regresses, and comments the report. Name the cap (`max_cost_usd`)
     and offer to change it.

`seatrial ci` writes a GitHub Actions workflow. For another CI platform, write
the job from
<https://github.com/seatrial-sh/seatrial/blob/main/docs/ci.md#any-platform>,
and add `--base origin/main` to `check`.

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
