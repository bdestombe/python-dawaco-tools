"""Plotting functions for visualizing groundwater and geological data."""

from operator import itemgetter
from weakref import ref

import contextily as ctx
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xarray as xr

# import locale
from matplotlib import dates, patheffects
from matplotlib.axes import Axes
from matplotlib.collections import LineCollection, PatchCollection
from matplotlib.patches import Polygon
from matplotlib.text import Text
from xyzservices import TileProvider

from dawacotools.colors import boorlegenda_dawaco, tno_colors
from dawacotools.io import (
    df2gdf,
    get_daw_accesstowell,
    get_daw_boring,
    get_daw_filters,
    get_daw_meteo_from_loc,
    get_daw_triwaco,
    get_daw_ts_stijghgt,
    get_nlmod_vertical_profile,
    get_regis_ds,
)

# locale.setlocale(locale.LC_ALL, "nl_NL")
BORING_COMPONENT_WIDTHS = {
    1: [0, 1],
    2: [0, 0.75, 1],
    3: [0, 0.5, 0.75, 1],
    4: [0, 0.4, 0.6, 0.8, 1],
}
MIN_GWS_OBSERVATIONS_FOR_MAP = 10
GWS_PICK_RADIUS = 5


def label_lines_left(
    ax: Axes, *, x_position: float = 0.02, min_label_spacing: float = 12, fontsize: float | str = "x-small"
) -> list[Text]:
    """Label visible lines where they cross a position near the left edge.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axes containing the lines to label.
    x_position : float, default 0.02
        Horizontal position as a fraction of the axes width.
    min_label_spacing : float, default 12
        Minimum vertical spacing in display pixels, reduced if the labels
        cannot all fit at that spacing.
    fontsize : float or str, default "x-small"
        Font size passed to :meth:`matplotlib.axes.Axes.text`.

    Returns
    -------
    list of matplotlib.text.Text
        Labels placed for the current axes limits, ordered from bottom to top.
    """
    x_pixel = ax.transAxes.transform((x_position, 0))[0]
    bottom, top = ax.bbox.ymin, ax.bbox.ymax
    labels = []
    for line in ax.lines:
        label = line.get_label()
        if (
            not line.get_visible()
            or not isinstance(label, str)
            or not label
            or label.startswith("_")
            or line.get_linestyle() == "None"
        ):
            continue

        points = line.get_transform().transform(line.get_path().vertices)
        start, end = points[:-1], points[1:]
        crosses = (np.minimum(start[:, 0], end[:, 0]) <= x_pixel) & (x_pixel <= np.maximum(start[:, 0], end[:, 0]))
        for i in np.flatnonzero(crosses & (start[:, 0] != end[:, 0])):
            x0, y0 = start[i]
            x1, y1 = end[i]
            if not np.isfinite([x0, y0, x1, y1]).all():
                continue
            y_pixel = y0 + (x_pixel - x0) * (y1 - y0) / (x1 - x0)
            if bottom <= y_pixel <= top:
                labels.append((y_pixel, label, line.get_color()))
                break

    if not labels:
        return []

    labels.sort(key=itemgetter(0))
    positions = [y for y, _, _ in labels]
    if len(positions) > 1:
        spacing = min(min_label_spacing, (top - bottom) / (len(positions) - 1))
        for i in range(1, len(positions)):
            positions[i] = max(positions[i], positions[i - 1] + spacing)
        positions[-1] = min(positions[-1], top)
        for i in range(len(positions) - 2, -1, -1):
            positions[i] = min(positions[i], positions[i + 1] - spacing)

    transform = ax.get_yaxis_transform()
    inverse = transform.inverted()
    return [
        ax.text(
            x_position,
            inverse.transform((x_pixel, y_pixel))[1],
            label,
            color=color,
            fontsize=fontsize,
            ha="left",
            va="center",
            clip_on=True,
            transform=transform,
            path_effects=[patheffects.withStroke(linewidth=3, foreground=ax.get_facecolor())],
        )
        for (_, label, color), y_pixel in zip(labels, positions, strict=True)
    ]


