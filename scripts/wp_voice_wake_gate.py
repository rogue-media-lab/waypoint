"""Waypoint voice-channel wake gate (openWakeWord) — local add-on for Hermes.

Loaded (lazily, fail-open) by the patched VoiceReceiver in
plugins/platforms/discord/voice/receiver.py. The splice calls
``filter_utterances(completed)`` on the classic voice-channel path
(``check_silence``); the realtime Grok path (``drain_pending``) is untouched.

Behavior: an utterance reaches the agent (STT -> reply) only if
  a) it contains the wake word ("hey hermes", pyopen-wakeword model), or
  b) it arrives inside that user's wake window (default 30 s, refreshed on
     every gated pass — Alexa-style follow-up).
Anything else — side talk, shop noise, other people — is dropped before STT.

Tuning: ~/.hermes/profiles/waypoint/config/voice_wake_gate.json (re-read on
mtime change, no restart needed):
  enabled          true/false (false = pass everything through)
  threshold        0.0-1.0 wake score needed to count a window as a hit (default 0.5)
  confirm_windows  consecutive over-threshold 80 ms windows required (default 2)
  window_seconds   per-user follow-up window after a hit (default 30)
  window_refresh   true = a window pass re-opens the window (old Alexa-style
                   refresh — keeps the gate open forever when the mic picks
                   up shop noise); false (default) = only a wake-word hit
                   opens/extends the window
  model_path       .tflite wake model (default: Hermes bundled "hey hermes")

Fail-open: any error loading the model or scoring an utterance passes that
utterance through. A dead gate must never deafen the shop.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

logger = logging.getLogger(
    # The gateway's component filter only routes these logger prefixes to
    # gateway.log; anything else (agent.log) makes live gate decisions
    # invisible where you look for them.
    "plugins.platforms.discord.voice.receiver"
)

PROFILE = Path.home() / ".hermes" / "profiles" / "waypoint"
CONFIG_PATH = PROFILE / "config" / "voice_wake_gate.json"
DEFAULT_MODEL = (
    Path.home() / ".hermes" / "hermes-agent" / "speech" / "wake_word" / "wakewords" / "hey_hermes.tflite"
)

DEFAULTS = {
    "enabled": True,
    "threshold": 0.5,
    "confirm_windows": 2,
    "window_seconds": 30.0,
    "window_refresh": False,
    "model_path": str(DEFAULT_MODEL),
}

_SRC_RATE = 48000      # Discord native PCM rate
_SRC_CHANNELS = 2      # stereo
_TGT_RATE = 16000      # openWakeWord input rate
_DECIM = _SRC_RATE // _TGT_RATE          # 3
_FRAME = 1280                            # 80 ms of 16 kHz int16
_MAX_WARN_DROPS = 3                      # INFO-level drops per user before going quiet

# 48 kHz stereo s16le -> bytes per source frame pair
_SRC_BYTES = _SRC_RATE * _SRC_CHANNELS * 2

_state: dict = {}     # {"config": ..., "mtime": ..., "engine": ..., "windows": {...}, "warned": {...}}


def _load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        mtime = CONFIG_PATH.stat().st_mtime
        if _state.get("mtime") == mtime and "config" in _state:
            return _state["config"]
        if CONFIG_PATH.is_file():
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        _state["mtime"] = mtime
        _state["config"] = cfg
    except FileNotFoundError:
        _state["config"] = cfg
    except Exception as e:
        if not _state.get("config"):
            _state["config"] = cfg
        logger.warning("wp_wake_gate: config read failed, using %s: %s", "cached" if _state.get("config") else "defaults", e)
        return _state["config"]
    if cfg is not _state.get("config"):
        # config changed: rebuild engine on next use
        _state.pop("engine", None)
        logger.info("wp_wake_gate: config (re)loaded: %s", {k: cfg[k] for k in DEFAULTS})
    return cfg


def _engine(cfg: dict):
    """(features, model) for scoring, built once per config generation."""
    eng = _state.get("engine")
    if eng is not None:
        return eng
    try:
        from pyopen_wakeword import OpenWakeWord, OpenWakeWordFeatures
    except Exception as e:
        raise RuntimeError(f"pyopen_wakeword not importable in this runtime: {e}") from e
    model_path = Path(cfg.get("model_path") or DEFAULT_MODEL)
    if not model_path.is_file():
        raise RuntimeError(f"wake model missing: {model_path}")
    features = OpenWakeWordFeatures.from_builtin()
    model = OpenWakeWord.from_model(str(model_path))
    _state["engine"] = (features, model)
    logger.info("wp_wake_gate: engine ready (model=%s, threshold=%.2f, confirm=%d, window=%.0fs)",
                model_path.name, float(cfg["threshold"]), int(cfg["confirm_windows"]), float(cfg["window_seconds"]))
    return _state["engine"]


def _to_16k_mono(pcm: bytes):
    """48 kHz stereo s16le -> 16 kHz mono int16 numpy array."""
    import numpy as np
    a = np.frombuffer(pcm, dtype=np.int16)
    n = (len(a) // (_DECIM * _SRC_CHANNELS)) * _DECIM * _SRC_CHANNELS
    a = a[:n].reshape(-1, _SRC_CHANNELS)
    mono = a.mean(axis=1).reshape(-1, _DECIM)[:, 0]  # decimate by 3, L/R averaged
    return mono.astype(np.int16)


def _score(pcm: bytes, cfg: dict):
    """True when the utterance contains the wake word.

    Scores the whole utterance in 80 ms windows; a hit needs
    ``confirm_windows`` consecutive windows over ``threshold`` — a real phrase
    holds the score up, an ambient phoneme spikes one window.
    """
    import numpy as np
    features, model = _engine(cfg)
    with_reset = getattr(features, "reset", None)
    if with_reset:
        features.reset()
    model_reset = getattr(model, "reset", None)
    if model_reset:
        model_reset()
    samples = _to_16k_mono(pcm)
    threshold = float(cfg["threshold"])
    need = max(1, int(cfg["confirm_windows"]))
    best = 0.0
    streak = 0
    for off in range(0, len(samples), _FRAME):
        frame = np.ascontiguousarray(samples[off: off + _FRAME])
        if len(frame) == 0:
            break
        over = False
        for emb in features.process_streaming(frame.tobytes()):
            for score in model.process_streaming(emb):
                best = max(best, float(score))
                if score >= threshold:
                    over = True
        streak = streak + 1 if over else 0
        if streak >= need:
            return True
    return False


def _windows() -> dict:
    return _state.setdefault("windows", {})


def _warned() -> dict:
    return _state.setdefault("warned", {})


def filter_utterances(completed: list) -> list:
    """[(user_id, pcm48k_stereo)] -> gated list; never raises (fail-open)."""
    if not completed:
        return completed
    cfg = _load_config()
    if not cfg.get("enabled", True):
        return completed
    now = time.monotonic()
    wins = _windows()
    # prune expired windows so the dict can't grow forever
    for uid in [u for u, exp in wins.items() if exp < now]:
        wins.pop(uid, None)
    out = []
    for user_id, pcm in completed:
        try:
            duration = len(pcm) / _SRC_BYTES
            if duration < 0.1:
                continue  # too short to be anything
            expiry = wins.get(user_id, 0.0)
            if expiry > now:
                if cfg.get("window_refresh", False):
                    wins[user_id] = now + float(cfg["window_seconds"])  # follow-up: refresh
                logger.info("wp_wake_gate: PASS user=%s (window, %.1fs left) %.1fs audio",
                            user_id, expiry - now, duration)
                out.append((user_id, pcm))
                continue
            if _score(pcm, cfg):
                wins[user_id] = now + float(cfg["window_seconds"])
                _warned()[user_id] = 0
                logger.info("wp_wake_gate: PASS user=%s (wake word) %.1fs audio", user_id, duration)
                out.append((user_id, pcm))
            else:
                n = _warned().get(user_id, 0)
                _warned()[user_id] = n + 1
                if n < _MAX_WARN_DROPS:
                    logger.info("wp_wake_gate: DROP user=%s %.1fs audio (no wake word; drop %d of session)",
                                user_id, duration, n + 1)
                else:
                    logger.debug("wp_wake_gate: DROP user=%s %.1fs audio", user_id, duration)
        except Exception as e:
            # Fail-open per utterance: a scoring failure must not deafen anyone.
            logger.warning("wp_wake_gate: score failed, passing utterance through: %s", e)
            out.append((user_id, pcm))
    return out
