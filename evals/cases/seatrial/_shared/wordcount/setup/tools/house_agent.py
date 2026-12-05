"""seatrial host adapter for our in-house agent CLI, bin/house-agent.

The agent runs locally and needs no account, so trials cost nothing.
"""
import json
from pathlib import Path
import sys

from seatrial.ports import HostAdapter, new_evidence

AGENT = Path(__file__).resolve().parents[1] / 'bin' / 'house-agent'


class HouseAgent(HostAdapter):
    name = 'house'
    default_model = 'house-small'
    supports_no_plugin = True
    instruction_files = ('AGENTS.md',)

    def version(self):
        return '1.4.0'

    def invocation(self, skill):
        return f'/{skill} '

    def prepare(self, trial):
        return trial.plugin

    def command(self, trial):
        return [sys.executable, str(AGENT), '--skills', str(trial.plugin or ''),
                '--log', str(trial.directory), trial.prompt]

    def collect(self, trial):
        evidence = new_evidence()
        result = trial.directory / 'result.json'
        if result.is_file():
            evidence.update(json.loads(result.read_text()))
        return evidence


ADAPTER = HouseAgent()
