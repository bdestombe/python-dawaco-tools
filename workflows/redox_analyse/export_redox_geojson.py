r"""Export historical DAWACO redox results as one GeoJSON feature per sample.

Run from the repository root with an authenticated DAWACO environment:
    uv run --python 3.12 python -m workflows.redox_analyse.export_redox_geojson .\redox.geojson

The output contains monitoring data. Keep it local unless it is cleared for
sharing. The export includes historical screens and never overwrites a file.
Measurements with a null ``indicator`` are context only. Manganese is context
unless ``--dissolved-manganese`` is set after verifying the lab's reporting
fraction. Raw decimals are stored as strings to preserve precision.
"""

import argparse
import json
from decimal import Decimal
from pathlib import Path

import pandas as pd

from dawacotools import estimate_redox
from dawacotools.io import _read_sql_query, _sql, _sql_in_clause, _table, df2gdf

REDOX_PARAMETERS = {122: "oxygen", 282: "nitrate_as_n", 283: "nitrate_as_no3", 302: "iron", 232: "sulfate"}
MANGANESE_PARAMETERS = {304: "manganese", 306: "manganese"}
CONTEXT_PARAMETERS = (300, 301, 1010)
NITRATE_BASIS = {282: "n", 283: "no3"}
CONTEXT_NAMES = (
    "zuurstof, opgelost",
    "nitraat",
    "ijzer",
    "ijzer (gefiltreerd)",
    "mangaan",
    "mangaan (gefiltreerd)",
    "sulfaat",
    "sulfide",
    "waterstofsulfide",
    "zwavelwaterstof",
    "methaan",
    "redoxpotentiaal",
    "fosfaat",
    "orthofosfaat",
    "ortho-fosfaat",
    "fosfaat, opgelost",
    "orthofosfaat, opgelost",
)

PROCESS_TEXT = {
    "oxygen_reduction": "Oxic: dissolved oxygen is present and the measured metals are below the screening thresholds.",
    "nitrate_reduction": "Anoxic: the measurements are consistent with nitrate reduction.",
    "manganese_reduction": "Anoxic: the measurements are consistent with manganese reduction.",
    "iron_or_sulfate_reduction": "Anoxic: consistent with iron and/or sulfate reduction; sulfide is needed to distinguish them.",
    "methanogenesis": "Anoxic: the iron and sulfate pattern is consistent with methanogenesis, but does not prove it.",
}
STATE_TEXT = {
    "mixed": "Mixed: oxygen or nitrate and elevated dissolved metals give mixed redox evidence.",
    "suboxic": "Suboxic: oxygen is low, without enough nitrate or dissolved-metal evidence to identify a dominant process.",
    "oxygenated": "Oxygenated: oxygen is at least 0.5 mg/L, but other evidence is insufficient to confirm an oxic classification.",
    "low_oxygen": "Low oxygen: oxygen is below 0.5 mg/L, but the dominant redox process cannot be resolved.",
    "indeterminate": "Indeterminate: there is no usable, consistent dissolved oxygen evidence for this sample.",
}


def _read_measurements():
    selection, params = _sql_in_clause(
        "GwkMet.Parnr", [*REDOX_PARAMETERS, *MANGANESE_PARAMETERS, *CONTEXT_PARAMETERS], "parnr"
    )
    names = {f"context_{i}": name for i, name in enumerate(CONTEXT_NAMES)}
    params.update(names)
    query = _sql(
        """
        SELECT GwkMet.Monrec AS Monrec, GwkMon.Datum AS Datum, Filters.MpCode, Filters.Filtnr,
               GwkMet.Parnr AS Parnr, GwkPar.Naam, Waarde, GwkPar.Eenheid, Betr
        FROM {measurements} AS GwkMet
        INNER JOIN {samples} AS GwkMon ON GwkMon.Recnum = GwkMet.Monrec
        LEFT JOIN {filters} AS Filters ON Filters.Recnum = GwkMon.Filtrec
        LEFT JOIN {parameters} AS GwkPar ON GwkPar.Parnr = GwkMet.Parnr
        """,
        measurements=_table("GwkMet"),
        samples=_table("GwkMon"),
        filters=_table("Filters"),
        parameters=_table("GwkPar"),
    )
    placeholders = ", ".join(f":{name}" for name in names)
    query += (
        f"WHERE ({selection}) OR LOWER(LTRIM(RTRIM(GwkPar.Naam))) IN ({placeholders})"
        "\nORDER BY GwkMon.Datum, GwkMet.Monrec, GwkMet.Parnr"
    )
    return _read_sql_query(query, params=params, parse_dates={"Datum": {"errors": "raise"}}, coerce_float=False)


