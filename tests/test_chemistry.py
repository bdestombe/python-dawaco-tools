import pandas as pd
import pytest

from dawacotools import estimate_redox

PARAMETERS = {1: "oxygen", 2: "nitrate_as_no3", 3: "manganese", 4: "iron", 5: "sulfate"}


@pytest.mark.parametrize(
    ("concentrations", "expected"),
    [
        ([0.5, None, 0.01, 0.02, None], ("oxic", "oxygen_reduction")),
        ([0.4, 2.22, 0.01, 0.02, None], ("anoxic", "nitrate_reduction")),
        ([0.4, 2.20, 0.05, 0.02, None], ("anoxic", "manganese_reduction")),
        ([0.4, 2.20, 0.05, 0.1, 0.5], ("anoxic", "iron_or_sulfate_reduction")),
        ([0.4, 2.20, None, 0.1, 0.4], ("anoxic", "methanogenesis")),
        ([0.4, 2.20, 0.01, 0.02, 10.0], ("suboxic", None)),
        ([0.5, None, 0.05, None, None], ("mixed", None)),
        ([0.4, 2.22, None, 0.1, None], ("mixed", None)),
        ([0.4, None, None, 0.1, 1.0], ("low_oxygen", None)),
        ([0.5, None, None, 0.02, None], ("oxygenated", None)),
        ([None, 2.2, 0.05, 0.1, 1.0], ("indeterminate", None)),
    ],
)
def test_estimate_redox_uses_diagnostic_markers_only(concentrations, expected):
    results = pd.DataFrame({
        "Monrec": 10,
        "Parnr": list(PARAMETERS),
        "Waarde": concentrations,
        "Eenheid": "mg/L",
        "Betr": None,
    })

    estimates = estimate_redox(results, parameters=PARAMETERS)

    assert list(estimates.itertuples(index=False, name=None)) == [(10, *expected)]


def test_estimate_redox_uses_nitrate_as_nitrogen_without_conversion():
    results = pd.DataFrame({
        "Monrec": 10,
        "Parnr": [1, 2, 3, 4],
        "Waarde": [0.4, 0.6, 0.01, 0.02],
        "Eenheid": "mg/L",
        "Betr": None,
    })

    estimates = estimate_redox(results, parameters={**PARAMETERS, 2: "nitrate_as_n"})

    assert list(estimates.itertuples(index=False, name=None)) == [(10, "anoxic", "nitrate_reduction")]


def test_estimate_redox_keeps_samples_separate_and_only_uses_decisive_bounds():
    results = pd.DataFrame(
        [
            (10, 1, 500.0, "ug/L", "<"),
            (10, 3, 0.01, "mg/L", None),
            (10, 4, 0.02, "mg/L", None),
            (11, 1, 500.0, "ug/L", "<="),
            (12, 1, 0.5, "mg/L", ">="),
            (12, 1, 500.0, "ug/L", None),
            (12, 1, 0.4, "mg/L", None),
            (13, 1, 500.0, "%", None),
            (14, 1, 0.5, "mg/L", "unknown"),
            (15, 99, 1.0, "mg/L", None),
            (16, 1, 0.5, "mg/L", ">="),
            (17, 1, 0.5, "mg/L", ">"),
            (18, 1, -1.0, "mg/L", None),
            (19, 1, float("inf"), "mg/L", None),
        ],
        columns=["Monrec", "Parnr", "Waarde", "Eenheid", "Betr"],
    )

    estimates = estimate_redox(results, parameters=PARAMETERS)

    assert dict(zip(estimates["Monrec"], estimates["Redox"], strict=True)) == {
        10: "low_oxygen",
        11: "indeterminate",
        12: "indeterminate",
        13: "indeterminate",
        14: "indeterminate",
        15: "indeterminate",
        16: "oxygenated",
        17: "oxygenated",
        18: "indeterminate",
        19: "indeterminate",
    }
