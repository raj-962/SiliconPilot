from src.config.generator import generate_experiments, make_exp_id
from src.config.loader import load_config


def test_baseline_matrix_is_18():
    exps = generate_experiments(load_config("config/default.yaml"))
    assert len(exps) == 3 * 3 * 2
    assert [e.index for e in exps] == list(range(1, 19))


def test_stretch_adds_clock_period():
    exps = generate_experiments(load_config("config/default.yaml"), include_stretch=True)
    assert len(exps) == 5 * 3 * 2
    assert {e.clock_period_ns for e in exps} == {10, 8, 6, 9, 8.5}


def test_ids_unique_and_stable():
    cfg = load_config("config/default.yaml")
    a, b = generate_experiments(cfg), generate_experiments(cfg)
    assert [e.exp_id for e in a] == [e.exp_id for e in b]
    assert len({e.exp_id for e in a}) == len(a)


def test_id_changes_with_any_parameter():
    base = make_exp_id("calc", "baseline", 10, 30, 1.0, "sky130A", "hd")
    assert base != make_exp_id("calc", "baseline", 8, 30, 1.0, "sky130A", "hd")
    assert base != make_exp_id("calc", "fast", 10, 30, 1.0, "sky130A", "hd")
    assert base != make_exp_id("calc", "baseline", 10, 30, 1.0, "sky130A", "hd", {"X": 1})


def test_pinning_axes_gives_single_run():
    exps = generate_experiments(load_config("config/default.yaml"), clock=7, utilization=35, aspect_ratio=1.5)
    assert len(exps) == 1
    e = exps[0]
    assert (e.clock_period_ns, e.utilization, e.aspect_ratio) == (7, 35, 1.5)
    assert e.target_mhz == round(1000 / 7, 2)


def test_variants_multiply_the_matrix():
    cfg = load_config("config/default.yaml")
    exps = generate_experiments(cfg, variants=["baseline", "cla"])
    assert len(exps) == 36


def test_same_parameters_give_the_same_id_however_they_are_written():
    """Regression: `--clock 10` (float) and the YAML's 10 (int) used to hash to different IDs."""
    assert make_exp_id("calc", "baseline", 10, 40, 1.0, "sky130A", "hd") == \
           make_exp_id("calc", "baseline", 10.0, 40.0, 1, "sky130A", "hd")
    cfg = load_config("config/default.yaml")
    from_matrix = next(e for e in generate_experiments(cfg) if (e.clock_period_ns, e.utilization, e.aspect_ratio) == (10, 40, 1.0))
    pinned = generate_experiments(cfg, clock=10, utilization=40, aspect_ratio=1.0)[0]
    assert pinned.exp_id == from_matrix.exp_id


def test_existing_matrix_ids_are_unchanged():
    """The IDs of runs already on disk must not change, or finished experiments would be rerun."""
    cfg = load_config("config/default.yaml")
    ids = {e.index: e.exp_id for e in generate_experiments(cfg)}
    assert ids[1] == "calculator_baseline_c10_u30_a1_ea71bf"
    assert ids[3] == "calculator_baseline_c10_u40_a1_13bf8d"
    assert ids[18] == "calculator_baseline_c6_u50_a1.2_0bf247"
