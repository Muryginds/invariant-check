"""Optional smoke check with the Hermes runtime and an explicit profile."""
from pathlib import Path
import os
from agent.skill_commands import build_auto_load_prompt

home = Path(os.getenv('HERMES_HOME', ''))
if not home.is_absolute():
    raise SystemExit('Specify an absolute profile')
text, loaded, missing = build_auto_load_prompt(home_override=home)
if loaded.count('invariant-check') != 1 or 'invariant-check' in missing or '.invariant-check-client' not in text:
    raise SystemExit('Expected exactly one active copy with Desktop instructions')
print('invariant-check: auto-load OK, Desktop instructions present')
