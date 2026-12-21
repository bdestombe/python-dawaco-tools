"""I/O functions for interfacing with the Plenty management system."""

import ast
from collections.abc import Callable

import numpy as np
import pandas as pd

"""
CAWPXX_LT10C  # ICAS pand niveau middenkom
HEW9XX_LT50C  # IKIEF pand niveau pand 9
"""

MpcodeFilter = Callable[[str], bool]

# relate mpcode to sec_pa tag. Should exclude vervallen
secs_pa_fun: dict[str, MpcodeFilter] = {
    "CAWP01": lambda s: "PCP 1" in s,
    "CAWP02": lambda s: "PCP 2" in s,
    "CAWP03": lambda s: "PCP 3" in s,
    "CAWP04": lambda s: "PCP 4" in s,
    "CAWP05": lambda s: "PCP 5" in s,
    "CAWP06": lambda s: "PCP 6" in s,
    "CAWQ01": lambda s: "PCQ 1" in s,
    "CAWQ02": lambda s: "PCQ 2" in s,
    "CAWQ03": lambda s: "PCQ 3" in s,
    "CAWQ04": lambda s: "PCQ 4" in s,
    "CAWQ05": lambda s: "PCQ 5" in s,
    "CAWQ06": lambda s: "PCQ 6" in s,
    "HEW901": lambda s: "PM91" in s,
    "HEW902": lambda s: "PM92" in s,
    "HEW903": lambda s: "PM93" in s,
    "HEW904": lambda s: "PM94" in s,
    "HEW905": lambda s: "PM95" in s,
    "HEW906": lambda s: "PM96" in s,
    "HEW101": lambda s: "PM101" in s,
    "HEW102": lambda s: "PM102" in s,
    "HEW103": lambda s: "PM103" in s,
    "HEW104": lambda s: "PM104" in s,
    "HEW105": lambda s: "PM105" in s,
    "HEW106": lambda s: "PM106" in s,
    "CAWRAF": lambda s: "PCR" in s,
    "CAWSAF": lambda s: "PCS" in s,
    "CAWAAF": lambda s: "PCA" in s,
    "CAWHAA": lambda s: "PCH" in s,
    "HEW4AA": lambda s: "PM4" in s,
    "HEWPAF": lambda s: "PMHP" in s,
    "BEWARU": lambda s: "PBA" in s,
    "BEWBRU": lambda s: "PBB" in s,
    "BEWCRU": lambda s: "PBC" in s,
    "BEWPRU": lambda s: "PBHP" in s,
    "HEW801": lambda s: s == "PM8 01",
    "HEW802": lambda s: s == "PM8 02",
    "HEW803": lambda s: s == "PM8 03",
    "HEW804": lambda s: s == "PM8 04",
    "HEW805": lambda s: s == "PM8 05",
    "HEW806": lambda s: s == "PM8 06",
    "HEW807": lambda s: s == "PM8 07",
    "HEW808": lambda s: s == "PM8 08",
    "HEW809": lambda s: s == "PM8 09",
    "HEW810": lambda s: s == "PM8 10",
    "HEW811": lambda s: s == "PM8 11",
    "HEW812": lambda s: s == "PM8 12",
    "HEI801": lambda s: s == "IM8 01",
    "HEI802": lambda s: s == "IM8 02",
    "HEI803": lambda s: s == "IM8 03",
    "HEI804": lambda s: s == "IM8 04",
    "HEI805": lambda s: s == "IM8 05",
    "HEI806": lambda s: s == "IM8 06",
    "HEI807": lambda s: s == "IM8 07",
    "HEI808": lambda s: s == "IM8 08",
    "HEI809": lambda s: s == "IM8 09",
    "HEI810": lambda s: s == "IM8 10",
    "HEI811": lambda s: s == "IM8 11",
    "HEI812": lambda s: s == "IM8 12",
    "HEI813": lambda s: s == "IM8 13",
    "HEI814": lambda s: s == "IM8 14",
    "HEI815": lambda s: s == "IM8 15",
    "HEI816": lambda s: s == "IM8 16",
    "HEI817": lambda s: s == "IM8 17",
    "HEI818": lambda s: s == "IM8 18",
    "HEI819": lambda s: s == "IM8 19",
    "HEI820": lambda s: s == "IM8 20",
    "CAA1DP_FT10": lambda _s: False,  # Bemaling?
    "HNWHAA_FQ10P": lambda _s: False,  # Gooi
    "LAWLAA_FQ10P": lambda _s: False,  # Gooi
    "LAWLAA_FQ20R": lambda _s: False,  # Gooi
    "LAWLAA_FQ10R": lambda _s: False,  # Gooi
}


