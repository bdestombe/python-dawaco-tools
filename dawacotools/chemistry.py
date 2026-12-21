"""Read and interpret groundwater chemistry results from DAWACO."""

from collections.abc import Mapping
from datetime import date, timedelta
from math import isfinite

import pandas as pd

from dawacotools.io import _filter_selection_where_clause, _read_sql_query, _required_timestamp, _sql, _table

_REDOX_MARKERS = {
    "oxygen": ("oxygen", 0.5),
    "nitrate_as_n": ("nitrate", 0.5),
    "nitrate_as_no3": ("nitrate", 0.5 * 62.004 / 14.007),
    "manganese": ("manganese", 0.05),
    "iron": ("iron", 0.1),
    "sulfate": ("sulfate", 0.5),
}


def get_daw_chemistry(
    mpcode: str,
    filternr: float | str | None = None,
    *,
    parnr: int | None = None,
    parameter_name: str | None = None,
    partial_match_mpcode: bool = False,
    start_date: str | date | None = None,
    end_date: str | date | None = None,
) -> pd.DataFrame:
    """
    Return reported groundwater chemistry results for matching monitoring points.

    Parameters
    ----------
    mpcode : str
        Non-blank monitoring-point code or substring.
    filternr : int, float or str, optional
        Filter number, if only one screen is wanted.
    parnr : int, optional
        DAWACO parameter number.
    parameter_name : str, optional
        Non-blank literal substring of the parameter name, matched without
        regard to case using the database's case rules. If ``parnr`` is also
        provided, both filters must match. Unnamed results do not match.
    partial_match_mpcode : bool, default False
        Look up monitoring-point codes containing ``mpcode`` as a
        case-sensitive substring. Otherwise match the whole code.
    start_date, end_date : str or date, optional
        Inclusive calendar-date bounds on the sampling date. Either bound
        may be omitted. For datetime inputs, the time of day is ignored.

    Returns
    -------
    pandas.DataFrame
        One row per result, with sample record reference ``Monrec``, sampling
        ``Datum``, ``MpCode``, ``Filtnr``, ``Parnr``, and source fields
        ``Naam``, ``Waarde``, ``Eenheid``, and ``Betr``. Repeated results are
        retained. Values, units, and ``Betr`` are not interpreted or converted.
        No separate reporting or detection limit is inferred.
    """
    if not isinstance(mpcode, str) or not mpcode.strip():
        msg = "mpcode must be a non-empty monitoring-point code"
        raise ValueError(msg)

    start = _required_timestamp(start_date, "start_date").date() if start_date is not None else None
    end = _required_timestamp(end_date, "end_date").date() if end_date is not None else None
    if start is not None and end is not None and start > end:
        msg = "start_date must be on or before end_date"
        raise ValueError(msg)

    where_clause, params = _filter_selection_where_clause(
        "Filters", mpcode=mpcode, filternr=filternr, partial_match_mpcode=partial_match_mpcode
    )
    if start is not None:
        where_clause += " AND GwkMon.Datum >= :start_date"
        params["start_date"] = start
    if end is not None:
        where_clause += " AND GwkMon.Datum < :end_exclusive"
        params["end_exclusive"] = end + timedelta(days=1)
    if parnr is not None:
        where_clause += " AND GwkMet.Parnr = :parnr"
        params["parnr"] = parnr
    if parameter_name is not None:
        if not isinstance(parameter_name, str) or not parameter_name.strip():
            msg = "parameter_name must be a non-blank string"
            raise ValueError(msg)
        escaped_name = parameter_name.translate(str.maketrans({char: f"!{char}" for char in "!%_["}))
        where_clause += " AND LOWER(Naam) LIKE LOWER(:parameter_name) ESCAPE '!'"
        params["parameter_name"] = f"%{escaped_name}%"

    query = (
        _sql(  # noqa: S608
            """
    SELECT GwkMet.Monrec AS Monrec, GwkMon.Datum AS Datum, Filters.MpCode, Filters.Filtnr,
           GwkMet.Parnr AS Parnr, Naam, Waarde, Eenheid, Betr
    FROM {gwkmet} AS GwkMet
    INNER JOIN {gwkmon} AS GwkMon ON GwkMon.Recnum = GwkMet.Monrec
    INNER JOIN {filters} AS Filters ON Filters.Recnum = GwkMon.Filtrec
    LEFT JOIN {gwkpar} AS GwkPar ON GwkPar.Parnr = GwkMet.Parnr
    """,
            gwkmet=_table("GwkMet"),
            gwkmon=_table("GwkMon"),
            filters=_table("Filters"),
            gwkpar=_table("GwkPar"),
        )
        + where_clause
        + "\nORDER BY GwkMon.Datum, GwkMet.Monrec, GwkMet.Parnr"
    )
    return _read_sql_query(query, params=params, parse_dates={"Datum": {"errors": "raise"}}, coerce_float=False)


