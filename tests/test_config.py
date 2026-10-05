import pytest

from src.config.loader import ConfigError, config_hash, deep_merge, load_config


def test_default_config_loads():
    cfg = load_config("config/default.yaml")
    assert cfg["project"]["top_module"] == "calculator_top"
    assert cfg["constraints"]["max_area_mm2"] == 0.10
    assert cfg["openlane"]["mode"] == "auto"


@pytest.mark.parametrize("name,objective", [("area", "area"), ("timing", "timing"), ("balanced", "balanced")])
def test_presets_extend_default(name, objective):
    cfg = load_config(f"config/{name}.yaml")
    assert cfg["optimization"]["objective"] == objective
    assert cfg["technology"]["pdk"] == "sky130A"          # inherited


def test_deep_merge_replaces_lists_and_merges_dicts():
    merged = deep_merge({"a": {"x": 1, "y": [1, 2]}, "b": 1}, {"a": {"y": [9]}, "c": 3})
    assert merged == {"a": {"x": 1, "y": [9]}, "b": 1, "c": 3}


def test_hash_is_stable_and_sensitive():
    a, b = load_config("config/default.yaml"), load_config("config/default.yaml")
    assert config_hash(a) == config_hash(b)
    b["exploration"]["utilization"] = [30]
    assert config_hash(a) != config_hash(b)


def _write(tmp_path, text):
    p = tmp_path / "c.yaml"
    p.write_text(text)
    return p


def test_missing_file():
    with pytest.raises(ConfigError, match="not found"):
        load_config("config/nope.yaml")


def test_invalid_values_report_every_problem(tmp_path):
    p = _write(tmp_path, """
extends: %s
optimization: {objective: fastest}
exploration:
  clock_periods: [10, -1, 10]
  utilization: [30, 120]
  aspect_ratio: []
""" % (__import__("pathlib").Path("config/default.yaml").resolve()))
    with pytest.raises(ConfigError) as exc:
        load_config(p)
    msg = str(exc.value)
    for fragment in ("objective", "clock_periods", "duplicates", "utilization", "aspect_ratio"):
        assert fragment in msg


def test_circular_extends(tmp_path):
    (tmp_path / "a.yaml").write_text("extends: b.yaml\n")
    (tmp_path / "b.yaml").write_text("extends: a.yaml\n")
    with pytest.raises(ConfigError, match="circular"):
        load_config(tmp_path / "a.yaml")


def test_custom_mode_needs_command(tmp_path):
    p = _write(tmp_path, "extends: %s\nopenlane: {mode: custom}\n" %
               __import__("pathlib").Path("config/default.yaml").resolve())
    with pytest.raises(ConfigError, match="requires openlane.command"):
        load_config(p)