# FLOW: m3/h inclusief return flow. Infiltration is positive. Extraction is negative. (MODFLOW convention)
secs_pa_flow = {
    "CAWP01": "-(4 * CAWP01_FQ10R + 4 * CAWP01_FQ11R)",
    "CAWP02": "-(CAWP02_FQ10R.mul(4).add(CAWP02_FQ11R.mul(4))).where((index < '2016-01-01') | (index >= '2019-01-01'), other=CAWP02_FT10.add(CAWP02_FQ11R.mul(4)))",
    "CAWP03": "-(4 * CAWP03_FQ10R + 4 * CAWP03_FQ11R)",
    "CAWP04": "-(4 * CAWP04_FQ10R + 4 * CAWP04_FQ11R)",
    "CAWP05": "-(CAWP05_FQ10R.mul(4).add(CAWP05_FQ11R.mul(4))).where((index < '2016-02-01') | (index >= '2018-01-01'), other=CAWP05_FT10.add(CAWP05_FQ11R.mul(4)))",
    "CAWP06": "-(4 * CAWP06_FQ10R + 4 * CAWP06_FQ11R)",
    "CAWQ01": "-(CAWQ01_FQ10R.mul(4).add(CAWQ01_FQ11R.mul(4))).where((index < '2012-01-01') | (index >= '2013-01-01'), other=CAWQ01_FT10.add(CAWQ01_FQ11R.mul(4)))",
    "CAWQ02": "-(4 * CAWQ02_FQ10R + 4 * CAWQ02_FQ11R)",
    "CAWQ03": "-(4 * CAWQ03_FQ10R + 4 * CAWQ03_FQ11R)",
    "CAWQ04": "-(4 * CAWQ04_FQ10R + 4 * CAWQ04_FQ11R)",
    "CAWQ05": "-(4 * CAWQ05_FQ10R + 4 * CAWQ05_FQ11R)",
    "CAWQ06": "-(4 * CAWQ06_FQ10R + 4 * CAWQ06_FQ11R)",
    "HEW901": "-(4 * HEW901_FQ10R + 4 * HEW901_FQ11R)",
    "HEW902": "-(4 * HEW902_FQ10R + 4 * HEW902_FQ11R)",
    "HEW903": "-(4 * HEW903_FQ10R + 4 * HEW903_FQ11R)",
    "HEW904": "-(4 * HEW904_FQ10R + 4 * HEW904_FQ11R)",
    "HEW905": "-(4 * HEW905_FQ10R + 4 * HEW905_FQ11R)",
    "HEW906": "-(HEW906_FQ10R.mul(4).add(HEW906_FQ11R.mul(4))).where((index < '2016-01-01') | (index >= '2018-01-01'), other=HEW906_FT10.add(HEW906_FQ11R.mul(4)))",
    "HEW101": "-(4 * HEW101_FQ10R + 4 * HEW101_FQ11R)",
    "HEW102": "-(4 * HEW102_FQ10R + 4 * HEW102_FQ11R)",
    "HEW103": "-(4 * HEW103_FQ10R + 4 * HEW103_FQ11R)",
    "HEW104": "-(4 * HEW104_FQ10R + 4 * HEW104_FQ11R)",
    "HEW105": "-(4 * HEW105_FQ10R + 4 * HEW105_FQ11R)",
    "HEW106": "-(4 * HEW106_FQ10R + 4 * HEW106_FQ11R)",
    "CAWRAF": "-4 * CAWRAF_FQ10R",
    "CAWSAF": "-4 * CAWSAF_FQ10R",
    "CAWAAF": "-4 * CAWAAF_FQ10R",
    "CAWHAA": "-4 * CAWHAA_FQ10R",
    "HEW4AA": "-4 * HEW4AA_FQ10R",
    "HEWPAF": "-(HEWPAF_FQ10R.mul(4)).where((index < '2012-01-01') | (index >= '2013-01-01'), other=HEWPAF_FT10)",
    "BEWARU": "-(BEWARU_FQ10R.mul(4)).where((index < '2004-01-01') | (index >= '2005-01-01'), other=BEWARU_FT10)",
    "BEWBRU": "-(BEWBRU_FQ10R.mul(4)).where((index < '2016-01-01') | (index >= '2018-01-01'), other=BEWBRU_FT10)",
    "BEWCRU": "-4 * BEWCRU_FQ10R",
    "BEWPRU": "-4 * BEWPRU_FQ10R",
    "HEW8AF": "-4 * HEW8AF_FQ10R",  # Double check. correct according to overview Henk
    "HEW801": "-4 * HEW801_FQ10R",
    "HEW802": "-4 * HEW802_FQ10R",
    "HEW803": "-4 * HEW803_FQ10R",
    "HEW804": "-4 * HEW804_FQ10R",
    "HEW805": "-4 * HEW805_FQ10R",
    "HEW806": "-4 * HEW806_FQ10R",
    "HEW807": "-4 * HEW807_FQ10R",
    "HEW808": "-4 * HEW808_FQ10R",
    "HEW809": "-4 * HEW809_FQ10R",
    "HEW810": "-4 * HEW810_FQ10R",
    "HEW811": "-4 * HEW811_FQ10R",
    "HEW812": "-4 * HEW812_FQ10R",
    # Only use these if deltatime is 15 minutes or less, else use HEI, or create new tags with avg HEI8AA_FQ10R
    # Domain assumption: distribute HEI8AA return flow evenly over the 20 HEI8xx injection wells.
    "HEI801": "4 * HEI801_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI802": "4 * HEI802_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI803": "4 * HEI803_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI804": "4 * HEI804_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI805": "4 * HEI805_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI806": "4 * HEI806_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI807": "4 * HEI807_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI808": "4 * HEI808_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI809": "4 * HEI809_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI810": "4 * HEI810_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI811": "4 * HEI811_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI812": "4 * HEI812_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI813": "4 * HEI813_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI814": "4 * HEI814_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI815": "4 * HEI815_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI816": "4 * HEI816_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI817": "4 * HEI817_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI818": "4 * HEI818_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI819": "4 * HEI819_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI820": "4 * HEI820_FQ10R - 4 * HEI8AA_FQ10R / 20",
    "HEI": "4 * (- HEI8AA_FQ10R + HEI801_FQ10R + HEI802_FQ10R + HEI803_FQ10R + HEI804_FQ10R + HEI805_FQ10R + HEI806_FQ10R + HEI807_FQ10R + HEI808_FQ10R + HEI809_FQ10R + HEI810_FQ10R + HEI811_FQ10R + HEI812_FQ10R + HEI813_FQ10R + HEI814_FQ10R + HEI815_FQ10R + HEI816_FQ10R + HEI817_FQ10R + HEI818_FQ10R + HEI819_FQ10R + HEI820_FQ10R)",
    "CAA1DP": "-4 * CAA1DP_FQ10C",  # ECAS Double check times 4? pos or neg?
    "HNWHAA": "-4 * LAWHAA_FQ10R",  # Huizen. HNWHAA_FQ10P is een berekening van enkel LAWHAA_FQ10R
    "LAWHAA": "-4 * LAWHAA_FQ10R",  # Huizen
    "LAWLAAZUID": "-4 * LAWLAA_FQ20R",
    "LAWLAANOORD": "-4 * LAWLAA_FQ10R",
    "HVAOAF": "4 * HVAOAF_FQ10R",  # Aanvoer ICAS+DWAT
    "IKIEFbedrijfswater": "4 * HEIDBA_FQ10R + 4 * HEZ3AF_FQ10R + 4 * HEZ5EF_FQ10R",
    "IKIEFbassin": "-4 * HEIDBA_FQ10R + 4 * HEZS01_FQ10R + 4 * HEZS02_FQ10R",
}

