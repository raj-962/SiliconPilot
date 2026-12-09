"""Plotly figures for the dashboard. Pure functions: a DataFrame and a token dict in, a Figure out."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

FONT = "Instrument Sans, Segoe UI, Helvetica, Arial, sans-serif"


def _base(fig: go.Figure, t: dict, height: int = 380) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=44, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=14, color=t["ink"]),
        hoverlabel=dict(font_family=FONT, bgcolor=t["card"], bordercolor=t["line"], font_color=t["ink"]),
        legend=dict(orientation="h", y=1.14, x=0, font_size=13, font_color=t["muted"], tracegroupgap=4, traceorder="normal"),
    )
    fig.update_xaxes(gridcolor=t["line"], linecolor=t["line"], zeroline=False, title_font_color=t["muted"],
                     tickfont_color=t["muted"])
    fig.update_yaxes(gridcolor=t["line"], linecolor=t["line"], zeroline=False, title_font_color=t["muted"],
                     tickfont_color=t["muted"])
    return fig


def _done(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["completed"] == True].copy()  # noqa: E712


def feasibility_matrix(df: pd.DataFrame, t: dict) -> go.Figure:
    d = _done(df)
    d["col"] = d["utilization_target_pct"].map("{:g}%".format) + "  ·  " + d["aspect_ratio"].map("{:g}".format)
    d["met"] = d["timing_met"] == True  # noqa: E712
    cols = (d[["utilization_target_pct", "aspect_ratio", "col"]].drop_duplicates()
            .sort_values(["utilization_target_pct", "aspect_ratio"])["col"].tolist())
    clocks = sorted(d["clock_period_ns"].unique(), reverse=True)
    z, hover, anns = [], [], []
    for c in clocks:
        zr, hr = [], []
        for col in cols:
            m = d[(d["clock_period_ns"] == c) & (d["col"] == col)]
            if m.empty:
                zr.append(None); hr.append("")
                continue
            r = m.iloc[0]
            zr.append(1 if r["met"] else 0)
            hr.append(f"<b>{c:g} ns, {col.replace('  ·  ', ', aspect ')}</b><br>slack {r['setup_slack_ns']:+.2f} ns"
                      f"<br>reaches {r['fmax_mhz']:.0f} MHz<br>{r['power_total_mw']:.1f} mW, "
                      f"{r['die_area_mm2']:.4f} mm²")
            anns.append(dict(x=col, y=f"{c:g} ns", text=f"{r['setup_slack_ns']:+.2f}", showarrow=False,
                             font=dict(size=15, family=FONT, color=t["on_pass"] if r["met"] else t["on_miss"])))
        z.append(zr); hover.append(hr)
    fig = go.Figure(go.Heatmap(
        z=z, x=cols, y=[f"{c:g} ns" for c in clocks], customdata=hover, hovertemplate="%{customdata}<extra></extra>",
        xgap=6, ygap=6, showscale=False, hoverongaps=False, zmin=0, zmax=1,
        colorscale=[[0, t["miss_cell"]], [1, t["pass"]]]))
    fig.update_layout(annotations=anns)
    _base(fig, t, 70 + 64 * len(clocks))
    fig.update_layout(margin=dict(l=8, r=8, t=36, b=8))
    fig.update_xaxes(side="top", title=None, showgrid=False, tickfont=dict(size=14, color=t["ink"]))
    fig.update_yaxes(title=None, showgrid=False, autorange="reversed", tickfont=dict(size=14, color=t["ink"]))
    return fig


def pass_by_clock(df: pd.DataFrame, t: dict) -> go.Figure:
    d = _done(df)
    d["met"] = d["timing_met"] == True  # noqa: E712
    g = d.groupby("clock_period_ns")["met"].agg(["sum", "count"]).sort_index(ascending=False)
    labels = [f"{c:g} ns" for c in g.index]
    fig = go.Figure()
    fig.add_trace(go.Bar(y=labels, x=g["sum"], name="Meets timing", orientation="h", marker_color=t["pass"],
                         text=g["sum"].astype(int), textposition="inside", insidetextanchor="middle",
                         textfont=dict(color=t["on_pass"], size=14), hovertemplate="%{y}: %{x} pass<extra></extra>"))
    fig.add_trace(go.Bar(y=labels, x=g["count"] - g["sum"], name="Misses timing", orientation="h",
                         marker_color=t["miss_cell"], text=(g["count"] - g["sum"]).astype(int),
                         textposition="inside", insidetextanchor="middle", textfont=dict(color=t["on_miss"], size=14),
                         hovertemplate="%{y}: %{x} miss<extra></extra>"))
    fig.update_traces(texttemplate="%{text}")
    _base(fig, t, 320)
    fig.update_layout(barmode="stack", bargap=0.35)
    fig.update_xaxes(title="Number of layouts", dtick=1, showgrid=False)
    fig.update_yaxes(title=None, autorange="reversed", showgrid=False, tickfont=dict(color=t["ink"], size=14))
    return fig


def speed_wall(df: pd.DataFrame, t: dict) -> go.Figure:
    d = _done(df)
    d["met"] = d["timing_met"] == True  # noqa: E712
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[100, 170], y=[100, 170], mode="lines", line=dict(color=t["muted"], dash="dot", width=1.5),
                             hoverinfo="skip", name="Asked = reached"))
    for met, name, colour in ((True, "Meets timing", t["pass"]), (False, "Misses timing", t["miss"])):
        s = d[d["met"] == met]
        fig.add_trace(go.Scatter(
            x=s["target_mhz"], y=s["fmax_mhz"], mode="markers", name=name,
            marker=dict(size=12, color=colour, opacity=0.85, line=dict(color=t["card"], width=1)),
            customdata=s["run"], hovertemplate="<b>%{customdata}</b><br>asked %{x:.0f} MHz<br>reached %{y:.1f} MHz"
                                                "<extra></extra>"))
    lo, hi = d["fmax_mhz"].min(), d["fmax_mhz"].max()
    fig.add_hrect(y0=lo, y1=hi, fillcolor=t["pass"], opacity=0.10, line_width=0)
    fig.add_annotation(x=150, y=lo - 7, text=f"Every layout lands here: {lo:.0f} to {hi:.0f} MHz",
                       showarrow=False, font=dict(size=13, color=t["muted"]))
    _base(fig, t, 400)
    fig.update_xaxes(title="Speed we asked for (MHz)", range=[90, 175])
    fig.update_yaxes(title="Speed the layout reaches (MHz)", range=[90, 175])
    return fig


def power_by_clock(df: pd.DataFrame, t: dict) -> go.Figure:
    d = _done(df)
    order = [f"{c:g} ns" for c in sorted(d["clock_period_ns"].unique(), reverse=True)]
    d["clk"] = d["clock_period_ns"].map("{:g} ns".format)
    means = d.groupby("clk")["power_total_mw"].mean().reindex(order)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d["clk"], y=d["power_total_mw"], mode="markers", name="Each layout",
                             marker=dict(size=10, color=t["miss"], opacity=0.8), customdata=d["run"],
                             hovertemplate="<b>%{customdata}</b><br>%{y:.2f} mW<extra></extra>"))
    fig.add_trace(go.Scatter(x=means.index, y=means.values, mode="markers+text", name="Average",
                             marker=dict(symbol="line-ew", size=40, line=dict(color=t["pass"], width=3)),
                             text=[f"{v:.1f}" for v in means.values], textposition="top center",
                             textfont=dict(color=t["ink"], size=14), hovertemplate="average %{y:.2f} mW<extra></extra>"))
    _base(fig, t, 400)
    fig.update_xaxes(title="Clock period", categoryorder="array", categoryarray=order)
    fig.update_yaxes(title="Power (mW, estimate)", range=[0, float(d["power_total_mw"].max()) * 1.18])
    return fig


def area_by_utilization(df: pd.DataFrame, t: dict) -> go.Figure:
    g = _done(df).groupby("utilization_target_pct")["die_area_mm2"].mean()
    fig = go.Figure(go.Bar(x=[f"{u:g}%" for u in g.index], y=g.values, marker_color=t["pass"], width=0.5,
                           text=[f"{v:.3f}" for v in g.values], textposition="outside", cliponaxis=False,
                           textfont=dict(color=t["ink"], size=14), hovertemplate="%{x}: %{y:.4f} mm²<extra></extra>"))
    _base(fig, t, 400)
    fig.update_xaxes(title="Core utilization (how tightly cells are packed)")
    fig.update_yaxes(title="Die area (mm²)", range=[0, float(g.max()) * 1.18])
    return fig


def pareto(df: pd.DataFrame, pareto_ids: set, feasible_ids: set, best_id: str | None, t: dict) -> go.Figure:
    d = _done(df)
    groups = (("Not feasible", ~d["exp_id"].isin(feasible_ids), t["miss"], 10),
              ("Feasible", d["exp_id"].isin(feasible_ids) & ~d["exp_id"].isin(pareto_ids), t["pass_soft"], 12),
              ("Pareto-optimal", d["exp_id"].isin(pareto_ids), t["pass"], 14))
    fig = go.Figure()
    for name, mask, colour, size in groups:
        s = d[mask]
        if s.empty:
            continue
        outline = t["pass"] if name == "Feasible" else t["card"]
        fig.add_trace(go.Scatter(x=s["die_area_mm2"], y=s["power_total_mw"], mode="markers", name=name,
                                 marker=dict(size=size, color=colour, opacity=0.95, line=dict(color=outline, width=1.5)),
                                 customdata=s["run"], hovertemplate="<b>%{customdata}</b><br>%{x:.4f} mm²<br>"
                                                                    "%{y:.2f} mW<extra></extra>"))
    b = d[d["exp_id"] == best_id]
    if not b.empty:
        fig.add_trace(go.Scatter(x=b["die_area_mm2"], y=b["power_total_mw"], mode="markers+text", name="Recommended",
                                 marker=dict(symbol="star", size=20, color=t["gold"], line=dict(color=t["ink"], width=1)),
                                 text=["Recommended"], textposition="top right", textfont=dict(size=13, color=t["ink"]),
                                 hoverinfo="skip"))
    _base(fig, t, 400)
    fig.update_xaxes(title="Die area (mm²), smaller is better")
    fig.update_yaxes(title="Power (mW), lower is better")
    return fig
