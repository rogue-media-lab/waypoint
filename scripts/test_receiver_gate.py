"""Integration: import the PATCHED receiver from the hermes-agent checkout and
drive _wp_wake_gate exactly as check_silence will: real 'hey hermes' clip must
pass, real speech without the wake word must drop."""
import logging
import subprocess
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
sys.path.insert(0, "/home/masonroberts/.hermes/hermes-agent")

from plugins.platforms.discord.voice.receiver import _wp_wake_gate, VoiceReceiver

SCRATCH = Path("/home/masonroberts/.hermes/profiles/waypoint/scripts/fixtures")


def pcm48(name):
    out = SCRATCH / (name + ".raw")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(SCRATCH / name),
         "-ar", "48000", "-ac", "2", "-f", "s16le", str(out)],
        check=True,
    )
    return out.read_bytes()


hey = pcm48("hey_hermes_tts.mp3")
nope = pcm48("no_wake_tts.mp3")

r_hey = _wp_wake_gate([(42, hey)])
r_nope = _wp_wake_gate([(43, nope)])  # fresh user, no window -> drops
r_follow = _wp_wake_gate([(42, nope)])  # inside 42's window -> passes
r_other = _wp_wake_gate([(99, nope)])   # different user -> drops

print("hey hermes kept:", len(r_hey) == 1)
print("no-wake speech dropped:", len(r_nope) == 0)
print("follow-up inside window kept:", len(r_follow) == 1)
print("other user dropped:", len(r_other) == 0)
ok = all([len(r_hey) == 1, len(r_nope) == 0, len(r_follow) == 1, len(r_other) == 0])
print("RESULT:", "ALL PASS" if ok else "FAILED")
sys.exit(0 if ok else 1)