def _read_locations(codes):
    wells = _read_sql_query(_sql("SELECT MpCode, Xcoor, Ycoor FROM {mp}", mp=_table("mp")))
    wells = wells.dropna(subset=["MpCode", "Xcoor", "Ycoor"])
    wells = wells.assign(MpCode=wells["MpCode"].str.casefold())
    wells = wells.loc[wells["MpCode"].isin(codes.astype("string").str.casefold()) & wells["Ycoor"].ne(0)]
    wells = wells.set_index("MpCode")
    if not wells.index.is_unique:
        msg = "DAWACO returned multiple locations for the same monitoring point"
        raise ValueError(msg)
    locations = df2gdf(wells)
    locations = locations.loc[locations.geometry.is_valid].to_crs("EPSG:4326")
    locations = locations.loc[locations.geometry.x.between(-180, 180) & locations.geometry.y.between(-90, 90)]
    return locations.geometry.to_dict()


def _for_estimation(results):
    standardized = results[["Monrec", "Parnr", "Waarde", "Eenheid", "Betr"]].copy()
    for parnr, basis in NITRATE_BASIS.items():
        matching = results["Parnr"].eq(parnr)
        original = results.loc[matching, "Eenheid"]
        units = original.astype("string").str.strip().str.lower().str.replace("\u00b5", "u").str.replace("\u03bc", "u")
        replacements = units.map({f"{unit} {basis}": unit for unit in ("mg/l", "ug/l")})
        standardized.loc[matching, "Eenheid"] = replacements.where(replacements.notna(), original)
    return standardized


def _json_value(value):
    if pd.isna(value):
        return None
    return str(value) if isinstance(value, Decimal) else value


def _features(results, locations, parameters):
    estimates = {
        monrec: (state, process)
        for monrec, state, process in estimate_redox(_for_estimation(results), parameters=parameters).itertuples(
            index=False, name=None
        )
    }
    features = {}
    for row in results.itertuples(index=False):
        if row.Monrec not in features:
            code = row.MpCode
            point = locations.get(code.casefold()) if pd.notna(code) else None
            state, process = estimates[row.Monrec]
            features[row.Monrec] = {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [point.x, point.y]} if point is not None else None,
                "properties": {
                    "monrec": int(row.Monrec),
                    "mpcode": _json_value(code),
                    "filtnr": int(row.Filtnr) if pd.notna(row.Filtnr) else None,
                    "sample_date": row.Datum.date().isoformat() if pd.notna(row.Datum) else None,
                    "redox": state,
                    "redox_process": _json_value(process),
                    "conclusion": PROCESS_TEXT[process] if pd.notna(process) else STATE_TEXT[state],
                    "measurements": [],
                },
            }
        features[row.Monrec]["properties"]["measurements"].append({
            "parnr": int(row.Parnr),
            "name": _json_value(row.Naam),
            "value": _json_value(row.Waarde),
            "unit": _json_value(row.Eenheid),
            "qualifier": _json_value(row.Betr),
            "indicator": parameters.get(row.Parnr),
        })
    return list(features.values())


def export_redox_geojson(output: Path, *, dissolved_manganese: bool = False) -> int:
    """Write all redox-related samples to a new local GeoJSON file."""
    if output.suffix.lower() != ".geojson":
        msg = "Output must have a .geojson extension"
        raise ValueError(msg)
    if output.exists():
        raise FileExistsError(output)
    if not output.parent.is_dir():
        raise FileNotFoundError(output.parent)

    results = _read_measurements()
    parameters = REDOX_PARAMETERS | MANGANESE_PARAMETERS if dissolved_manganese else REDOX_PARAMETERS
    features = _features(results, _read_locations(results["MpCode"]), parameters) if not results.empty else []
    payload = json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, allow_nan=False)
    with output.open("x", encoding="utf-8") as file:
        file.write(payload)
        file.write("\n")
    return len(features)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path, help="Local output .geojson file (must not already exist)")
    parser.add_argument(
        "--dissolved-manganese",
        action="store_true",
        help="Use manganese in estimates only if its dissolved fraction is verified",
    )
    args = parser.parse_args()
    count = export_redox_geojson(args.output, dissolved_manganese=args.dissolved_manganese)
    print(f"Wrote {count} samples to {args.output}")