# Opposite sign!
# FLOW: m3/h exclusief return flow. Infiltration is negative. Extraction is positive. Pastas convention.
tra_alias = {
    "DWATOnt": "-(HEW801 + HEW802 + HEW803 + HEW804 + HEW805 + HEW806 + HEW807 + HEW808 + HEW809 + HEW810 + HEW811 + HEW812)",
    "DWATInf": "- HEI",
    "DWAT-Netto": "DWATOnt + DWATInf",
    "ICAS-P1-Ont": "-CAWP01",
    "ICAS-P2-Ont": "-CAWP02",
    "ICAS-P3-Ont": "-CAWP03",
    "ICAS-P4-Ont": "-CAWP04",
    "ICAS-P5-Ont": "-CAWP05",
    "ICAS-P6-Ont": "-CAWP06",
    "ICAS-Q1-Ont": "-CAWQ01",
    "ICAS-Q2-Ont": "-CAWQ02",
    "ICAS-Q4-Ont": "-CAWQ04",
    "ICAS-Q3-Ont": "-CAWQ03",
    "ICAS-Q5-Ont": "-CAWQ05",
    "ICAS-Q6-Ont": "-CAWQ06",
    "ICASPOnt": "-(CAWP01 + CAWP02 + CAWP03 + CAWP04 + CAWP05 + CAWP06)",
    "ICASQOnt": "-(CAWQ01 + CAWQ02 + CAWQ03 + CAWQ04 + CAWQ05 + CAWQ06)",
    "ICASPQOnt": "ICASPOnt + ICASQOnt",
    "NHDzROnt": "-CAWRAF",
    "NHDzSOnt": "-CAWSAF",
    "NHDzRSOnt": "NHDzROnt + NHDzSOnt",
    "NHDz-Tot-Excl-RS-Ont": "-(CAWAAF + CAWHAA + HEW4AA + HEWPAF)",
    "NHDz-Tot-Incl-RS-Ont": "-(CAWAAF + CAWHAA + HEW4AA + HEWPAF + CAWRAF + CAWSAF)",
    "ICASPQRSOnt": "ICASPQOnt + NHDzRSOnt",
    "ICASspui": "-4 * (CAWP01_FQ11R + CAWP02_FQ11R + CAWP03_FQ11R + CAWP04_FQ11R + CAWP05_FQ11R + CAWP06_FQ11R + CAWQ01_FQ11R + CAWQ02_FQ11R + CAWQ03_FQ11R + CAWQ04_FQ11R + CAWQ05_FQ11R + CAWQ06_FQ11R)",
    "ICASInf": "- HVAOAF - 4 * HEI8AA_FQ10R + CAA1DP + ICASspui",
    "ICASPQRSNetto": "ICASInf + ICASPQRSOnt",
    "ICASPQNetto": "ICASInf + ICASPQOnt",
    "Bemaling": "-CAA1DP",  # ECAS
    "IKIEF-9-1-Ont": "-HEW901",
    "IKIEF-9-2-Ont": "-HEW902",
    "IKIEF-9-3-Ont": "-HEW903",
    "IKIEF-9-4-Ont": "-HEW904",
    "IKIEF-9-5-Ont": "-HEW905",
    "IKIEF-9-6-Ont": "-HEW906",
    "IKIEF9Ont": "-(HEW901 + HEW902 + HEW903 + HEW904 + HEW905 + HEW906)",
    "IKIEF-10-1-Ont": "-HEW101",
    "IKIEF-10-2-Ont": "-HEW102",
    "IKIEF-10-3-Ont": "-HEW103",
    "IKIEF-10-4-Ont": "-HEW104",
    "IKIEF-10-5-Ont": "-HEW105",
    "IKIEF-10-6-Ont": "-HEW106",
    "IKIEF10Ont": "-(HEW101 + HEW102 + HEW103 + HEW104 + HEW105 + HEW106)",
    "IKIEF910Ont": "IKIEF9Ont + IKIEF10Ont",
    "IKIEFspui": "-4 * (HEW901_FQ11R + HEW902_FQ11R + HEW903_FQ11R + HEW904_FQ11R + HEW905_FQ11R + HEW906_FQ11R + HEW101_FQ11R + HEW102_FQ11R + HEW103_FQ11R + HEW104_FQ11R + HEW105_FQ11R + HEW106_FQ11R)",
    "IKIEFInf": "-4 * HVAOAF_FQ20R - IKIEFbedrijfswater + IKIEFspui",
    "IKIEF910Netto": "IKIEFInf + IKIEF910Ont",
    "IKIEFBassinNetto": "-IKIEFbassin",
    "IKIEF910BasNetto": "IKIEF910Netto + IKIEFBassinNetto",
    "NHDz-A-Ont": "-CAWAAF",
    "NHDz-H-Ont": "-CAWHAA",
    "NHDz-4-Ont": "-HEW4AA",
    "NHDz-HP-Ont": "-HEWPAF",
    "BER-A-Ont": "-(BEWARU)",
    "BER-B-Ont": "-(BEWBRU)",
    "BER-C-Ont": "-(BEWCRU)",
    "BER-HP-Ont": "-(BEWPRU)",
    "BER-Tot-Ont": "-(BEWARU + BEWBRU + BEWCRU + BEWPRU)",
    "Gooi-Laren-Z-Ont": "-(LAWLAAZUID)",
    "Gooi-Laren-N-Ont": "-(LAWLAANOORD)",
    "Gooi-Laren-Z+N-Ont": "-(LAWLAAZUID + LAWLAANOORD)",
    "Gooi-Huizen-Ont": "-(HNWHAA)",
    "Gooi-Tot-Ont": "-(LAWLAAZUID + LAWLAANOORD + HNWHAA)",
}


