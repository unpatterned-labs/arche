"""Run the README's Python examples in this environment and check each prints what the README shows.

Meant for a fresh environment with only the arche-core wheel installed, as a new user has after `pip install arche-core`.
Each ```python block runs on its own; the ```text block straight after it is the expected output.
"""
import re
import subprocess
import sys
from pathlib import Path

README = Path(__file__).resolve().parents[2] / "README.md"
PAIR = re.compile(r"```python\n(.*?)```\s*```text\n(.*?)```", re.S)

failures = 0
pairs = PAIR.findall(README.read_text(encoding="utf-8"))
for n, (code, expected) in enumerate(pairs, 1):
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    got = run.stdout.strip()
    if run.returncode != 0 or got != expected.strip():
        failures += 1
        print(f"example {n}: exit {run.returncode}\n--- expected\n{expected.strip()}\n--- got\n{got}\n{run.stderr[-2000:]}")
    else:
        print(f"example {n}: ok")
if not pairs:
    sys.exit("no python example with its output found in README.md")
sys.exit(1 if failures else 0)
