---
name: wp-voice-wake-gate
description: Use when the voice wake gate breaks or Hermes updates.
version: 1.0.0
author: Hermes (waypoint profile)
license: MIT
metadata:
  hermes:
    tags: [discord, voice, wakeword, patch]
---

# openWakeWord voice-channel gate (Waypoint local patch)

## When to Use

- Hermes was just updated — check the patch survived, re-apply if not.
- The voice channel answers noise/side talk again, or "hey hermes" stops working.
- Tuning false wakes or missed wake words is asked for.
- The bot is joined but the user reports no response, or replies they hear as
  thread clips but not as speech in the channel — run
  `references/diagnostics.md` in order before changing anything.

Wake-word gating for the classic Discord voice-channel path (record -> STT ->
gent -> TTS), added because shop noise and people walking up triggered the
agent on every utterance. Utterances now reach STT only if they contain the
wake word ("hey hermes", pyopen-wakeword bundled model) or land inside that
user's follow-up window (default 30 s, refreshed on each gated pass). The
realtime Grok path (drain_pending) is NOT gated.

## Parts

- `~/.hermes/profiles/waypoint/scripts/wp_voice_wake_gate.py` — all logic, lives outside the repo (survives updates).
- Repo patch (uncommitted; `hermes update` autostashes and restores it):
  - `plugins/platforms/discord/voice/receiver.py` — lazy loader + `_wp_wake_gate()`, called at the end of `check_silence` AND `flush_pending` (markers: `WP-WAKE-GATE`).
  - `plugins/platforms/discord/adapter.py` — `check_silence` call moved to `asyncio.to_thread` (scoring must not block the event loop).
  - receiver.py also carries `WP-DIAG` lines (4): packet/DAVE-drop logs raised from debug to INFO, because gateway.log's handler is INFO-only — without them a silently failing voice path is undiagnosable. First-N guarded, no spam.
- `plugins/platforms/discord/voice/speaker.py` — `WP-WAKE-GATE` (1x): `sole_allowed_speaker` falls back to the `channel.voice_states` roster when the member cache is empty (a gateway without guild chunking has `channel.members` empty, so every packet attributed to 0 and every utterance was discarded unattributed). Only fires with exactly one human present, allowlist-gated.
- Durable copy: `~/.hermes/profiles/waypoint/patches/wp_voice_wake_gate.patch`.
- Config (optional, JSON, re-read on mtime change, no restart needed): `~/.hermes/profiles/waypoint/config/voice_wake_gate.json` — keys `enabled`, `threshold` (0-1, default 0.5), `confirm_windows` (default 2), `window_seconds` (default 30), `model_path`. File absent = defaults.
- Dependency: pm extra `wake-openwakeword` (pyopen-wakeword 1.1.0). Installed 2026-12-19 into the pm venv generation selected at gateway start.

## After any Hermes update (the reason this skill exists)

1. Check the tree: `cd ~/.hermes/hermes-agent && git diff --stat` — the updater autostashes local patches and restores them; if the restore parked or dropped the patch, `grep -n WP-WAKE-GATE plugins/platforms/discord/voice/receiver.py` comes up empty.
2. If missing: `git apply ~/.hermes/profiles/waypoint/patches/wp_voice_wake_gate.patch` from the repo root. Fix rejects by hand, never skip them.
3. If upstream moved the `check_silence` call or renamed things, re-do the three edits by hand: loader+call in receiver.py, to_thread at the check_silence call site in adapter.py, voice_states fallback in speaker.py. Then regenerate the patch file: `git diff > ~/.hermes/profiles/waypoint/patches/wp_voice_wake_gate.patch`.
4. Compile with the selected pm venv python: `python3 -m py_compile plugins/platforms/discord/voice/receiver.py plugins/platforms/discord/adapter.py`.
5. Run the receiver-level test (below); ALL PASS required.
6. Gateway restart needed for repo changes to load (pm venv changes too).

## Verify (no restart needed)

Run with the CURRENT selected venv python (newest dir under
`~/.hermes/installs/*/environments/`, or `~/.hermes/tools/python-*/bin/python3`):

```
<V>/bin/python3 ~/.hermes/profiles/waypoint/scripts/test_receiver_gate.py
```

Expected: `RESULT: ALL PASS` (hey-hermes fixture kept, no-wake speech dropped,
follow-up window kept, other user dropped). Fixtures live in
`scripts/fixtures/`; if missing, regenerate via the text_to_speech tool — never
fake a result. Unit-level: `scripts/test_wp_gate.py`; attribution fallback:
`scripts/test_speaker_fallback.py`.
- Gate tests with per-user window state must use DISTINCT user ids for drop
  assertions — a drop tested on a user who just passed a wake utterance rides
  the 30 s follow-up window and passes, failing the assertion. Use a fresh id
  for every negative case.

## Live verification after restart

- `wp_wake_gate: loaded` (logged by the receiver's logger) lands in gateway.log. The gate's own decision lines (`PASS ... (wake word)` / `PASS ... (window)` / `DROP ...`) come from the gate module's logger — gateway.log is component-filtered, so those lines land in **agent.log** unless the module's logger is named `plugins.platforms.discord.voice.receiver` (the fix, loaded on the NEXT restart after editing). When in doubt, grep both logs:
  `grep -h "wp_wake_gate" ~/.hermes/profiles/waypoint/logs/{gateway,agent}.log | tail`
- The receiver's teardown line is the fastest audio-path triage: `VoiceReceiver stopped (frames ok=N, decrypt_failed=N, dave_unmapped_dropped=N)`. frames ok>0 with zero `Voice input from user` lines = utterances decoded but discarded unattributed (speaker.py fallback territory, not the gate). frames ok=0 = no audio arrived at all — mic/mute/relay problem on the user's side, do not debug attribution.
- If NOTHING logs and voice still answers everything: the gate didn't load (fail-open). Check the load failure line — usually pyopen_wakeword missing from the gateway's runtime generation -> `hermes pm install --extra wake-openwakeword` + restart.

## Tuning (shop feedback)

- False wakes (noise trips it): raise `threshold` toward 0.6-0.7, `confirm_windows` to 3.
- Misses (he says "hey hermes" twice): lower `threshold` to 0.45, keep confirm at 2.
- Write the JSON config file; it hot-reloads — no restart, no repo edit.

## Doctor check

The daily doctor cron (`scripts/waypoint_doctor_cron.py`) includes a presence
check: `grep -c "WP-WAKE-GATE" ~/.hermes/hermes-agent/plugins/platforms/discord/voice/receiver.py`
must be 3 (loader block + check_silence + flush_pending call sites) and
`grep -c "WP-WAKE-GATE" .../voice/speaker.py` must be 1. Zero after an update
= patch clobbered; re-apply per above and say so in the daily doctor report.

## Never

- Never commit the patch into the repo's git history — autostash + this skill's re-apply procedure is the update path.
- Never swap the wake model for a paid one without the owner's say-so.
- Never "verify" with fabricated output — the fixtures + ALL PASS are the evidence.