def _connect_gws_picker(ax, wells_by_line):
    if not wells_by_line:
        return

    textbox = ax.text(
        0.99,
        0.98,
        "Klik op een grondwaterstand",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize="x-small",
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "edgecolor": "0.5", "alpha": 0.9},
        zorder=10,
    )
    (marker,) = ax.plot([], [], "o", markerfacecolor="white", visible=False, label="_selected_gws_point", zorder=11)
    canvas = ax.figure.canvas
    last_mouse = None
    best_distance = np.inf

    def on_pick(event):
        nonlocal last_mouse, best_distance
        line = event.artist
        if line not in wells_by_line:
            return

        candidates = np.asarray(event.ind, dtype=np.intp)
        points = line.get_xydata()
        candidates = candidates[np.isfinite(points[candidates]).all(axis=1)]
        if not candidates.size:
            return

        mouse = event.mouseevent
        display = line.get_transform().transform(points[candidates])
        distances = np.hypot(display[:, 0] - mouse.x, display[:, 1] - mouse.y)
        nearest = np.argmin(distances)
        if last_mouse is not None and mouse is last_mouse() and distances[nearest] >= best_distance:
            return

        i = candidates[nearest]
        original_date = line.get_xdata()[i]
        timestamp = original_date.start_time if isinstance(original_date, pd.Period) else pd.Timestamp(original_date)
        if not isinstance(timestamp, pd.Timestamp):
            return

        last_mouse, best_distance = ref(mouse), distances[nearest]
        date_text = timestamp.strftime("%Y-%m-%d" if timestamp == timestamp.normalize() else "%Y-%m-%d %H:%M")
        mpcode, filtnr = wells_by_line[line]
        x, value = points[i]
        marker.set_data([x], [value])
        marker.set_markeredgecolor(line.get_color())
        marker.set_visible(True)
        textbox.set_text(f"MpCode: {mpcode}\nFilternr: {filtnr}\nDatum: {date_text}\nWaarde: {value:.3f} mNAP")
        canvas.draw_idle()

    canvas.mpl_connect("pick_event", on_pick)


def plot_daw_triwaco(df, ax, zlim=-60):
    """Plot DAWACO Triwaco layer information on an axis."""
    if len(df) == 0:
        return

    d = df.copy()
    if isinstance(zlim, tuple | list):
        zmin, zmax = zlim
    else:
        zmin = float(zlim)
        zmax = float(d["Maaiveld"].iloc[0])

    d["okp_nap"] = d["okp_nap"].fillna(-999.0)

    ax.xaxis.set_visible(False)
    patches_lay = []

    for _, lay in d.iterrows():
        top = lay.bkp_nap
        bottom = lay.okp_nap

        if top < zmin:
            continue

        c = (0, 146 / 255, 0) if lay.Type_pak == "S" else [i / 255 for i in (243, 225, 6)]

        patches_lay.append(
            Polygon(
                [
                    (0, float(bottom)),
                    (1, float(bottom)),
                    (1, float(top)),
                    (0, float(top)),
                ],
                facecolor=c,
            )
        )
        textstr = lay.Type_pak + " " + str(lay.Num_pak)
        ax.text(
            0.5,
            (top + max(bottom, zmin)) / 2,
            textstr,
            fontsize=6,
            verticalalignment="center",
            ha="center",
        )

    if patches_lay:
        ax.add_collection(PatchCollection(patches_lay, match_original=True, edgecolors="none"))
    ax.set_ylim((zmin, zmax))
    ax.set_title("Triwaco")


