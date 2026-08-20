"""Self-check: a bad character in a payload must not cost a notification.

Claude Code payloads can carry lone surrogates -- text that survived a lossy
decode.  Encoding one raises, and because the event log is written before the
push goes out, that exception used to abort the hook before it could notify.

The notifier is stubbed, so running this never pushes to a phone.

Run: python test_log_encoding.py
"""

import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import agentwatch.cli as C
from agentwatch.store import append_event

LONE_SURROGATE = chr(0xDCAA)

BASE = {
    "session_id": "selftest",
    "cwd": str(ROOT),
    "hook_event_name": "Stop",
    "stop_hook_active": False,
}


def run_hook(payload, break_logging=False):
    """Run the Stop hook with the notifier stubbed; return the pushes sent."""
    pushes = []
    real_dispatch, real_append, real_stdin = C.dispatch, C.append_event, sys.stdin
    C.dispatch = lambda title, b, nc: (pushes.append(title), True)[1]
    if break_logging:
        def boom(_event):
            raise RuntimeError("disk on fire")
        C.append_event = boom
    sys.stdin = io.StringIO(json.dumps(payload))
    try:
        C.cmd_hook("Stop")
    except SystemExit:
        pass
    finally:
        C.dispatch, C.append_event, sys.stdin = real_dispatch, real_append, real_stdin
    return pushes


def main():
    # The writer itself must survive a character it cannot encode.
    append_event({
        "timestamp": "selftest", "event_name": "selftest", "event_type": "info",
        "title": "t", "body": "b", "risk": "低", "suggestion": "",
        "notified": False, "notification_mode": "actionable", "source": "selftest",
        "raw_event": {"last_assistant_message": "done " + LONE_SURROGATE},
    })

    # End to end: an unencodable character must not swallow the push.
    pushes = run_hook({**BASE, "last_assistant_message": "完成 " + LONE_SURROGATE + " 了"})
    assert len(pushes) == 1, f"surrogate cost the notification, got {pushes}"

    # Nor should any other logging failure -- the push is the point.
    pushes = run_hook({**BASE, "last_assistant_message": "done"}, break_logging=True)
    assert len(pushes) == 1, f"a logging failure swallowed the push, got {pushes}"

    print("OK - bad characters and logging failures no longer cost a push")


if __name__ == "__main__":
    main()
