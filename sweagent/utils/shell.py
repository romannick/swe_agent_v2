from dataclasses import dataclass
from pathlib import Path
import subprocess
import shlex

@dataclass
class CommandResult:
    command: str
    returncode: int
    stdout: str
    stderr: str

    @property
    def combined(self) -> str:
        return (self.stdout or '') + (self.stderr or '')

    @property
    def ok(self) -> bool:
        return self.returncode == 0

def run_command(command: str | list[str], cwd: str | Path | None=None, timeout: int=300) -> CommandResult:
    if isinstance(command, str):
        shell = True
        display = command
        cmd = command
    else:
        shell = False
        display = ' '.join((shlex.quote(x) for x in command))
        cmd = command
    try:
        res = subprocess.run(cmd, cwd=str(cwd) if cwd else None, shell=shell, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        return CommandResult(display, res.returncode, res.stdout, res.stderr)
    except subprocess.TimeoutExpired as e:
        return CommandResult(display, 124, e.stdout or '', (e.stderr or '') + f'\nTimeout after {timeout}s')
    except Exception as e:
        return CommandResult(display, 1, '', str(e))
