"""One-shot harness: build test PCM, exercise wp_voice_wake_gate.filter_utterances.

Positive: TTS "hey hermes" clip (upsampled to 48k stereo, Discord shape).
Negative: silence + white noise, same shape.
Window: same user speaks again without the wake word inside the window.
"""
import sys
import subprocess
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path.home() / ".hermes/profiles/waypoint/scripts"))
import wp_voice_wake_gate as gate

WORK = Path(tempfile.mkdtemp(prefix="wp_gate_test_"))
FF = "ffmpeg"


def make_48k_stereo(wav_in: Path, out_raw: Path):
    subprocess.run(
        [FF, "-y", "-loglevel", "error", "-i", str(wav_in),
         "-ar", "48000", "-ac", "2", "-f", "s16le", str(out_raw)],
        check=True,
    )
    return out_raw.read_bytes()


def main():
    clip = Path("/home/masonroberts/.hermes/profiles/waypoint/scripts/fixtures/hey_hermes_tts.mp3")
    raw = WORK / "hey.raw"
    if not clip.is_file():
        raise SystemExit("test clip missing; generate it first")
    pcm = make_48k_stereo(clip, raw)
    print(f"positive clip: {len(pcm)/gate._SRC_BYTES:.2f}s of 48k stereo PCM")

    # silence
    silent = b"\x00\x00" * (48000 * 2)  # ~0.5s stereo samples -> 0.25s? keep simple, short
    # white noise
    import numpy as np
    noise = (np.random.default_rng(7).integers(-3000, 3000, 48000 * 2, dtype=np.int16)).tobytes()

    gate._state.clear()
    r1 = gate.filter_utterances([(111, pcm)])
    print("PASS on 'hey hermes' clip:", len(r1) == 1, f"(kept {len(r1)})")
    r2 = gate.filter_utterances([(333, noise)])
    print("DROP on noise (fresh user):", len(r2) == 0, f"(kept {len(r2)})")
    r3 = gate.filter_utterances([(333, silent)])
    print("DROP on silence (fresh user):", len(r3) == 0, f"(kept {len(r3)})")
    # follow-up window: same user, noise now passes because window opened by r1
    r4 = gate.filter_utterances([(111, noise)])
    print("PASS on follow-up inside window:", len(r4) == 1, f"(kept {len(r4)})")
    # different user needs their own wake word
    r5 = gate.filter_utterances([(222, noise)])
    print("DROP for other user without wake word:", len(r5) == 0, f"(kept {len(r5)})")
    ok = all([len(r1) == 1, len(r2) == 0, len(r3) == 0, len(r4) == 1, len(r5) == 0])
    print("RESULT:", "ALL PASS" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
