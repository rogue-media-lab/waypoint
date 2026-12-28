"""wp_paths — the one place Waypoint scripts learn where things live.

Reads waypoint_paths.yaml (WAYPOINT_PATHS_CONFIG overrides). Fails loud on a missing or
mismatched config: a silent fallback to a hardcoded path is the bug this module replaces.
"""
import os
from pathlib import Path

try:
    import yaml
except ImportError:  # cron runs these scripts on Hermes's bundled interpreter
    yaml = None      # (tools/python-3.14, isolated mode) which has no PyYAML.

_CONFIG_ENV = "WAYPOINT_PATHS_CONFIG"
_DEFAULT_CONFIG = "~/.hermes/data/waypoint_paths.yaml"
SCHEMA_VERSION = 1


def _parse_scalar(raw):
    """Scalar for the fixed shapes used in waypoint_paths.yaml."""
    s = raw.strip()
    if len(s) >= 2 and s[0] in "\"'" and s[-1] == s[0]:
        return s[1:-1]
    if "#" in s:  # trailing comment on a bare value
        s = s.split("#", 1)[0].strip()
    if s.lstrip("-").isdigit():
        return int(s)
    return s


def _fallback_load(lines):
    """Minimal parser for waypoint_paths.yaml when PyYAML is unavailable.

    Supports exactly what that file contains: full-line comments, top-level
    scalars, and one level of named sections holding scalar values. Anything
    else (lists, deeper nesting, empty section values) raises — fail loud,
    never guess a path.
    """
    cfg = {}
    section = None
    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            if ":" not in stripped:
                raise ValueError(f"line {lineno}: unparseable without PyYAML: {stripped!r}")
            key, _, rest = stripped.partition(":")
            rest = rest.strip()
            if rest:
                cfg[key.strip()] = _parse_scalar(rest)
                section = None
            else:
                cfg[key.strip()] = {}
                section = cfg[key.strip()]
        else:
            if section is None or stripped.startswith("-"):
                raise ValueError(f"line {lineno}: unparseable without PyYAML: {stripped!r}")
            key, _, rest = stripped.partition(":")
            if not rest.strip():
                raise ValueError(f"line {lineno}: nested sections unsupported: {stripped!r}")
            section[key.strip()] = _parse_scalar(rest)
    return cfg


def load_paths_config():
    """Return {key: Path} with ~ expanded.

    `WAYPOINT_DB` overrides `paths.vehicle_database`, and works with NO config
    file at all — a fresh clone has no waypoint_paths.yaml, and the README's
    quickstart tells people to set that variable, so it has to be enough on
    its own. The explicit env override also lets a caller sandbox the whole
    CLI without editing a shared config, which is how the test suite runs.
    """
    env_db = os.environ.get("WAYPOINT_DB")
    config_path = Path(os.environ.get(_CONFIG_ENV, _DEFAULT_CONFIG)).expanduser()

    if not config_path.exists():
        if env_db:
            return {"vehicle_database": Path(os.path.expanduser(env_db))}
        # Fail loud, never fall back to a hardcoded path: the silent fallback
        # is the bug this module exists to prevent.
        raise FileNotFoundError(
            f"No path config at {config_path}, and WAYPOINT_DB is not set. "
            f"Either copy waypoint_paths.yaml to {config_path} and edit it, "
            f"or set WAYPOINT_DB=/path/to/vehicle_data.db"
        )

    with open(config_path) as f:
        if yaml is None:
            cfg = _fallback_load(f)
        else:
            cfg = yaml.safe_load(f)
    if cfg.get("version") != SCHEMA_VERSION:
        raise RuntimeError(f"Path config schema mismatch (got {cfg.get('version')}, expected {SCHEMA_VERSION}) "
                           f"in {config_path}.")
    paths = {k: Path(os.path.expanduser(v)) for k, v in cfg["paths"].items()}
    if env_db:
        # Explicit environment override beats the config file, so a caller can
        # sandbox the whole script without editing a shared config.
        paths["vehicle_database"] = Path(os.path.expanduser(env_db))
    return paths


PATHS = load_paths_config()
DB_PATH = PATHS["vehicle_database"]