def _expression_names(expression: str) -> set[str]:
    return {node.id for node in ast.walk(ast.parse(expression, mode="eval")) if isinstance(node, ast.Name)}


def _resolve_sec_pa_fun_keys(name: str, seen: frozenset[str] = frozenset()) -> frozenset[str]:
    if name in seen:
        return frozenset()
    if name in secs_pa_fun:
        return frozenset({name})
    if name in tra_alias:
        expression = tra_alias[name]
    elif name in secs_pa_flow:
        expression = secs_pa_flow[name]
    elif "_" in name:
        sec_pa_key = name.split("_", maxsplit=1)[0]
        if sec_pa_key in secs_pa_fun:
            return frozenset({sec_pa_key})
        return frozenset()
    else:
        return frozenset()

    sec_pa_fun_keys: set[str] = set()
    for dependency in _expression_names(expression):
        sec_pa_fun_keys.update(_resolve_sec_pa_fun_keys(dependency, seen | {name}))
    return frozenset(sec_pa_fun_keys)


def _make_tra_alias_fun(sec_pa_fun_keys: frozenset[str]) -> MpcodeFilter:
    return lambda s: any(secs_pa_fun[key](s) for key in sec_pa_fun_keys)


tra_alias_fun: dict[str, MpcodeFilter] = {key: _make_tra_alias_fun(_resolve_sec_pa_fun_keys(key)) for key in tra_alias}


