#!/usr/bin/env python3
"""Cron wrapper for `doctor`: silent when clean, one short Discord message when not.

no_agent cron semantics: empty stdout = nothing is sent. Only FAILURES speak; warnings
(e.g. missing payment_status) stay out of the lounge.
"""
import wp_doctor

from pathlib import Path

RECEIVER = (
    Path.home() / ".hermes" / "hermes-agent"
    / "plugins" / "platforms" / "discord" / "voice" / "receiver.py"
)
SPEAKER = (
    Path.home() / ".hermes" / "hermes-agent"
    / "plugins" / "platforms" / "discord" / "voice" / "speaker.py"
)


def _wake_gate_absent() -> bool:
    """WP-WAKE-GATE patch clobbered by a Hermes update (receiver 3x, speaker 1x)."""
    try:
        receiver_ok = RECEIVER.read_text(encoding="utf-8").count("WP-WAKE-GATE") >= 3
        speaker_ok = SPEAKER.read_text(encoding="utf-8").count("WP-WAKE-GATE") >= 1
        return not (receiver_ok and speaker_ok)
    except OSError:
        return True


def main():
    fails, _warns, _info = wp_doctor.run_checks()
    if _wake_gate_absent():
        fails.append({
            "check": "voice wake gate patch missing (Hermes update clobbered it)",
            "count": 1,
            "examples": ["re-apply patches/wp_voice_wake_gate.patch — skill wp-voice-wake-gate"],
        })
    if not fails:
        return
    lines = ["🩺 **Waypoint doctor** — data needs attention:"]
    for f in fails:
        ex = "; ".join(str(e) for e in f["examples"][:3])
        lines.append(f"• {f['check']} ({f['count']})" + (f": {ex}" if ex else ""))
    lines.append("_Run `vehicle_db.py doctor` for detail._")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
