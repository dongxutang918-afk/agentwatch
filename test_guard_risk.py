"""Self-check for danger risk levels.

guard_mode blocks operations at or above min_risk, and min_risk defaults to
极高 — so anything that fails to reach 极高 runs unblocked no matter how
destructive it is.  These assert the critical set actually classifies as
critical.

Run: .venv/Scripts/python.exe test_guard_risk.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from agentwatch.config import risk_at_least
from agentwatch.policy import evaluate_danger

RISK_POLICY = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))["risk_policy"]


def risk_of(command, tool="Bash"):
    found = evaluate_danger(tool, command, RISK_POLICY)
    return found["risk"] if found else None


def main():
    # Everything guard_mode is meant to stop at its default threshold.
    critical = [
        "rm -rf /important/data",
        "sudo rm -rf /",
        "dd if=/dev/zero of=/dev/sda",
        "mkfs.ext4 /dev/sda1",
        "git reset --hard origin/main",
        "git push --force origin main",
        # SQL keywords are conventionally written upper-case, and were compared
        # against a lower-cased haystack — so they never matched and dropped
        # out of the critical set entirely.
        "DROP TABLE users",
        "TRUNCATE TABLE logs",
    ]
    for command in critical:
        risk = risk_of(command)
        assert risk == "极高", f"{command!r} classified {risk}, would run unblocked"
        assert risk_at_least(risk, "极高"), command

    # Case must not decide whether something is destructive.
    assert risk_of("drop table users") == risk_of("DROP TABLE users")
    assert risk_of("Truncate Table logs") == "极高"

    # Serious but recoverable stays below the default threshold, so guard_mode
    # does not block everyday work at its default setting.
    for command in ("sudo apt install ripgrep", "chmod 777 build", "cat .env"):
        risk = risk_of(command)
        assert risk == "高", f"{command!r} classified {risk}"
        assert not risk_at_least(risk, "极高"), command

    # Ordinary code must not trip the guard.  Every line below was matched as
    # a substring before patterns were anchored to word boundaries, and under
    # guard_mode that meant a blocked tool call, not a warning -- editing a
    # line containing "# Add config" was enough to stop the edit.
    innocuous = [
        "# Add GDL config file",       # "dd " inside "Add "
        "git add .",                   # same
        "odd numbers only",            # same
        "dd = max(abs(vmax), abs(v))", # a variable named dd
        "def truncate_text(s):",       # TRUNCATE as an ordinary word
        "shredder.py",                 # shred
        "pseudocode helper",           # sudo
        "tokenizer.py",                # token
        "padding = 4",
    ]
    for command in innocuous:
        risk = risk_of(command, tool="Edit")
        assert risk is None or not risk_at_least(risk, "极高"), (
            f"{command!r} classified {risk} — guard_mode would block it")

    # The real disk-writer still is one; it always carries an operand.
    assert risk_of("dd if=/dev/zero of=/dev/sda") == "极高"
    assert risk_of("bs=1M dd of=/dev/sdb") == "极高"

    # Routine row maintenance sits below the unrecoverable statements.
    assert risk_of("DELETE FROM orders WHERE id = 1") == "高"
    assert risk_of("DROP TABLE users") == "极高"
    assert risk_of("TRUNCATE TABLE logs") == "极高"

    # Ordinary commands raise nothing at all.
    for command in ("ls -la", "git status", "python -m pytest"):
        assert risk_of(command) is None, command

    print("OK - critical ops classify as 极高 regardless of case; "
          "everyday commands and ordinary code stay below the guard threshold")


if __name__ == "__main__":
    main()