PLENTY_DAILY_SUM_FLAG = 5.0
PLENTY_MAX_ABS_VALUE = 10000.0


def mpcode_to_sec_pa_tag(mpcode: str) -> str:
    """Return the sec_pa tag for a single mpcode.

    Parameters
    ----------
    mpcode : str
        Mpcode

    Returns
    -------
    sec_pa_tag : str
        sec_pa tag
    """
    # df['a'] = df['a'].apply(lambda x: x + 1)
    for k, fun in secs_pa_fun.items():
        if fun(mpcode):
            return k

    return ""


def mpcode_to_sec_pa_flow(df_plenty: pd.DataFrame, mpcode: str) -> pd.Series:
    """Return the flow for a single mpcode.

    Parameters
    ----------
    df_plenty : pd.DataFrame
        Plenty data
    mpcode : str
        Mpcode

    Returns
    -------
    flow : float
        Flow in m3/h for the specific well
    """
    if not isinstance(mpcode, str):
        msg = "single mpcode allowed"
        raise TypeError(msg)
    patag = mpcode_to_sec_pa_tag(mpcode)
    flow_eq = secs_pa_flow[patag]
    return df_plenty.eval(flow_eq)


def get_required_patags_for_flow(df: pd.DataFrame | None = None) -> set[str]:
    """Return the required Plenty tags for the flow calculation.

    If `df` is None, the tags are returned for all wells. Otherwise, the tags are returned for the wells in `df`.

    Parameters
    ----------
    df : pd.DataFrame, optional

    Returns
    -------
    tags : list
        List of required Plenty tags
    """
    if df is None:
        comb = " ".join(secs_pa_flow.values())
    else:
        unique_secs = list(set(get_sec_pa(df)))
        pa_flow_eqs = [secs_pa_flow.get(k, k) for k in unique_secs]
        comb = " ".join(pa_flow_eqs)

    for c in "().=":
        comb = comb.replace(c, " ")

    return set(filter(lambda s: "_" in s, comb.split(" ")))


