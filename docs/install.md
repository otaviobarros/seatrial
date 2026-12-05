# Install the seatrial CLI

The seatrial skill and plugin drive a command-line tool, `seatrial`. You set it
up once. After that, your agent finds it on its own.

You need macOS, Linux, or WSL, plus Git and at least one signed-in agent CLI
(`claude` or `codex`). [Hosts](hosts.md) covers the agent CLIs.

## Pick one way

### uv (recommended)

[uv](https://docs.astral.sh/uv/) runs Python tools without touching your
system Python, and fetches a suitable Python (3.11 or later) by itself.

1. Install uv by following its
   [installation page](https://docs.astral.sh/uv/getting-started/installation/).
   It takes one command.
2. That's all. The skill runs `uvx seatrial`, which downloads seatrial on first
   use and reuses it after that.

Want `seatrial` on your `PATH` too, to type commands yourself? Run:

```sh
uv tool install seatrial
```

### pipx

With [pipx](https://pipx.pypa.io/) and Python 3.11 or later:

```sh
pipx install seatrial
```

### pip

Inside a virtual environment with Python 3.11 or later:

```sh
python -m pip install seatrial
```

## Check that it works

```sh
seatrial --version
seatrial doctor
```

If you only installed uv, prefix each command with `uvx`. `doctor` checks Git,
the configuration, and each agent CLI, and says what is missing.

## Upgrade

| Installed with | Upgrade |
|---|---|
| uv, used through `uvx` | `uvx seatrial@latest --version` |
| `uv tool install` | `uv tool upgrade seatrial` |
| pipx | `pipx upgrade seatrial` |
| pip | `python -m pip install --upgrade seatrial` |

In CI, `seatrial ci` writes a workflow that installs a pinned version; see
[Continuous integration](ci.md).