def _redox_threshold_side(value: float, unit: str, qualifier: str, threshold: float) -> bool | None:
    unit = unit.strip().lower().replace("\u00b5", "u").replace("\u03bc", "u")
    if not isfinite(value) or value < 0:
        return None
    if unit == "ug/l":
        value /= 1000
    elif unit != "mg/l":
        return None

    qualifier = qualifier.strip()
    if qualifier in {"", "="}:
        return value >= threshold
    if (qualifier == "<" and 0 < value <= threshold) or (qualifier == "<=" and value < threshold):
        return False
    if qualifier in {">", ">="} and value >= threshold:
        return True
    return None


def _redox_category(markers: Mapping[str, bool]) -> tuple[str, str | None]:
    oxygen, nitrate, manganese, iron, sulfate = (
        markers.get(marker) for marker in ("oxygen", "nitrate", "manganese", "iron", "sulfate")
    )
    if oxygen is None:
        return "indeterminate", None
    if oxygen or nitrate:
        if manganese or iron:
            return "mixed", None
        if manganese is False and iron is False:
            return ("oxic", "oxygen_reduction") if oxygen else ("anoxic", "nitrate_reduction")
    elif nitrate is False:
        if iron and sulfate is not None:
            return "anoxic", "iron_or_sulfate_reduction" if sulfate else "methanogenesis"
        if iron is False and manganese is not None:
            return ("anoxic", "manganese_reduction") if manganese else ("suboxic", None)
    return ("oxygenated" if oxygen else "low_oxygen"), None


def estimate_redox(results: pd.DataFrame, *, parameters: Mapping[int, str]) -> pd.DataFrame:
    """
    Estimate redox conditions separately for each groundwater sample.

    This is a conservative screening adaptation of Jurgens et al. (2009),
    U.S. Geological Survey Open-File Report 2009-1004, Tables 1 and 2
    (https://pubs.usgs.gov/of/2009/1004/). Process labels are inferred, not
    direct observations. Sulfide is not evaluated, so iron and sulfate
    reduction are not distinguished.

    Parameters
    ----------
    results : pandas.DataFrame
        Reported chemistry rows with ``Monrec``, ``Parnr``, ``Waarde``,
        ``Eenheid``, and ``Betr``, as returned by ``get_daw_chemistry``.
        Supply dissolved concentrations in mg/L or ug/L. Blank or missing
        ``Betr`` and ``=`` are treated as unqualified values. Bounds ``<``,
        ``<=``, ``>``, and ``>=`` count only when they establish which side
        of the threshold the concentration is on. Other qualifiers,
        unusable measurements, and conflicting evidence are not inferred.
    parameters : mapping of int to str
        Verified DAWACO parameter numbers mapped to ``oxygen``,
        ``nitrate_as_n`` or ``nitrate_as_no3`` (depending on mass basis),
        ``manganese``, ``iron``, or ``sulfate``. Unmapped rows are ignored
        as evidence, not as samples.

    Returns
    -------
    pandas.DataFrame
        One row per sample with ``Monrec``, ``Redox``, and ``RedoxProcess``.
        Without usable oxygen evidence the state is ``indeterminate``.
        ``oxygenated`` and ``low_oxygen`` indicate that oxygen is known but
        there is insufficient evidence for a more specific classification.
    """
    unknown = set(parameters.values()) - _REDOX_MARKERS.keys()
    if unknown:
        msg = f"Unsupported redox markers: {', '.join(sorted(unknown))}"
        raise ValueError(msg)
    if results["Monrec"].isna().any():
        msg = "All chemistry rows must have a Monrec sample reference"
        raise ValueError(msg)

    observations = results.loc[results["Parnr"].isin(parameters), ["Monrec", "Parnr", "Waarde", "Eenheid", "Betr"]]
    samples: dict[object, dict[str, set[bool]]] = {monrec: {} for monrec in results["Monrec"].unique()}
    for monrec, parnr, value, unit, qualifier in zip(
        observations["Monrec"],
        observations["Parnr"],
        pd.to_numeric(observations["Waarde"], errors="coerce").astype(float),
        observations["Eenheid"].astype("string").fillna(""),
        observations["Betr"].astype("string").fillna(""),
        strict=True,
    ):
        marker, threshold = _REDOX_MARKERS[parameters[parnr]]
        side = _redox_threshold_side(value, unit, qualifier, threshold)
        if side is not None:
            samples[monrec].setdefault(marker, set()).add(side)

    estimates = []
    for monrec, evidence in samples.items():
        markers = {marker: next(iter(sides)) for marker, sides in evidence.items() if len(sides) == 1}
        estimates.append((monrec, *_redox_category(markers)))

    return pd.DataFrame(estimates, columns=pd.Index(["Monrec", "Redox", "RedoxProcess"]))