def get_sec_pa(df: pd.DataFrame) -> list[str]:
    """Return the sec_pa tag for each well in `df`.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame with well data. Must contain the columns `MpCode` and `Soort`

    Returns
    -------
    sec : list
        List of sec_pa tags
    """
    ispomp = ispomp_filter(df)
    mpcodes = df.reset_index().MpCode
    return np.where(ispomp, list(map(mpcode_to_sec_pa_tag, mpcodes)), "").astype(str).tolist()


def ispomp_filter(df: pd.DataFrame) -> pd.Series:
    """Return a boolean array indicating whether each well is a pump well.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame with well data. Must contain the columns `MpCode` and `Soort`

    Returns
    -------
    ispomp : np.ndarray
        Boolean array indicating whether a well is a pump well or not
    """
    return df.Filtnr == 0


def get_nput_dict(df: pd.DataFrame) -> dict[str, float]:
    """Count active pump rows in each sector represented in `df`.

    Parameters
    ----------
    df : pd.DataFrame
        Well metadata with `MpCode` and `Filtnr`. If `Verval_datum` is present,
        pump rows with a non-null retirement date are not counted.

    Returns
    -------
    nput_dict : dict
        Active pump counts by sector.
    """
    ispomp = ispomp_filter(df)
    if "Verval_datum" in df.columns:
        ispomp &= df["Verval_datum"].isna()
    mpcodes = df[ispomp].reset_index().MpCode
    u, counts = np.unique(list(map(mpcode_to_sec_pa_tag, mpcodes)), return_counts=True)
    nput_dict = {str(k): float(v) for k, v in zip(u, counts, strict=True)}
    nput_dict[""] = np.nan
    return nput_dict


def get_nput(df: pd.DataFrame) -> list[float]:
    """Return the active pump count for each well's sector.

    Parameters
    ----------
    df : pd.DataFrame
        Well metadata with `MpCode`, `Filtnr`, and optional `Verval_datum`.

    Returns
    -------
    nput : list of float
        Sector counts, or NaN for non-pump rows and sectors without active pumps.
    """
    sec = get_sec_pa(df)
    nput_dict = get_nput_dict(df)
    return [nput_dict.get(k, np.nan) for k in sec]