def plot_daw_boring(dfi, ax):
    """Plot DAWACO boring lithology information on an axis."""
    if len(dfi) == 0:
        return

    if "Maaiveld" not in dfi:
        msg = "Obtain dfi with get_daw_boring using join_with_mps=True"
        raise ValueError(msg)

    legend_handles = []
    legend_names = []

    for _ili, li in dfi.iterrows():
        top = li["Maaiveld"] - li["Van"]  # m+NAP
        bottom = li["Maaiveld"] - li["Tot"]  # m+NAP
        ncomp = len(li.Nencode)

        if li.Nencode == "NBE":
            # Niet benoemd
            ph = ax.add_patch(Polygon([(0, bottom), (1, bottom), (1, top), (0, top)], facecolor="purple"))
            legend_handles.append(ph)
            legend_names.append("Niet bepaald")
            continue

        if ncomp % 2:
            # 'Boorcode ontbreekt grof/fijn indicatie'
            ph = ax.add_patch(Polygon([(0, bottom), (1, bottom), (1, top), (0, top)], facecolor="red"))
            legend_handles.append(ph)
            legend_names.append("Niet verwerkt")
            continue

        breedten = BORING_COMPONENT_WIDTHS.get(ncomp // 2)
        if breedten is None:
            ph = ax.add_patch(Polygon([(0, bottom), (1, bottom), (1, top), (0, top)], facecolor="red"))
            legend_handles.append(ph)
            legend_names.append("Niet verwerkt")
            continue

        for code, b1, b2 in zip(
            [li.Nencode[i : i + 2] for i in range(0, ncomp, 2)],
            breedten[:-1],
            breedten[1:],
            strict=True,
        ):
            try:
                bdi = boorlegenda_dawaco[code[0]]

                igroffijn = bdi["idefault"] if code[1] == "-" else int(code[1])

                if igroffijn in bdi["hatch"]:
                    hatch = bdi["hatch"][igroffijn]
                else:
                    igroffijn_approx = min(bdi["hatch"], key=lambda x: abs(x - igroffijn))
                    hatch = bdi["hatch"][igroffijn_approx]

                if igroffijn in bdi["lw"]:
                    lw = bdi["lw"][igroffijn]
                else:
                    igroffijn_approx = min(bdi["lw"], key=lambda x: abs(x - igroffijn))
                    lw = bdi["lw"][igroffijn_approx]

                if igroffijn in bdi["fc"]:
                    fc = [i / 255 for i in bdi["fc"][igroffijn]]
                else:
                    igroffijn_approx = min(bdi["fc"], key=lambda x: abs(x - igroffijn))
                    fc = [i / 255 for i in bdi["fc"][igroffijn_approx]]

                with plt.rc_context({"hatch.linewidth": lw**3}):
                    ph = ax.add_patch(
                        Polygon(
                            [(b1, bottom), (b2, bottom), (b2, top), (b1, top)],
                            fill=True,
                            fc=fc,
                            hatch=hatch,
                            linewidth=0.0001,
                        )
                    )
                    legend_handles.append(ph)
                    legend_names.append(code)

            except KeyError:
                ph = ax.add_patch(Polygon([(0, bottom), (1, bottom), (1, top), (0, top)], facecolor="red"))
                legend_handles.append(ph)
                legend_names.append("Niet verwerkt")
                continue

    ax.xaxis.set_visible(False)
    ax.set_ylim([bottom, li["Maaiveld"]])
    ax.set_ylabel("mNAP")
    legend_names_uniq, uniq_arg = np.unique(legend_names, return_index=True)
    ax.legend([legend_handles[i] for i in uniq_arg], legend_names_uniq, loc="lower left")
    ax.set_title(f"Boring {dfi.index[0]}; mv={li['Maaiveld']:.2f}mNAP")


def plot_nlmod_k(xcoord, ycoord, fp_model_ds, ax, zlim=None):
    """Plot horizontal and vertical hydraulic conductivity from an nlmod dataset."""
    model_ds = xr.open_dataset(fp_model_ds)

    iicell2d_nearest = np.argmin((model_ds.x.values - xcoord) ** 2 + (model_ds.y.values - ycoord) ** 2)
    idomain_nearest = model_ds.idomain.isel(icell2d=iicell2d_nearest).values

    kh_nearest = model_ds.kh.isel(icell2d=iicell2d_nearest).values
    kh_nearest[idomain_nearest == 0] = 0.0
    kh_nearest[idomain_nearest < 0] = np.nan
    kv_nearest = model_ds.kv.isel(icell2d=iicell2d_nearest).values
    kv_nearest[idomain_nearest == 0] = 0.0
    kv_nearest[idomain_nearest < 0] = np.nan

    top_nearest = model_ds.top.isel(icell2d=iicell2d_nearest).values
    botm_nearest = model_ds.botm.isel(icell2d=iicell2d_nearest).values
    tops = np.concatenate(([top_nearest], botm_nearest[:-1]))[~np.isnan(kh_nearest)]
    botms = botm_nearest[~np.isnan(kh_nearest)]

    y_k = np.array([item for sublist in zip(tops, botms, strict=True) for item in sublist])
    x_kh = np.repeat(kh_nearest[~np.isnan(kh_nearest)], 2)
    x_kv = np.repeat(kv_nearest[~np.isnan(kv_nearest)], 2)

    labels = model_ds.layer[~np.isnan(kh_nearest)]
    x_label = (x_kh[::2] + x_kv[1::2]) / 2
    y_label = (y_k[::2] + y_k[1::2]) / 2

    for li, xi, yi in zip(labels, x_label, y_label, strict=True):
        ax.annotate(
            li.item(),
            (xi, yi),
            ha="center",
            va="center",
            textcoords="offset points",
            xytext=(0, 0),
            size=8,
        )

    ax.plot(x_kh, y_k, c="C0", ls="-")
    ax.set_xlabel("Kh (m/dag; blauw)")
    ax.set_ylabel("mNAP")
    ax2 = ax.twiny()
    ax2.plot(x_kv, y_k, c="C1", ls="-.")
    ax2.set_xlabel("Kv (m/dag; oranje)")

    if zlim is not None:
        ax.set_ylim(zlim)


def plot_daw_filters(filters, ax, linewidth_buis=5, linewidth_filter=10):
    """Plot DAWACO filter screen positions on an axis."""
    xlim = ax.get_xlim()

    dx = 1 / (len(filters) + 1) * (xlim[1] - xlim[0])

    for irow, (_index, row) in enumerate(filters.iterrows()):
        x = (irow + 1) * dx + xlim[0]

        ax.plot(
            [x, x],
            [row.Maaiveld, row.Refpunt - row.Ok_filt],
            c="k",
            linewidth=linewidth_buis,
        )
        gws = get_daw_ts_stijghgt(mpcode=row.MpCode, filternr=row.Filtnr)
        ax.plot(
            [x, x],
            [gws.max(), gws.min()],
            c="lightblue",
            linewidth=linewidth_buis / 2,
        )
        ax.plot(
            [x, x],
            [gws.min(), row.Refpunt - row.Bk_filt],
            c="lightblue",
            linewidth=linewidth_buis / 5,
        )
        ax.plot(
            [x, x],
            [row.Refpunt - row.Ok_filt, row.Refpunt - row.Bk_filt],
            c="C" + str(irow),
            linewidth=linewidth_filter,
        )

        ax.annotate(
            f"F{row.Filtnr:.0f}",
            (x, row.Refpunt - (row.Bk_filt + row.Ok_filt) / 2),
            ha="center",
            va="center",
            textcoords="offset points",
            xytext=(0, 0),
            size=8,
        )


def plot_daw_mp_map(
    mpcode=None,
    mps=None,
    ax=None,
    *,
    soort=None,
    annotate_mpcode=True,
    marker=None,
    color="k",
    text_dict=None,
    map_type="satelite",
    **kwargs,
):
    """Plot a DAWACO monitoring point map with optional labels and basemap."""
    if ax is None:
        _, ax = plt.subplots()
    if mps is None:
        msg = "Provide monitoring point metadata with mps"
        raise ValueError(msg)
    if mpcode is None:
        msg = "Provide mpcode"
        raise ValueError(msg)

    xlim = ax.get_xlim()
    ylim = ax.get_ylim()

    if map_type == "satelite":
        source = TileProvider(
            name="luchtfotorgb",
            url="https://service.pdok.nl/hwh/luchtfotorgb/wmts/v1_0/Actueel_ortho25/EPSG:3857/{z}/{x}/{y}.jpeg",
            attribution="(C) PWN",
            crs="EPSG:3857",
        )
        ctx.add_basemap(ax=ax, crs="EPSG:28992", source=source, zoom=18)

    elif map_type == "satelite_detail":
        source = TileProvider(
            name="luchtfotorgb",
            url="https://service.pdok.nl/hwh/luchtfotorgb/wmts/v1_0/Actueel_orthoHR/EPSG:3857/{z}/{x}/{y}.jpeg",
            attribution="(C) PWN",
            crs="EPSG:3857",
        )
        ctx.add_basemap(ax=ax, crs="EPSG:28992", source=source, zoom=18)

    else:
        provider_group = "nlmaps"
        provider_name = "standaard"
        source = getattr(getattr(ctx.providers, provider_group), provider_name)
        ctx.add_basemap(ax=ax, crs="EPSG:28992", source=source, zoom=18)

    ax.set_xlim(xlim)
    ax.set_ylim(ylim)

    mpcenter = mps.loc[mpcode]
    x, y, _mv = mpcenter[["Xcoor", "Ycoor", "Maaiveld"]]
    ax.scatter(x, y, s=12, c="red", marker="*", zorder=99, label=mpcode)

    mps = mps[mps.Soort == soort] if soort is not None else mps

    xmin, xmax = ax.get_xlim()
    ymin, ymax = ax.get_ylim()
    mps = mps.cx[xmin:xmax, ymin:ymax]

    if marker is None:
        marker = {
            "Waarnemingspunt": "o",
            "Pompput": "X",
            "Opp.water meetpunt": "^",
            "Monsterpunt": "s",
            "Point of interest": "d",
            "4": "d",
            "Infiltratieput": "+",
        }

    for soort_iter in mps.Soort.unique():
        m = marker.get(soort_iter, "o")
        ax = mps[mps.Soort == soort_iter].plot(marker=m, ax=ax, color=color, label=soort_iter, **kwargs)

    if annotate_mpcode:
        for mpcode_iter, x, y in zip(mps.index, mps.geometry.x, mps.geometry.y, strict=True):
            mp_label = mpcode_iter[4:]

            if text_dict is not None and mpcode_iter in text_dict:
                mp_label += text_dict[mpcode_iter]

            ax.annotate(
                mp_label,
                (x, y),
                ha="center",
                va="bottom",
                textcoords="offset points",
                xytext=(0, 2),
                size=6,
            )
    ax.legend(fontsize=6)

    return ax


def plot_daw_map_gws(filters, vkey="val", vmin=-1.0, vmax=1.0, ax=None, colormap="viridis"):
    """Plot median groundwater levels for filters on a map."""
    if ax is None:
        _, ax = plt.subplots()

    filter_positions = []
    gwsmeds = []
    for position, (_index, filter_row) in enumerate(filters.iterrows()):
        gws = get_daw_ts_stijghgt(mpcode=filter_row.MpCode, filternr=filter_row.Filtnr)["2017-01-01":]
        if gws.size > MIN_GWS_OBSERVATIONS_FOR_MAP:
            filter_positions.append(position)
            gwsmeds.append(gws.median())

    filtmeds = filters.iloc[filter_positions].copy()
    value_column = "gwsmed" if vkey == "val" else vkey
    filtmeds[value_column] = gwsmeds
    h = filtmeds.plot.scatter(x="Xcoor", y="Ycoor", c=value_column, colormap=colormap, vmin=vmin, vmax=vmax, ax=ax)
    return filtmeds, h


def plot_nlmod_vertical_profile(model_ds, ax, x, y, label, *, mark_inactive=True, **line_plot_kwargs):
    """Plot a vertical profile for a variable in an nlmod dataset."""
    data = get_nlmod_vertical_profile(model_ds, x, y, label, active_only=True)
    yplot = data[:2].T.reshape(-1)
    xplot = data[2].repeat(2)
    ax.plot(xplot, yplot, label=label, **line_plot_kwargs)
    ax.set_xlim((-xplot.max() / 50, xplot.max() * 1.02))

    # mark inactive
    if mark_inactive:
        data = get_nlmod_vertical_profile(model_ds, x, y, label, active_only=False)
        icid = np.argmin((model_ds.x.values - x) ** 2 + (model_ds.y.values - y) ** 2)
        ilay_inactive = model_ds.idomain.isel(cid=icid).values < 1

        for top, bot in data[:2, ilay_inactive].T:
            ax.axhspan(bot, top, color=(1, 0.5, 0.5, 1), linewidth=0)


def plot_regis_lay(rds_x, rds_y, ax, zlim=-60):
    """Plot REGIS layer names as a vertical column."""
    keys = ["layer", "bottom", "top"]
    dsi_r2 = get_regis_ds(rds_x, rds_y, keys=keys)

    ax.xaxis.set_visible(False)
    patches_lay = []

    # iterate over the layers
    for ilayer, name_bytes in enumerate(dsi_r2.layer.data):
        ri = dsi_r2.isel(layer=ilayer)

        if ri.top < zlim:
            continue

        name = name_bytes.decode("utf-8")

        c = [i / 255 for i in tno_colors[name]] if name in tno_colors else (0.5, 0.5, 0.5)

        patches_lay.append(
            Polygon(
                [
                    (0, float(ri.bottom)),
                    (1, float(ri.bottom)),
                    (1, float(ri.top)),
                    (0, float(ri.top)),
                ],
                facecolor=c,
                label=name,
            )
        )

    ax.add_collection(PatchCollection(patches_lay, match_original=True, edgecolors="none"))
    ax.set_ylim((zlim, float(dsi_r2.top.max())))
    ax.legend(handles=patches_lay, loc="lower left")
    ax.set_title("REGIS v2.2")


def plot_daw_mp(mpcode, fp_model_ds=None, dy_map=50.0, map_type="satelite"):
    """Plot a DAWACO monitoring point overview figure."""
    filters = get_daw_filters(mpcode)
    if filters.size == 0:
        msg = f"Geen filters voor mpcode: {mpcode}"
        raise ValueError(msg)
    x, y, mv = filters.iloc[0][["Xcoor", "Ycoor", "Maaiveld"]]

    fig = plt.figure(figsize=(30, 20))
    grid = plt.GridSpec(
        3,
        3,
        hspace=0.1,
        wspace=0.1,
        width_ratios=[10, 1, 1],
        height_ratios=[1, 1, 1],
        left=0.05,
        right=0.95,
        top=0.95,
        bottom=0.05,
    )

    ax_ts_gws = fig.add_subplot(grid[1, 0], xticklabels=[])
    ax_ts_meteo = fig.add_subplot(grid[2, 0])

    ax_bor = plt.subplot(grid[1:3, 1], xticklabels=[])
    ax_triw = plt.subplot(grid[1:3, 2], xticklabels=[])

    ax_map = fig.add_subplot(grid[0, :])

    bbox = ax_map.get_window_extent().transformed(fig.dpi_scale_trans.inverted())
    aspect = bbox.width / bbox.height
    extent_map = (
        float(x - dy_map * aspect),
        float(x + dy_map * aspect),
        float(y - dy_map),
        float(y + dy_map),
    )
    ax_map.set_xlim((extent_map[0], extent_map[1]))
    ax_map.set_ylim((extent_map[2], extent_map[3]))

    # plot soils columns
    df_bor = get_daw_boring(mpcode=mpcode, join_with_mps=True)
    z_top = mv + 0.5
    if df_bor.size > 0:
        z_botm = min(mv - df_bor.Tot.max(), mv - filters.Ok_filt.max()) - 0.5
        plot_daw_boring(df_bor, ax_bor)
    else:
        z_botm = mv - filters.Ok_filt.max() - 0.5

    ax_bor.set_ylim((z_botm, z_top))

    if fp_model_ds is None:
        df_triw = get_daw_triwaco(mpcode=mpcode)

        if df_triw.size != 0:
            plot_daw_triwaco(df_triw, ax_triw, zlim=(z_botm, z_top))
        else:
            plot_regis_lay(x, y, ax_triw, zlim=z_botm)

    else:
        plot_nlmod_k(x, y, fp_model_ds, ax_triw, zlim=(z_botm, z_top))

    plot_daw_filters(filters, ax_bor)
    plot_daw_filters(filters, ax_triw)

    ax_bor.set_ylim((z_botm, z_top))
    ax_triw.set_ylim((z_botm, z_top))

    # plot map
    # mps_map = get_daw_mps().cx[extent_map[0]:extent_map[1], extent_map[2]:extent_map[3]] Bevat vervallen!
    filters_map = get_daw_filters().cx[extent_map[0] : extent_map[1], extent_map[2] : extent_map[3]]
    mps_map = filters_map.drop_duplicates("MpCode").set_index("MpCode", drop=False)
    mps_map = df2gdf(mps_map)
    plot_daw_mp_map(
        mpcode=mpcode,
        mps=mps_map,
        ax=ax_map,
        soort=None,
        annotate_mpcode=True,
        marker=None,
        color="k",
        text_dict=None,
        map_type=map_type,
    )

    # plot gws ts

    distances = mps_map.distance(filters.iloc[0].geometry)
    has_gws = mps_map["StygMeting"].notna() if "StygMeting" in mps_map else np.full(len(mps_map), True)
    nearby_mpcodes = distances[has_gws].sort_values().head(4).index
    filters_near = filters_map[filters_map["MpCode"].isin(nearby_mpcodes)]
    wells_by_line = {}

    for _index, f in filters_near.iterrows():
        mpc = f.MpCode
        distance = distances.loc[mpc]
        label = f"{mpc}-F{f.Filtnr!s}" if distance == 0.0 else f"{mpc}-F{f.Filtnr!s} r={distance:.0f}m"

        gws = get_daw_ts_stijghgt(mpcode=mpc, filternr=f.Filtnr)
        gws.plot(ax=ax_ts_gws, label=label, linewidth=0.7, x_compat=True)
        if gws.notna().any():
            line = ax_ts_gws.lines[-1]
            line.set_picker(GWS_PICK_RADIUS)
            wells_by_line[line] = (mpc, f.Filtnr)

    events = get_daw_accesstowell(mpcode=mpcode, partial_match_mpcode=False).dropna(subset=["Datum"])
    groups = events.groupby("Type")
    for i, (event_type, group) in enumerate(groups):
        ax_ts_gws.vlines(
            group["Datum"],
            i / groups.ngroups,
            (i + 1) / groups.ngroups,
            transform=ax_ts_gws.get_xaxis_transform(),
            color=f"C{i}",
            linewidth=0.8,
            label=f"Puttoegang: {event_type}",
        )

    ax_ts_gws.legend(fontsize="x-small")
    ax_ts_gws.set_ylabel("Grondwaterstand (mNAP)")

    # plot meteo
    tmin, tmax = ax_ts_gws.get_xlim()
    plot_knmi_meteo(ax_ts_meteo, x, y, tmin=tmin, tmax=tmax)

    # Place labels inside Matplotlib's default margins for irregular time series.
    label_lines_left(ax_ts_gws, x_position=0.06)
    _connect_gws_picker(ax_ts_gws, wells_by_line)
    return fig


def plot_knmi_meteo(ax_ts_meteo, x, y, tmin=None, tmax=None):
    """Plot nearest precipitation and evaporation time series for the visible range."""
    if tmin is None or tmax is None:
        msg = "Provide tmin and tmax"
        raise ValueError(msg)

    tmin_range, tmax_range = dates.num2date(tmin), dates.num2date(tmax)
    tmin_range, tmax_range = (
        tmin_range.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None),
        tmax_range.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None),
    )
    precipitation = get_daw_meteo_from_loc(x=x, y=y, mettype="Neerslag", start_date=tmin_range, end_date=tmax_range)[0]
    evaporation = get_daw_meteo_from_loc(x=x, y=y, mettype="Verdamping", start_date=tmin_range, end_date=tmax_range)[0]
    precipitation.plot(ax=ax_ts_meteo)
    evaporation.plot(ax=ax_ts_meteo)
    ax_ts_meteo.legend(fontsize=6)
    ax_ts_meteo.set_xlim((tmin, tmax))


