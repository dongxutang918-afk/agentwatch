"""Self-check: a hook that cannot read its input must not let the call through.

Claude Code payloads are not always valid UTF-8 -- transcript text that
survived a lossy decode arrives as raw surrogate bytes.  sys.stdin.read()
raised on those before the hook parsed anything, so guard_mode emitted no
decision at all, and no decision means the tool call proceeds.

Nothing is pushed either, so it fails silently in both directions.

Run: python test_hook_never_fails_open.py
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config.json"
LONE_SURROGATE = chr(0xDCAA)

DANGEROUS = "rm -rf /not/a/scratch/dir"


def run_hook(command):
    """Send a PreToolUse payload through the hook; return (exit code, decision)."""
    payload = {
        "session_id": "selftest",
        "cwd": str(ROOT),
        "permission_mode": "bypassPermissions",
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_use_id": "selftest",
        "prompt_id": "selftest-failopen",
        "tool_input": {"command": command, "description": "probe"},
    }
    result = subprocess.run(
        [sys.executable, "-m", "agentwatch.cli", "hook", "--event", "PreToolUse"],
        input=json.dumps(payload, ensure_ascii=False).encode("utf-8", "surrogatepass"),
        capture_output=True, cwd=str(ROOT),
    )
    decision = None
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                decision = json.loads(line)["hookSpecificOutput"]["permissionDecision"]
                break
            except Exception:
                pass
    return result.returncode, decision


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    was_enabled = config.get("guard_mode", {}).get("enabled", False)
    config.setdefault("guard_mode", {})["enabled"] = True
    CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        # Baseline: plain ASCII is denied, which is the whole point of guard_mode.
        code, decision = run_hook(DANGEROUS)
        assert decision == "deny" or code == 2, f"baseline not denied: {code} {decision}"

        # The same command must still be denied when the payload carries bytes
        # that are not valid UTF-8.  Exit 2 counts: it blocks the call too.
        for label, command in (
            ("lone surrogate", DANGEROUS + LONE_SURROGATE),
            ("surrogate after non-ASCII text", DANGEROUS + " && echo 完成" + LONE_SURROGATE),
        ):
            code, decision = run_hook(command)
            assert decision == "deny" or code == 2, (
                f"{label}: hook emitted no decision (exit {code}) -- the command would run")
    finally:
        config["guard_mode"]["enabled"] = was_enabled
        CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    print("OK - a payload we cannot decode is still denied, never waved through")


if __name__ == "__main__":
    main()
