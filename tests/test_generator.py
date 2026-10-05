from src.config.generator import generate_experiments, make_exp_id
from src.config.loader import load_config


def test_baseline_matrix_is_18():
    exps = generate_experiments(load_config("config/default.yaml"))
    assert len(exps) == 3 * 3 * 2
    assert [e.index for e in exps] == list(range(1, 19))


def test_stretch_adds_clock_period():
    exps = generate_experiments(load_config("config/default.yaml"), include_stretch=True)
    assert len(exps) == 4 * 3 * 2
    assert {e.clock_period_ns for e in exps} == {10, 8, 6, 5}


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
