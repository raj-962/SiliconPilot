"""Experiment generation: expand the exploration space into concrete, uniquely-identified runs."""
from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import asdict, dataclass

from .loader import ConfigError


@dataclass(frozen=True)
class Experiment:
    exp_id: str
    index: int
    design: str
    top_module: str
    variant: str
    clock_period_ns: float
    utilization: float
    aspect_ratio: float
    pdk: str
    std_cell_library: str
    clock_port: str = "clk"

    @property
    def target_mhz(self) -> float:
        return round(1000.0 / self.clock_period_ns, 2)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["target_mhz"] = self.target_mhz
        return d


def _whole(value: float) -> int | float:
    value = float(value)
    return int(value) if value.is_integer() else value


def _fmt(value: float) -> str:
    return f"{value:g}"


def make_exp_id(design: str, variant: str, clock: float, util: float, aspect: float,
                pdk: str, lib: str, extra: dict | None = None) -> str:
    """Readable, deterministic ID: identical parameters always give the identical ID."""
    # Canonical numbers: 10, 10.0 and "10" must all give the same ID. Clock and utilization are
    # written as whole numbers when they are whole; aspect ratio is always a float. (This keeps the
    # IDs of experiments created from the YAML lists unchanged.)
    key = json.dumps([design, variant, _whole(clock), _whole(util), float(aspect), pdk, lib, extra or {}],
                     sort_keys=True)
    digest = hashlib.sha1(key.encode()).hexdigest()[:6]
    return f"{design}_{variant}_c{_fmt(clock)}_u{_fmt(util)}_a{_fmt(aspect)}_{digest}"


def generate_experiments(cfg: dict, include_stretch: bool = False,
                         clock: float | None = None, utilization: float | None = None,
                         aspect_ratio: float | None = None,
                         variants: list[str] | None = None) -> list[Experiment]:
    """Expand cfg['exploration'] into a list of Experiments.

    Passing `clock`, `utilization` or `aspect_ratio` pins that axis to a single value, which is
    how a one-off run is requested from the command line.
    """
    ex = cfg["exploration"]
    clocks = list(ex["clock_periods"])
    if include_stretch:
        clocks += [c for c in ex.get("stretch_clock_periods", []) if c not in clocks]
    utils = list(ex["utilization"])
    aspects = list(ex["aspect_ratio"])
    chosen_variants = list(variants or ex.get("variants", ["baseline"]))

    if clock is not None:
        clocks = [clock]
    if utilization is not None:
        utils = [utilization]
    if aspect_ratio is not None:
        aspects = [aspect_ratio]
    for name, vals in (("clock", clocks), ("utilization", utils), ("aspect_ratio", aspects)):
        if not vals:
            raise ConfigError(f"no values for {name}")

    p, t = cfg["project"], cfg["technology"]
    extra = cfg["openlane"].get("extra_config") or {}
    experiments: list[Experiment] = []
    for variant, clk, util, asp in itertools.product(chosen_variants, clocks, utils, aspects):
        experiments.append(Experiment(
            exp_id=make_exp_id(p["name"], variant, clk, util, asp,
                               t["pdk"], t["std_cell_library"], extra),
            index=len(experiments) + 1,
            design=p["name"],
            top_module=p["top_module"],
            variant=variant,
            clock_period_ns=float(clk),
            utilization=float(util),
            aspect_ratio=float(asp),
            pdk=t["pdk"],
            std_cell_library=t["std_cell_library"],
            clock_port=p.get("clock_port", "clk"),
        ))
    ids = [e.exp_id for e in experiments]
    if len(set(ids)) != len(ids):  # pragma: no cover - guarded by config validation
        raise ConfigError("duplicate experiment IDs generated")
    return experiments
