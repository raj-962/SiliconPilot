"""YAML configuration loading, inheritance and validation."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]

OBJECTIVES = ("area", "timing", "balanced")
OPENLANE_MODES = ("auto", "openlane2", "openlane1", "custom")


class ConfigError(ValueError):
    """Raised when a configuration file is missing, malformed or invalid."""


def deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge `override` into a copy of `base`. Lists and scalars are replaced."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    return data


def _resolve(path: Path, seen: tuple[Path, ...]) -> dict:
    path = path.resolve()
    if path in seen:
        chain = " -> ".join(p.name for p in (*seen, path))
        raise ConfigError(f"circular 'extends': {chain}")
    data = _read_yaml(path)
    parent = data.pop("extends", None)
    if parent is None:
        return data
    parent_path = (path.parent / parent).resolve()
    return deep_merge(_resolve(parent_path, (*seen, path)), data)


def load_config(path: str | Path) -> dict:
    """Load a YAML config (following `extends:`), validate it and return the resolved dict."""
    path = Path(path)
    if not path.is_absolute() and not path.exists():
        path = REPO_ROOT / path
    cfg = _resolve(path, ())
    validate(cfg)
    cfg["_source"] = str(path.resolve())
    return cfg


def _num_list(cfg: dict, key: str, errors: list[str], low: float, high: float,
              allow_empty: bool = False) -> None:
    values = cfg["exploration"].get(key)
    label = f"exploration.{key}"
    if values is None or not isinstance(values, list):
        errors.append(f"{label} must be a list")
        return
    if not values and not allow_empty:
        errors.append(f"{label} must not be empty")
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            errors.append(f"{label}: {v!r} is not a number")
        elif not low <= v <= high:
            errors.append(f"{label}: {v} outside allowed range [{low}, {high}]")
    if len(set(values)) != len(values):
        errors.append(f"{label} contains duplicates")


def validate(cfg: dict) -> None:
    """Validate a resolved config. Raises ConfigError listing every problem found."""
    errors: list[str] = []

    for section in ("project", "technology", "optimization", "constraints", "exploration",
                    "verification", "openlane"):
        if not isinstance(cfg.get(section), dict):
            errors.append(f"missing section: {section}")
    if errors:
        raise ConfigError("; ".join(errors))

    p, t = cfg["project"], cfg["technology"]
    for key in ("name", "top_module"):
        if not p.get(key) or not isinstance(p[key], str):
            errors.append(f"project.{key} is required")
    p.setdefault("clock_port", "clk")
    for key in ("pdk", "std_cell_library"):
        if not t.get(key):
            errors.append(f"technology.{key} is required")

    if cfg["optimization"].get("objective") not in OBJECTIVES:
        errors.append(f"optimization.objective must be one of {OBJECTIVES}")

    c = cfg["constraints"]
    for key in ("max_area_mm2", "min_frequency_mhz"):
        v = c.get(key)
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
            errors.append(f"constraints.{key} must be a positive number")

    _num_list(cfg, "clock_periods", errors, 0.5, 1000)
    _num_list(cfg, "utilization", errors, 5, 90)
    _num_list(cfg, "aspect_ratio", errors, 0.25, 4.0)
    cfg["exploration"].setdefault("stretch_clock_periods", [])
    _num_list(cfg, "stretch_clock_periods", errors, 0.5, 1000, allow_empty=True)
    variants = cfg["exploration"].setdefault("variants", ["baseline"])
    if not isinstance(variants, list) or not variants or not all(isinstance(v, str) for v in variants):
        errors.append("exploration.variants must be a non-empty list of names")

    v = cfg["verification"]
    v.setdefault("enabled", True)
    v.setdefault("timeout_s", 300)
    v.setdefault("pass_marker", "TB_RESULT: PASS")
    v.setdefault("dump_vcd", False)
    v.setdefault("testbench", f"tb_{p.get('top_module', 'top')}.v")

    o = cfg["openlane"]
    o.setdefault("mode", "auto")
    o.setdefault("timeout_s", 7200)
    o.setdefault("run_tag", "run")
    o.setdefault("command", None)
    o.setdefault("cwd", None)
    o.setdefault("extra_config", {})
    o.setdefault("min_free_gb", 2.0)
    if o["mode"] not in OPENLANE_MODES:
        errors.append(f"openlane.mode must be one of {OPENLANE_MODES}")
    if o["mode"] == "custom" and not o["command"]:
        errors.append("openlane.mode 'custom' requires openlane.command")
    if o["command"] is not None and not (isinstance(o["command"], list)
                                         and all(isinstance(a, str) for a in o["command"])):
        errors.append("openlane.command must be a list of strings")
    if isinstance(o["min_free_gb"], bool) or not isinstance(o["min_free_gb"], (int, float)) or o["min_free_gb"] < 0:
        errors.append("openlane.min_free_gb must be a number >= 0")
    if not isinstance(o["extra_config"], dict):
        errors.append("openlane.extra_config must be a mapping")

    if errors:
        raise ConfigError("invalid configuration:\n  - " + "\n  - ".join(errors))


def config_hash(cfg: dict) -> str:
    """Stable short hash of the resolved config (ignores the source path)."""
    payload = {k: v for k, v in cfg.items() if not k.startswith("_")}
    blob = json.dumps(payload, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def design_dir(cfg: dict, root: Path = REPO_ROOT) -> Path:
    return root / "designs" / cfg["project"]["name"]


def rtl_dir(cfg: dict, variant: str, root: Path = REPO_ROOT) -> Path:
    base = design_dir(cfg, root)
    return base / "rtl" if variant == "baseline" else base / "variants" / variant


def testbench_path(cfg: dict, root: Path = REPO_ROOT) -> Path:
    return design_dir(cfg, root) / "tb" / cfg["verification"]["testbench"]


def as_any(value: Any) -> Any:  # pragma: no cover - tiny helper for type checkers
    return value