def _normalize_single_plenty_row(df_plenty: pd.Series | pd.DataFrame) -> pd.DataFrame:
    if isinstance(df_plenty, pd.Series):
        try:
            date = pd.Timestamp(str(df_plenty.name))
        except (ValueError, TypeError):
            date = pd.Timestamp.now()

        return pd.DataFrame(
            columns=df_plenty.index.values,
            data=df_plenty.values.reshape(1, -1),
            index=pd.DatetimeIndex([date]),
        )

    if isinstance(df_plenty, pd.DataFrame):
        if len(df_plenty) != 1:
            msg = "Only one value/timestamp/average allowed"
            raise ValueError(msg)
        return df_plenty

    raise NotImplementedError


def _eval_single_plenty_flow(df_plenty: pd.DataFrame, flow_eq: str) -> float:
    if not flow_eq:
        return np.nan

    flow = df_plenty.eval(flow_eq)
    if isinstance(flow, pd.Series):
        return float(flow.iloc[0])

    return float(np.asarray(flow).reshape(-1)[0])


def get_flow(df: pd.DataFrame, df_plenty: pd.Series | pd.DataFrame, *, divide_by_nput: bool = True) -> np.ndarray:
    """Return the flow for each well in `df` for one Plenty timestamp.

    Parameters
    ----------
    df : pd.DataFrame
        Well metadata with `MpCode`, `Filtnr`, and optional `Verval_datum`.
    df_plenty : pd.DataFrame
        Plenty data
    divide_by_nput : bool, optional
        If True, divide sector flow by the active pump count in `df`.
        The result is a sector estimate, not a measured flow per well;
        retired rows can also carry this estimate.

    Returns
    -------
    flow : np.ndarray
        One-dimensional flow array. Non-pump rows and normalized estimates
        for sectors without active pumps receive ``np.nan``.
    """
    df_plenty = _normalize_single_plenty_row(df_plenty)

    required_pa_tags = get_required_patags_for_flow(df=df)
    if missing_tags := required_pa_tags.difference(df_plenty.columns):
        msg = f"`df_plenty` requires the following Plenty tags:\n{missing_tags}"
        raise ValueError(msg)
    if not isinstance(df_plenty.index, pd.DatetimeIndex):
        msg = "Index needs to be a date"
        raise TypeError(msg)

    sec = get_sec_pa(df)
    u_sec = set(sec)
    u_pa_flow_eqs = [secs_pa_flow.get(k, k) for k in u_sec]
    u_pa_flow = [_eval_single_plenty_flow(df_plenty, eq) for eq in u_pa_flow_eqs]

    if divide_by_nput:
        nput_dict = get_nput_dict(df)
        pa_flow_dict = {k: v / nput_dict.get(k, np.nan) for k, v in zip(u_sec, u_pa_flow, strict=True)}
    else:
        pa_flow_dict = dict(zip(u_sec, u_pa_flow, strict=True))

    return np.array([pa_flow_dict.get(k, k) for k in sec], dtype=float)


def get_flows(df: pd.DataFrame, df_plenty: pd.Series | pd.DataFrame, *, divide_by_nput: bool = True) -> np.ndarray:
    """Alias for :func:`get_flow` retained for backward compatibility.

    Parameters
    ----------
    df : pd.DataFrame
        Well metadata with `MpCode`, `Filtnr`, and optional `Verval_datum`.
    df_plenty : pd.DataFrame
        Plenty data
    divide_by_nput : bool, optional
        If True, divide sector flow by the active pump count in `df`.

    Returns
    -------
    flow : np.ndarray
        One-dimensional flow array. Non-pump rows receive ``np.nan``.
    """
    return get_flow(df, df_plenty, divide_by_nput=divide_by_nput)


