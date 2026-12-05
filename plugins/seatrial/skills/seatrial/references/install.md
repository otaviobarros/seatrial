# When seatrial is not installed

Read this when seatrial does not run: it is not on PATH, and the uv fallback
in SKILL.md fails too, for example because uv is missing.

1. Stop. Do not run trials, write files, or install anything yet.
2. Tell the user, in one short message:
   - seatrial is not installed yet, and it is a one-time setup;
   - the easiest way is uv: one install from
     <https://docs.astral.sh/uv/getting-started/installation/>, after that you
     can run seatrial for them, with nothing else to install;
   - pipx or pip work too, as the install page lists:
     <https://github.com/seatrial-sh/seatrial/blob/main/docs/install.md>;
   - you can install it for them if they want.
3. End your turn and wait for the answer.
4. If the user asks you to install it, follow the install page for their
   system, and show each command before you run it.
5. Once installed, run `seatrial --version` the way the rules in SKILL.md say,
   then continue with what the user first asked.

Example message:

> seatrial isn't installed on this machine yet. It's a one-time setup: install
> uv (one command, see <https://docs.astral.sh/uv/getting-started/installation/>)
> and I'll take it from there. pipx and pip work too:
> <https://github.com/seatrial-sh/seatrial/blob/main/docs/install.md>.
> Want me to install it for you?
