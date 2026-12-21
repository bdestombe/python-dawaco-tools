import ast
from types import FunctionType

import numpy as np
import pandas as pd
import pytest

from dawacotools import io_plenty


def _expression_names(expression: str) -> set[str]:
    return {node.id for node in ast.walk(ast.parse(expression, mode="eval")) if isinstance(node, ast.Name)}


def _plenty_tag_names() -> set[str]:
    expressions = list(io_plenty.secs_pa_flow.values()) + list(io_plenty.tra_alias.values())
    return {name for expression in expressions for name in _expression_names(expression) if "_" in name}


def _representative_mpcodes() -> dict[str, str]:
    return {
        **{f"CAWP{i:02d}": f"PCP {i}" for i in range(1, 7)},
        **{f"CAWQ{i:02d}": f"PCQ {i}" for i in range(1, 7)},
        **{f"HEW90{i}": f"PM9{i}" for i in range(1, 7)},
        **{f"HEW10{i}": f"PM10{i}" for i in range(1, 7)},
        "CAWRAF": "PCR",
        "CAWSAF": "PCS",
        "CAWAAF": "PCA",
        "CAWHAA": "PCH",
        "HEW4AA": "PM4",
        "HEWPAF": "PMHP",
        "BEWARU": "PBA",
        "BEWBRU": "PBB",
        "BEWCRU": "PBC",
        "BEWPRU": "PBHP",
        **{f"HEW8{i:02d}": f"PM8 {i:02d}" for i in range(1, 13)},
        **{f"HEI8{i:02d}": f"IM8 {i:02d}" for i in range(1, 21)},
    }


@pytest.mark.parametrize(
    ("tag", "start", "end"),
    [
        ("CAWP02", "2016-01-01", "2019-01-01"),
        ("CAWP05", "2016-02-01", "2018-01-01"),
        ("CAWQ01", "2012-01-01", "2013-01-01"),
        ("HEW906", "2016-01-01", "2018-01-01"),
        ("HEWPAF", "2012-01-01", "2013-01-01"),
        ("BEWARU", "2004-01-01", "2005-01-01"),
        ("BEWBRU", "2016-01-01", "2018-01-01"),
    ],
)
def test_sec_pa_flow_date_masks_use_totalizer_only_inside_affected_interval(tag, start, end):
    start = pd.Timestamp(start)
    end = pd.Timestamp(end)
    index = pd.DatetimeIndex([start - pd.Timedelta(days=1), start, end])
    data = {
        f"{tag}_FQ10R": 1.0,
        f"{tag}_FT10": 100.0,
    }
    if tag in {"CAWP02", "CAWP05", "CAWQ01", "HEW906"}:
        data[f"{tag}_FQ11R"] = 10.0
        expected = np.array([-44.0, -140.0, -44.0])
    else:
        expected = np.array([-4.0, -100.0, -4.0])
    df_plenty = pd.DataFrame(data, index=index)

    actual = df_plenty.eval(io_plenty.secs_pa_flow[tag]).to_numpy()

    np.testing.assert_allclose(actual, expected)


@pytest.mark.parametrize("flow_func", [io_plenty.get_flow, io_plenty.get_flows])
def test_get_flow_returns_1d_array_for_all_pump_metadata(flow_func):
    metadata = pd.DataFrame(
        {
            "MpCode": ["19CNPCP 1", "19CNPCP 3"],
            "Filtnr": [0, 0],
        },
    )
    df_plenty = pd.DataFrame(
        {
            "CAWP01_FQ10R": [1.0],
            "CAWP01_FQ11R": [2.0],
            "CAWP03_FQ10R": [3.0],
            "CAWP03_FQ11R": [4.0],
        },
        index=pd.DatetimeIndex(["2020-01-01"]),
    )

    flow = flow_func(metadata, df_plenty)

    assert flow.shape == (2,)
    np.testing.assert_allclose(flow, [-12.0, -28.0])


@pytest.mark.parametrize("flow_func", [io_plenty.get_flow, io_plenty.get_flows])
def test_get_flow_returns_1d_array_for_mixed_pump_and_non_pump_metadata(flow_func):
    metadata = pd.DataFrame(
        {
            "MpCode": ["19CNPCP 1", "OBS001"],
            "Filtnr": [0, 1],
        },
    )
    df_plenty = pd.DataFrame(
        {
            "CAWP01_FQ10R": [1.0],
            "CAWP01_FQ11R": [2.0],
        },
        index=pd.DatetimeIndex(["2020-01-01"]),
    )

    flow = flow_func(metadata, df_plenty)

    assert flow.shape == (2,)
    np.testing.assert_allclose(flow, [-12.0, np.nan], equal_nan=True)


@pytest.mark.parametrize(
    ("expiry_dates", "expected_count", "expected_flow"),
    [
        ([pd.NaT, pd.NaT, pd.Timestamp("2099-01-01")], 2.0, -6.0),
        ([pd.Timestamp("2019-01-01")] * 3, np.nan, np.nan),
    ],
)
def test_get_flow_normalizes_by_active_pumps_only(expiry_dates, expected_count, expected_flow):
    metadata = pd.DataFrame({
        "MpCode": ["MOCK PCP 1 A", "MOCK PCP 1 B", "MOCK PCP 1 C"],
        "Filtnr": [0, 0, 0],
        "Verval_datum": expiry_dates,
    })
    df_plenty = pd.DataFrame(
        {"CAWP01_FQ10R": [1.0], "CAWP01_FQ11R": [2.0]},
        index=pd.DatetimeIndex(["2020-01-01"]),
    )

    np.testing.assert_allclose(io_plenty.get_nput(metadata), [expected_count] * 3)
    np.testing.assert_allclose(io_plenty.get_flow(metadata, df_plenty), [expected_flow] * 3)
    np.testing.assert_allclose(io_plenty.get_flow(metadata, df_plenty, divide_by_nput=False), [-12.0] * 3)