def get_sec_pa_flows(df_plenty: pd.DataFrame) -> pd.DataFrame:
    """Return the sec_pa flows as defined in `secs_pa_flow` for the Plenty data `df_plenty`.

    Parameters
    ----------
    df_plenty : pd.DataFrame
        Plenty data

    Returns
    -------
    flows : pd.DataFrame
        sec_pa_flows as defined in `secs_pa_flow` for the Plenty data `df_plenty`
    """
    return pd.DataFrame({k: df_plenty.eval(v) for k, v in secs_pa_flow.items()})


def get_tra_flows(df_plenty: pd.DataFrame) -> pd.DataFrame:
    """Return the TRA flows as defined in `tra_alias` for the Plenty data `df_plenty`.

    Parameters
    ----------
    df_plenty : pd.DataFrame
        Plenty data

    Returns
    -------
    flows : pd.DataFrame
        tra_flows as defined in `tra_alias` for the Plenty data `df_plenty`
    """
    sec_flows = get_sec_pa_flows(df_plenty)
    df = pd.concat((df_plenty, sec_flows), axis=1)
    tra_alias_keys = list(tra_alias.keys())

    # while True:
    for _i in range(5):
        for k in tra_alias:
            if k in df.columns:
                continue
            try:
                df[k] = df.eval(tra_alias[k])
                tra_alias_keys.remove(k)
            except (KeyError, ValueError, SyntaxError):
                pass

    if tra_alias_keys:
        pass

    return df[tra_alias.keys()]


def get_plenty_data(fp, center_average_values=None, *, sanity_checks=True):
    """Return the Plenty data from the file `fp`.

    Parameters
    ----------
    fp : str
        Path to Plenty data
    center_average_values : bool, optional
        If True, the indices are centered over the measurement period. If False, the values are not centered. If None, the configuration in the Excel is read to determine whether to center the indices
    sanity_checks : bool, optional
        If True, sanity checks are performed

    Returns
    -------
    data : pd.DataFrame
        Plenty data
    """
    data = pd.read_excel(fp, skiprows=9, index_col="ophaal tijdstip", na_values=["EOF"])
    data_index = pd.DatetimeIndex(data.index)
    data.index = data_index
    config_df = pd.read_excel(fp, skiprows=0, nrows=5, header=None, usecols=[0, 1, 3])
    if config_df.iloc[4, 0] != "gemiddelde ?":
        msg = "Unable to read configuration. Set `center_average_values` manually"
        raise ValueError(msg)
    is_dagsom = config_df.iloc[0, 2] == PLENTY_DAILY_SUM_FLAG
    if is_dagsom:
        msg = "Dagsom not supported. In other parts flow units are assumed instead of dagsom's 'm3'."
        raise ValueError(msg)

    if sanity_checks:
        # check config is in sync with the data
        timedelta_config = pd.Timedelta(f"{config_df.iloc[2, 1]}h")
        if timedelta_config != (data.index[1] - data.index[0]):
            msg = "Configuration and data are not in sync"
            raise ValueError(msg)
        if timedelta_config != (data.index[-1] - data.index[-2]):
            msg = "Configuration and data are not in sync"
            raise ValueError(msg)
        inferred_freq = pd.infer_freq(data_index)
        if inferred_freq is None:
            msg = "Unable to infer frequency from data. Missing rows?"
            raise ValueError(msg)
        if timedelta_config != pd.Timedelta(inferred_freq):
            msg = "Unable to infer frequency from data. Missing rows?"
            raise ValueError(msg)

        data[data.abs() > PLENTY_MAX_ABS_VALUE] = np.nan

    if center_average_values is None:
        is_avg = config_df.iloc[4, 1] == "ja"
        is_actual_values = config_df.iloc[0, 2] == 1.0

        center_average_values = (is_avg and is_actual_values) or is_dagsom

    if center_average_values:
        timedelta = data.index[1] - data.index[0]
        data.index -= timedelta / 2

    return data
