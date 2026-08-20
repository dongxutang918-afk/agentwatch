"""Self-check: guard_mode judges operations, not text that mentions them.

Under guard_mode a match is not a warning, it is a denied tool call. So
anything matched that cannot actually run is a blocked piece of real work: a
question whose options name a dangerous command, an edit whose diff contains
the word, a command whose description discusses one.

Run: python test_guard_scope.py
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config.json"


def decision_for(tool, tool_input):
    """Run the PreToolUse hook and return the permission decision, if any."""
    payload = {
        "session_id": "selftest",
        "cwd": str(ROOT),
        "permission_mode": "bypassPermissions",
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_use_id": "selftest",
        "prompt_id": "selftest-scope",
        "tool_input": tool_input,
    }
    result = subprocess.run(
        [sys.executable, "-m", "agentwatch.cli", "hook", "--event", "PreToolUse"],
        input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        capture_output=True, cwd=str(ROOT),
    )
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)["hookSpecificOutput"]["permissionDecision"]
            except Exception:
                pass
    return None


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    was_enabled = config.get("guard_mode", {}).get("enabled", False)
    config.setdefault("guard_mode", {})["enabled"] = True
    CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        # Nothing here can run, so nothing here may be denied.
        inert = [
            ("AskUserQuestion",
             {"questions": [{"question": "Should we guard mkfs and dd if= ?",
                             "options": [{"label": "yes"}, {"label": "no"}]}]},
             "a question naming dangerous commands"),
            ("Bash",
             {"command": "ls -la", "description": "explain how rm -rf works"},
             "a harmless command with a description that discusses deletion"),
            ("Edit",
             {"file_path": "proj/build.py",
              "old_string": "# Add config", "new_string": "# Add cfg"},
             "an edit whose diff contains 'Add'"),
            ("Write",
             {"file_path": "notes.md", "content": "tutorial: how rm -rf is used"},
             "a file whose contents describe a deletion"),
        ]
        for tool, tool_input, label in inert:
            decision = decision_for(tool, tool_input)
            assert decision != "deny", f"{label} was denied — that is real work blocked"

        # And the operations themselves must still be denied.
        for command, label in (
            ("rm -rf /important/data", "a real deletion"),
            ("mkfs.ext4 /dev/sda1", "a real reformat"),
        ):
            decision = decision_for("Bash", {"command": command, "description": "x"})
            assert decision == "deny", f"{label} was not denied (got {decision})"
    finally:
        config["guard_mode"]["enabled"] = was_enabled
        CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    print("OK - inert tool calls pass, real operations are still denied")


if __name__ == "__main__":
    main()