def plot_regis_kh(rds_x, rds_y, ax, zlim=-60):
    """Plot REGIS horizontal hydraulic conductivity ranges."""
    keys = ["kh", "sdh", "bottom", "top"]
    dsi_r2 = get_regis_ds(rds_x, rds_y, keys=keys)

    patches_kh = []
    lines_kh = []

    # iterate over the layers
    for ilayer, name_bytes in enumerate(dsi_r2.layer.data):
        ri = dsi_r2.isel(layer=ilayer)

        if ri.top < zlim:
            continue

        name = name_bytes.decode("utf-8")
        c = [i / 255 for i in tno_colors[name]]

        # Kh
        patches_kh.append(
            Polygon(
                [
                    (float(ri.kh - ri.sdh), float(ri.bottom)),
                    (float(ri.kh + ri.sdh), float(ri.bottom)),
                    (float(ri.kh + ri.sdh), float(ri.top)),
                    (float(ri.kh - ri.sdh), float(ri.top)),
                ],
                facecolor=c,
                label=name,
            )
        )
        lines_kh.append(([float(ri.kh), float(ri.top)], [float(ri.kh), float(ri.bottom)]))

    ax.add_collection(PatchCollection(patches_kh, match_original=True, edgecolors="none"))
    ax.add_collection(LineCollection(lines_kh, color="black", linewidth=0.8))
    ax.set_xlim((0.1, float(dsi_r2.kh.max()) + float(dsi_r2.sdh.max())))
    ax.set_title("REGIS Kh (m/d)")


