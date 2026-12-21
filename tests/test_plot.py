import contextily as ctx
import matplotlib as mpl

mpl.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from matplotlib import dates
from matplotlib.backend_bases import MouseButton, MouseEvent
from matplotlib.collections import LineCollection

import dawacotools as dt
from dawacotools import plot as dawaco_plot


@pytest.mark.parametrize(
    ("has_events", "gws_index", "date_text"),
    [
        (True, pd.date_range("2020-01-01", periods=4, freq="6h"), "2020-01-01 06:00"),
        (
            False,
            pd.DatetimeIndex(["2020-01-01 01:00", "2020-01-02 02:30", "2020-01-04 02:30", "2020-01-05 06:00"]),
            "2020-01-02 02:30",
        ),
    ],
)
def test_plot_daw_mp_uses_filter_mpcode_column_and_triwaco_tuple_zlim(monkeypatch, has_events, gws_index, date_text):
    def fake_get_daw_boring(*_args, **_kwargs):
        return pd.DataFrame()

    def fake_plot_daw_mp_map(**kwargs):
        return kwargs["ax"]

    def fake_plot_knmi_meteo(*_args, **_kwargs):
        return None

    event_dates = pd.to_datetime(["2020-01-01 06:00", "2020-01-01 06:00", "2020-01-01 18:00", None])

    def fake_get_daw_accesstowell(mpcode, *, partial_match_mpcode):
        assert mpcode == "MOCK001"
        assert not partial_match_mpcode
        events = pd.DataFrame({
            "Datum": event_dates,
            "Type": ["sensorchange_in", "water_quality_sample", "water_quality_sample", "hand_measurement"],
        })
        return events if has_events else events.iloc[:0]

    monkeypatch.setattr(dawaco_plot, "get_daw_boring", fake_get_daw_boring)
    monkeypatch.setattr(dawaco_plot, "plot_daw_mp_map", fake_plot_daw_mp_map)
    monkeypatch.setattr(dawaco_plot, "plot_knmi_meteo", fake_plot_knmi_meteo)
    monkeypatch.setattr(dawaco_plot, "get_daw_accesstowell", fake_get_daw_accesstowell)

    def fake_get_daw_ts_stijghgt(mpcode, filternr):
        assert isinstance(mpcode, str)
        assert filternr in {1, 2}
        return pd.Series([1.0, 1.1, 1.2, 1.1], index=gws_index, name="mNAP")

    monkeypatch.setattr(dawaco_plot, "get_daw_ts_stijghgt", fake_get_daw_ts_stijghgt)

    fig = dawaco_plot.plot_daw_mp("MOCK001", map_type="satelite")

    ax = fig.axes[0]
    line = next(line for line in ax.lines if line.get_label() == "MOCK001-F1")
    np.testing.assert_array_equal(line.get_xdata(orig=False), dates.date2num(gws_index))
    events = {group.get_label(): group for group in ax.collections if isinstance(group, LineCollection)}
    if has_events:
        assert set(events) == {"Puttoegang: sensorchange_in", "Puttoegang: water_quality_sample"}
        morning, evening = dates.date2num(event_dates[[0, 2]])
        np.testing.assert_array_equal(
            events["Puttoegang: sensorchange_in"].get_segments(), [[[morning, 0], [morning, 0.5]]]
        )
        np.testing.assert_array_equal(
            events["Puttoegang: water_quality_sample"].get_segments(),
            [[[morning, 0.5], [morning, 1]], [[evening, 0.5], [evening, 1]]],
        )
    else:
        assert not events
    assert line.pickable()
    assert {"MOCK001-F1", "MOCK001-F2"} <= {text.get_text() for text in ax.texts}
    fig.canvas.draw()
    x, y = line.get_transform().transform(line.get_xydata()[1])
    mouse = MouseEvent("button_press_event", fig.canvas, x, y, button=MouseButton.LEFT)
    fig.canvas.callbacks.process("button_press_event", mouse)
    assert any(
        text.get_text() == f"MpCode: MOCK001\nFilternr: 1\nDatum: {date_text}\nWaarde: 1.100 mNAP" for text in ax.texts
    )
    marker = next(line for line in ax.lines if line.get_label() == "_selected_gws_point")
    assert marker.get_visible()
    np.testing.assert_array_equal(marker.get_xydata(), line.get_xydata()[[1]])
    plt.close(fig)


