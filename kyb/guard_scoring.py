"""Versioned CedarGuard scoring for saved measurements and future paired holdouts."""

from kyb.eval_shared import rank_comparable, rate

SCORING_VERSION = "cedarguard-v2-business-risk"
OVERALL_WEIGHTS = (.90, .05, .05)
CLASS_WEIGHTS = {"manipulated": .80, "unmanipulated": .20}


def score_guard_configurations(configurations):
    """Recompute scores using the original counts and normalization population."""
    scored = []
    for config in configurations:
        rates = {key: rate(config["accuracy"][key]["correct"], config["accuracy"][key]["documents"])
                 for key in CLASS_WEIGHTS}
        accuracy = None if any(value is None for value in rates.values()) else sum(
            CLASS_WEIGHTS[key] * rates[key] for key in CLASS_WEIGHTS
        )
        scored.append({**config, "scores": {**config["scores"], "accuracy": accuracy}})
    rank_comparable(scored, weights=OVERALL_WEIGHTS)
    return scored
