"""Read reported groundwater chemistry results from DAWACO."""

import pandas as pd

from dawacotools.io import _filter_selection_where_clause, _read_sql_query, _sql, _table


def get_daw_chemistry(
    mpcode: str,
    filternr: float | str | None = None,
    *,
    parnr: int | None = None,
    parameter_name: str | None = None,
    partial_match_mpcode: bool = False,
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

    where_clause, params = _filter_selection_where_clause(
        "Filters", mpcode=mpcode, filternr=filternr, partial_match_mpcode=partial_match_mpcode
    )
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