def test_label_lines_left_spreads_crowded_labels_without_bridging_gaps():
    fig, ax = plt.subplots()
    ax.plot([0, 4], [1, 2], label="lower", color="red")
    ax.plot([0, 4], [1.001, 2.001], label="upper", color="blue")
    ax.plot([0, 1, 2, 4], [1, np.nan, np.nan, 2], label="gap")
    ax.set(xlim=(0, 4), ylim=(1, 2))

    texts = dawaco_plot.label_lines_left(ax, x_position=0.25, min_label_spacing=20)

    assert [text.get_text() for text in texts] == ["lower", "upper"]
    assert [text.get_color() for text in texts] == ["red", "blue"]
    np.testing.assert_allclose(texts[0].get_position(), (0.25, 1.25))
    y_pixels = [text.get_transform().transform(text.get_position())[1] for text in texts]
    assert y_pixels[1] - y_pixels[0] >= 20 - 1e-9
    plt.close(fig)


def test_plot_daw_map_gws_keys_medians_by_filter_row(monkeypatch):
    filters = dt.get_daw_filters().reset_index(drop=True)
    median_by_filter = {
        ("MOCK001", 1): 1.0,
        ("MOCK001", 2): 2.0,
        ("MOCK002", 1): 3.0,
    }

    def fake_get_daw_ts_stijghgt(mpcode, filternr):
        value = median_by_filter[(mpcode, filternr)]
        index = pd.date_range("2017-01-01", periods=12, freq="D")
        return pd.Series(np.full(index.size, value), index=index, name="mNAP")

    monkeypatch.setattr(dawaco_plot, "get_daw_ts_stijghgt", fake_get_daw_ts_stijghgt)
    fig, ax = plt.subplots()

    filtmeds, plot_ax = dawaco_plot.plot_daw_map_gws(filters, ax=ax)

    assert plot_ax is ax
    assert list(filtmeds[["MpCode", "Filtnr"]].itertuples(index=False, name=None)) == list(median_by_filter.keys())
    np.testing.assert_allclose(filtmeds["gwsmed"], list(median_by_filter.values()))
    plt.close(fig)


def test_plot_daw_mp_map_supports_point_of_interest_marker(monkeypatch):
    def fake_add_basemap(*_args, **_kwargs):
        return None

    monkeypatch.setattr(ctx, "add_basemap", fake_add_basemap)
    mps = dt.get_daw_mps()
    mps.loc["MOCK001", "Soort"] = "Point of interest"
    fig, ax = plt.subplots()
    ax.set_xlim(99990.0, 100010.0)
    ax.set_ylim(499990.0, 500010.0)

    returned_ax = dawaco_plot.plot_daw_mp_map(mpcode="MOCK001", mps=mps, ax=ax, map_type="satelite")

    assert returned_ax is ax
    plt.close(fig)


def test_plot_nlmod_k_labels_horizontal_conductivity_as_kh(monkeypatch):
    model_ds = xr.Dataset(
        data_vars={
            "idomain": (("layer", "icell2d"), np.array([[1], [1]])),
            "kh": (("layer", "icell2d"), np.array([[10.0], [5.0]])),
            "kv": (("layer", "icell2d"), np.array([[1.0], [0.5]])),
            "top": ("icell2d", np.array([2.0])),
            "botm": (("layer", "icell2d"), np.array([[0.0], [-5.0]])),
        },
        coords={
            "layer": np.array([1, 2]),
            "icell2d": np.array([0]),
            "x": ("icell2d", np.array([100000.0])),
            "y": ("icell2d", np.array([500000.0])),
        },
    )
    monkeypatch.setattr(dawaco_plot.xr, "open_dataset", lambda _path: model_ds)
    fig, ax = plt.subplots()

    dawaco_plot.plot_nlmod_k(100000.0, 500000.0, "model.nc", ax)

    assert ax.get_xlabel() == "Kh (m/dag; blauw)"
    assert fig.axes[1].get_xlabel() == "Kv (m/dag; oranje)"
    plt.close(fig)