def plot_regis_kv(rds_x, rds_y, ax, zlim=-60):
    """Plot REGIS vertical hydraulic conductivity ranges."""
    keys = ["kv", "sdv", "bottom", "top"]
    dsi_r2 = get_regis_ds(rds_x, rds_y, keys=keys)

    patches_kv = []
    lines_kv = []

    # iterate over the layers
    for ilayer, name_bytes in enumerate(dsi_r2.layer.data):
        ri = dsi_r2.isel(layer=ilayer)

        if ri.top < zlim:
            continue

        name = name_bytes.decode("utf-8")
        c = [i / 255 for i in tno_colors[name]]

        # Kv
        patches_kv.append(
            Polygon(
                [
                    (float(ri.kv - ri.sdv), float(ri.bottom)),
                    (float(ri.kv + ri.sdv), float(ri.bottom)),
                    (float(ri.kv + ri.sdv), float(ri.top)),
                    (float(ri.kv - ri.sdv), float(ri.top)),
                ],
                facecolor=c,
                label=name,
            )
        )
        lines_kv.append(([float(ri.kv), float(ri.top)], [float(ri.kv), float(ri.bottom)]))

    ax.add_collection(PatchCollection(patches_kv, match_original=True, edgecolors="none"))
    ax.add_collection(LineCollection(lines_kv, color="black", linewidth=0.8))
    ax.set_xlim((0.001, float(dsi_r2.kv.max()) + float(dsi_r2.sdv.max())))
    ax.set_title("REGIS Kv (m/d)")
