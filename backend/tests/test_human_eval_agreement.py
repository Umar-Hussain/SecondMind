import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("agreement", Path(__file__).resolve().parents[2] / "eval" / "human_eval" / "agreement.py")
agreement = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agreement)


def test_kappa_perfect_and_chance():
    assert agreement.kappa(["y", "n", "y", "n"], ["y", "n", "y", "n"], ["n", "y"]) == 1.0
    assert agreement.kappa(["y", "y", "n", "n"], ["y", "n", "y", "n"], ["n", "y"]) == 0.0


def test_weighted_kappa_penalises_far_disagreement_more():
    near = agreement.kappa([1, 3, 5, 2, 4], [2, 3, 4, 2, 5], [1, 2, 3, 4, 5], "quadratic")
    far = agreement.kappa([1, 3, 5, 2, 4], [5, 1, 1, 5, 1], [1, 2, 3, 4, 5], "quadratic")
    assert near > far
