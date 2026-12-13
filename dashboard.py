"""Live network telemetry dashboard.

Run with:  streamlit run dashboard.py
"""
import sqlite3
import time
from collections import defaultdict

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from detector import EWMA, RollingZScore
from health import health_score, status

DB_PATH = "telemetry.db"
METRICS = {
    "latency_ms": "Ping latency (ms)",
    "tcp_ms": "TCP connect (ms)",
    "dns_ms": "DNS lookup (ms)",
    "loss_pct": "Packet loss (%)",
}
RANGES = {"15 min": 15 * 60, "1 hour": 3600, "6 hours": 6 * 3600, "24 hours": 86400, "All": None}
STATUS_COLOR = {"Healthy": "#22c55e", "Degraded": "#f59e0b", "Critical": "#ef4444"}
PALETTE = ["#22d3ee", "#a78bfa", "#f472b6", "#34d399", "#fbbf24", "#60a5fa"]

st.set_page_config(page_title="Network Telemetry Monitor", page_icon="📡", layout="wide")

st.markdown(
    """
<style>
.block-container {padding-top: 1.6rem;}
.card {background: linear-gradient(145deg, #131a2e, #0f1526); border: 1px solid #1f2a44;
       border-radius: 16px; padding: 18px 20px; box-shadow: 0 8px 24px rgba(0,0,0,.25);}
.card h4 {margin: 0 0 4px 0; color: #94a3b8; font-weight: 500; font-size: .9rem;}
.card .big {font-size: 2.1rem; font-weight: 700; line-height: 1.1;}
.card .sub {color: #94a3b8; font-size: .82rem; margin-top: 6px;}
.badge {display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .75rem;
        font-weight: 600; margin-left: 8px; vertical-align: middle;}
.pulse {display: inline-block; width: 10px; height: 10px; border-radius: 50%;
        background: #22c55e; margin-right: 8px; animation: pulse 1.6s infinite;}
@keyframes pulse {0% {box-shadow: 0 0 0 0 rgba(34,197,94,.7);}
                  70% {box-shadow: 0 0 0 12px rgba(34,197,94,0);}
                  100% {box-shadow: 0 0 0 0 rgba(34,197,94,0);}}
</style>
""",
    unsafe_allow_html=True,
)


# ---------- data ----------
@st.cache_data(ttl=10)
def load_probes():
    with sqlite3.connect(DB_PATH) as db:
        df = pd.read_sql("SELECT * FROM probes ORDER BY ts", db)
    df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(None)
    return df


@st.cache_data(ttl=10)
def detect(df):
    """Replay points through both detectors in time order; returns one row per point/metric."""
    z, e = defaultdict(RollingZScore), defaultdict(EWMA)
    rows = []
    for r in df.itertuples():
        for m in ("latency_ms", "tcp_ms", "dns_ms"):
            v = getattr(r, m)
            v = None if pd.isna(v) else float(v)
            z_hit, z_score = z[(r.host, m)].update(v)
            e_hit, _ = e[(r.host, m)].update(v)
            rows.append({"ts": r.ts, "time": r.time, "host": r.host, "metric": m, "value": v,
                         "zscore": z_hit, "ewma": e_hit, "z": z_score, "anomaly": z_hit or e_hit})
    return pd.DataFrame(rows)


def card(title, big, sub="", color="#e2e8f0", badge=None):
    b = ""
    if badge:
        c = STATUS_COLOR.get(badge, "#64748b")
        b = f'<span class="badge" style="background:{c}22;color:{c};border:1px solid {c}55">{badge}</span>'
    st.markdown(
        f'<div class="card"><h4>{title}{b}</h4><div class="big" style="color:{color}">{big}</div>'
        f'<div class="sub">{sub}</div></div>',
        unsafe_allow_html=True,
    )