def test_tra_alias_fun_matches_tra_alias_keys_and_uses_lambdas():
    assert set(io_plenty.tra_alias_fun) == set(io_plenty.tra_alias)
    for fun in io_plenty.tra_alias_fun.values():
        assert isinstance(fun, FunctionType)
        assert fun.__name__ == "<lambda>"


@pytest.mark.parametrize(
    ("alias", "matching_mpcodes", "not_matching_mpcodes"),
    [
        ("ICAS-P1-Ont", ["19CNPCP 1"], ["19CNPCP 2", "PM91", "OBS001"]),
        ("ICASPOnt", ["19CNPCP 1", "19CNPCP 6"], ["19CNPCQ 1", "PM91", "OBS001"]),
        ("ICASPQOnt", ["19CNPCP 1", "19CNPCQ 6"], ["PM91", "PBA", "OBS001"]),
        ("ICASPQRSNetto", ["19CNPCP 1", "19CNPCQ 6", "PCR", "PCS"], ["PM91", "PBA", "OBS001"]),
        ("DWATOnt", ["PM8 01", "PM8 12"], ["IM8 01", "19CNPCP 1", "OBS001"]),
        ("DWATInf", ["IM8 01", "IM8 20"], ["PM8 01", "19CNPCP 1", "OBS001"]),
        ("DWAT-Netto", ["PM8 01", "IM8 20"], ["19CNPCP 1", "OBS001"]),
        ("IKIEF910BasNetto", ["PM91", "PM96", "PM101", "PM106"], ["PCP 1", "IM8 01", "OBS001"]),
        ("BER-B-Ont", ["PBB", "PBB    "], ["PBA", "PBC", "OBS001"]),
        ("BER-Tot-Ont", ["PBA", "PBB", "PBC", "PBHP"], ["PCP 1", "PM91", "OBS001"]),
    ],
)
def test_tra_alias_fun_classifies_representative_alias_membership(
    alias,
    matching_mpcodes,
    not_matching_mpcodes,
):
    tra_filter = io_plenty.tra_alias_fun[alias]

    assert all(tra_filter(mpcode) for mpcode in matching_mpcodes)
    assert not any(tra_filter(mpcode) for mpcode in not_matching_mpcodes)


@pytest.mark.parametrize(
    ("alias", "matching_mpcodes", "not_matching_mpcodes"),
    [
        ("ICASspui", ["PCP 1", "PCQ 6"], ["PM91", "PBA", "OBS001"]),
        ("IKIEFspui", ["PM91", "PM106"], ["PCP 1", "PM8 01", "OBS001"]),
    ],
)
def test_tra_alias_fun_classifies_unambiguous_raw_tag_aliases(
    alias,
    matching_mpcodes,
    not_matching_mpcodes,
):
    tra_filter = io_plenty.tra_alias_fun[alias]

    assert all(tra_filter(mpcode) for mpcode in matching_mpcodes)
    assert not any(tra_filter(mpcode) for mpcode in not_matching_mpcodes)


@pytest.mark.parametrize("alias", ["Bemaling", "IKIEFBassinNetto", "Gooi-Tot-Ont"])
def test_tra_alias_fun_unclassifiable_aliases_return_false(alias):
    tra_filter = io_plenty.tra_alias_fun[alias]

    assert not any(tra_filter(mpcode) for mpcode in ["PCP 1", "PM91", "IM8 01", "PBA", "LAWLAA_FQ20R"])


def test_tra_alias_fun_does_not_infer_sec_pa_from_partial_prefixes():
    tra_filter = io_plenty.tra_alias_fun["ICASInf"]

    assert tra_filter("PCP 1")
    assert not tra_filter("IM8 01")


def test_tra_alias_fun_matches_flow_support_for_all_representative_mpcodes():
    plenty_tags = _plenty_tag_names()
    representative_mpcodes = _representative_mpcodes()
    index = pd.date_range("2020-01-01", periods=len(representative_mpcodes) + 1)
    df_plenty = pd.DataFrame(0.0, columns=pd.Index(sorted(plenty_tags)), index=index)

    for row_number, sec_pa_key in enumerate(representative_mpcodes, start=1):
        perturbed_tags = [tag for tag in plenty_tags if tag.startswith(f"{sec_pa_key}_")]
        assert perturbed_tags
        df_plenty.iloc[row_number, df_plenty.columns.isin(perturbed_tags)] = 1.0

    tra_flows = io_plenty.get_tra_flows(df_plenty)
    base_flows = tra_flows.iloc[0]

    for row_number, mpcode in enumerate(representative_mpcodes.values(), start=1):
        expected_aliases = set(base_flows.index[tra_flows.iloc[row_number].ne(base_flows)])
        actual_aliases = {alias for alias, fun in io_plenty.tra_alias_fun.items() if fun(mpcode)}

        assert actual_aliases == expected_aliases