def gauge(score, host):
    color = STATUS_COLOR[status(score)]
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=score,
        number={"suffix": "", "font": {"size": 34, "color": color}},
        title={"text": host, "font": {"size": 14, "color": "#94a3b8"}},
        gauge={"axis": {"range": [0, 100], "tickcolor": "#334155"},
               "bar": {"color": color, "thickness": 0.28},
               "bgcolor": "#0f1526", "borderwidth": 0,
               "steps": [{"range": [0, 60], "color": "#ef444422"},
                         {"range": [60, 85], "color": "#f59e0b22"},
                         {"range": [85, 100], "color": "#22c55e22"}]},
    ))
    fig.update_layout(height=190, margin=dict(l=20, r=20, t=40, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", font_color="#e2e8f0")
    return fig


def style(fig, height=380):
    fig.update_layout(
        height=height, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#cbd5e1", hovermode="x unified", legend_title_text="",
        margin=dict(l=10, r=10, t=30, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    fig.update_xaxes(gridcolor="#1e293b", showspikes=True, spikecolor="#475569", spikethickness=1)
    fig.update_yaxes(gridcolor="#1e293b")
    return fig


@st.dialog("Anomaly details")
def show_anomaly(row):
    st.markdown(f"**{row['host']}** · `{row['metric']}` at **{row['time']:%Y-%m-%d %H:%M:%S}**")
    st.metric("Value", "probe failed" if pd.isna(row["value"]) else f"{row['value']:.1f}")
    st.write(f"Flagged by z-score: **{row['zscore']}** · Flagged by EWMA: **{row['ewma']}**")
    st.caption("A failed probe (no reply) is always treated as an anomaly.")


# ---------- header ----------
left, right = st.columns([3, 2])
with left:
    st.markdown("## 📡 Network Telemetry Monitor")
    st.markdown('<span class="pulse"></span><span style="color:#94a3b8">Live · refreshes every 15 s</span>',
                unsafe_allow_html=True)
with right:
    range_label = st.segmented_control("Time range", list(RANGES), default="1 hour")

try:
    probes = load_probes()
except Exception:
    probes = pd.DataFrame()

if probes.empty:
    st.info("No data yet. Start the collector in another terminal with `python3 run.py`.")
    st.stop()

with st.sidebar:
    st.markdown("### Filters")
    hosts_all = sorted(probes["host"].unique())
    hosts = st.multiselect("Hosts", hosts_all, default=hosts_all)
    detector_choice = st.radio("Detector", ["Either", "z-score", "EWMA"], horizontal=True)
    st.divider()
    st.caption("Health score = 100 minus penalties for packet loss (≤50), "
               "anomaly rate (≤40) and jitter (≤10), over the selected range.")


@st.fragment(run_every=15)
def live_view():
    df = load_probes()
    det = detect(df)
    window = RANGES.get(range_label or "1 hour")
    if window:
        cutoff = time.time() - window
        df, det = df[df["ts"] >= cutoff], det[det["ts"] >= cutoff]
    df, det = df[df["host"].isin(hosts)], det[det["host"].isin(hosts)]
    flag_col = {"Either": "anomaly", "z-score": "zscore", "EWMA": "ewma"}[detector_choice]
    anoms = det[det[flag_col]]

    if df.empty:
        st.warning("No probes in this time range yet. Try a wider range.")
        return

    # ---- KPI cards ----
    hours = (df["ts"].max() - df["ts"].min()) / 3600
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        card("Probes", f"{len(df):,}", f"{hours:.1f} h of data · {df['host'].nunique()} hosts")
    with k2:
        card("Median latency", f"{df['latency_ms'].median():.1f} ms",
             f"p95 {df['latency_ms'].quantile(.95):.1f} ms", color="#22d3ee")
    with k3:
        card("Avg packet loss", f"{df['loss_pct'].mean():.2f}%", "across selected hosts",
             color="#ef4444" if df["loss_pct"].mean() > 1 else "#22c55e")
    with k4:
        card("Anomalies", f"{len(anoms):,}", f"detector: {detector_choice}",
             color="#f59e0b" if len(anoms) else "#22c55e")

    # ---- health gauges ----
    st.markdown("#### Host health")
    gcols = st.columns(max(1, len(hosts)))
    for col, h in zip(gcols, hosts):
        hd = df[df["host"] == h]
        hf = det[(det["host"] == h) & (det["metric"] == "latency_ms")][flag_col].tolist()
        s = health_score(hd["loss_pct"].tolist(), hd["latency_ms"].tolist(), hf)
        with col:
            st.plotly_chart(gauge(s, h), width="stretch", key=f"g_{h}")

    # ---- tabs ----
    t1, t2, t3 = st.tabs(["📈 Time series", "🔥 Latency heatmap", "🚨 Anomalies"])

    with t1:
        metric = st.pills("Metric", list(METRICS), default="latency_ms",
                          format_func=lambda m: METRICS[m], key="metric_pick") or "latency_ms"
        fig = px.line(df, x="time", y=metric, color="host", color_discrete_sequence=PALETTE,
                      labels={metric: METRICS[metric], "time": ""})
        fig.update_traces(line=dict(width=2))
        if metric != "loss_pct":
            a = anoms[anoms["metric"] == metric].dropna(subset=["value"])
            if not a.empty:
                fig.add_scatter(x=a["time"], y=a["value"], mode="markers", name="anomaly",
                                marker=dict(color="#ef4444", size=11, symbol="x",
                                            line=dict(width=1, color="#fff")),
                                hovertext=a["host"])
        fig.update_xaxes(rangeslider_visible=True)
        st.plotly_chart(style(fig, 440), width="stretch")

    with t2:
        hm = df.assign(hour=df["time"].dt.floor("h"))
        hm = hm.pivot_table(index="host", columns="hour", values="latency_ms", aggfunc="median")
        fig = px.imshow(hm, aspect="auto", color_continuous_scale="Turbo",
                        labels=dict(color="ms", x="", y=""))
        st.plotly_chart(style(fig, 320), width="stretch")
        st.caption("Median ping latency per host per hour. Bright bands show slow periods.")

    with t3:
        if anoms.empty:
            st.success("No anomalies in this range. 🎉")
        else:
            by = anoms.groupby(["host", "metric"]).size().reset_index(name="count")
            fig = px.bar(by, x="host", y="count", color="metric", barmode="group",
                         color_discrete_sequence=PALETTE)
            st.plotly_chart(style(fig, 280), width="stretch")
            table = anoms.sort_values("time", ascending=False)[
                ["time", "host", "metric", "value", "zscore", "ewma"]].reset_index(drop=True)
            st.caption("Click a row to see details.")
            event = st.dataframe(table, width="stretch", hide_index=True,
                                 on_select="rerun", selection_mode="single-row", key="anom_table")
            sel = event.selection.rows if event else []
            if sel:
                show_anomaly(table.iloc[sel[0]])


live_view()
