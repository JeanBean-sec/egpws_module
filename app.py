"""Streamlit dashboard for exploring Mode 1 alert behavior."""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from mode1 import parse_waypoints, simulate_flight


st.set_page_config(
    page_title="EGPWS / Mode 1 Lab",
    page_icon="✈",
    layout="wide",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Space+Grotesk:wght@400;500;600;700&display=swap');
    :root { --ink:#e7edf0; --muted:#829198; --line:#28363c; --panel:#10191d; --lime:#c7f36b; --amber:#ffb454; }
    html, body, [class*="css"] { font-family:'Space Grotesk',sans-serif; }
    .stApp { background: radial-gradient(ellipse at 82% 0%, #1a2c2d 0%, #0b1114 44%, #080d10 100%); color:var(--ink); }
    [data-testid="stHeader"] { background:transparent; }
    [data-testid="stSidebar"] { background:#0b1215; border-right:1px solid var(--line); }
    .hero { border-bottom:1px solid var(--line); padding:1rem 0 1.5rem; margin-bottom:1.4rem; }
    .eyebrow { color:var(--lime); font:500 .72rem 'DM Mono',monospace; letter-spacing:.18em; text-transform:uppercase; }
    .hero h1 { font-size:clamp(2rem,4vw,3.8rem); line-height:.98; letter-spacing:-.07em; margin:.55rem 0 .45rem; color:#f0f4ee; }
    .hero p { color:#9aa8aa; max-width:48rem; margin:0; }
    .readout { background:linear-gradient(145deg,#142126,#0e171b); border:1px solid var(--line); padding:1rem 1.15rem; min-height:100px; }
    .readout .label { color:var(--muted); font:500 .68rem 'DM Mono',monospace; letter-spacing:.12em; text-transform:uppercase; }
    .readout .value { color:var(--lime); font:500 1.8rem 'DM Mono',monospace; margin-top:.4rem; }
    .section-label { color:var(--lime); font:500 .7rem 'DM Mono',monospace; letter-spacing:.15em; text-transform:uppercase; margin:1.4rem 0 .5rem; }
    .note { color:#839297; font-size:.82rem; border-left:2px solid #536e57; padding:.25rem .7rem; }
    div[data-testid="stMetric"] { background:#111c20; border:1px solid var(--line); padding:.8rem 1rem; }
    div[data-testid="stMetricLabel"] { color:#91a0a4; }
    .stButton button { border:1px solid #526455; background:#17251c; color:var(--lime); border-radius:2px; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
      <div class="eyebrow">EGPWS / Simulation console 01</div>
      <h1>MODE 1<br>DESCENT MONITOR</h1>
      <p>Explore Sink Rate and Pull Up alert envelopes against a noisy, Kalman-filtered altitude and vertical-speed stream.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown('<div class="eyebrow">Scenario setup</div>', unsafe_allow_html=True)
    path_type = st.radio("Altitude path", ["Custom waypoints", "Random profile"])
    duration = st.slider("Simulation duration · seconds", 20, 120, 60, 5)
    delta = st.select_slider(
        "Time delta · seconds",
        options=[0.1, 0.2, 0.25, 0.5, 1.0, 2.0],
        value=0.5,
    )
    seed = st.number_input("Random seed", min_value=0, max_value=99999, value=7)
    st.markdown('<div class="section-label">Sensor model</div>', unsafe_allow_html=True)
    altitude_noise = st.slider("Altitude noise · ft", 2, 80, 18)
    rate_noise = st.slider("Vertical-speed noise · ft/min", 10, 300, 90, 5)

    if path_type == "Custom waypoints":
        default_waypoints = "0, 2500\n15, 1950\n28, 720\n42, 350\n60, 2400"
        waypoint_text = st.text_area(
            "Time, altitude AGL (one pair per line)",
            value=default_waypoints,
            height=135,
            help="Times must increase from 0 and extend through the full simulation.",
        )
    else:
        random_floor = st.number_input("Random altitude floor · ft AGL", 0, 2000, 100)
        random_ceiling = st.number_input("Random altitude ceiling · ft AGL", 500, 5000, 3000)
        if random_floor >= random_ceiling:
            st.error("Altitude floor must be lower than the ceiling.")
            st.stop()
        random_times = np.arange(0.0, duration + 12.0, 12.0)
        rng = np.random.default_rng(int(seed))
        random_altitudes = rng.uniform(random_floor, random_ceiling, len(random_times))
        random_altitudes[0] = min(random_ceiling, max(random_floor, 2200))
        waypoint_times = random_times.tolist()
        waypoint_altitudes = random_altitudes.tolist()

try:
    if path_type == "Custom waypoints":
        waypoint_times, waypoint_altitudes = parse_waypoints(waypoint_text)
        if waypoint_times[-1] < duration:
            raise ValueError("The final waypoint must be at or after the simulation duration.")
    stream = simulate_flight(
        duration_s=float(duration),
        delta_s=float(delta),
        waypoint_times_s=waypoint_times,
        waypoint_altitudes_ft=waypoint_altitudes,
        seed=int(seed),
        altitude_noise_ft=float(altitude_noise),
        rate_noise_fpm=float(rate_noise),
    )
except ValueError as error:
    st.error(str(error))
    st.stop()

active_sink = bool(np.any(stream["sink_rate"]))
active_pull = bool(np.any(stream["pull_up"]))
st.markdown('<div class="section-label">Live run summary · filtered state</div>', unsafe_allow_html=True)
summary = st.columns(4)
summary[0].metric("Peak AGL", "{:,.0f} ft".format(np.max(stream["altitude_filtered_ft"])))
summary[1].metric(
    "Maximum descent",
    "{:,.0f} ft/min".format(min(0.0, np.min(stream["descent_rate_filtered_fpm"]))),
)
summary[2].metric("Sink Rate", "TRIGGERED" if active_sink else "CLEAR")
summary[3].metric("Pull Up", "TRIGGERED" if active_pull else "CLEAR")

timeline = go.Figure()
timeline.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["altitude_measured_ft"],
    mode="markers", name="Altimeter / noisy",
    marker={"color": "#65777a", "size": 4, "opacity": 0.45},
))
timeline.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["altitude_true_ft"],
    mode="lines", name="Path / true",
    line={"color": "#5c7775", "width": 1.5, "dash": "dot"},
))
timeline.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["altitude_filtered_ft"],
    mode="lines", name="Kalman / filtered",
    line={"color": "#c7f36b", "width": 2.7},
))
timeline.update_layout(
    title="AGL altitude · feet",
    height=390,
    margin={"l": 8, "r": 18, "t": 48, "b": 10},
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(8,13,16,.55)",
    font={"family": "DM Mono, monospace", "color": "#aab7b7", "size": 11},
    legend={"orientation": "h", "y": 1.12, "x": 0},
    xaxis={"title": "Elapsed time · seconds", "gridcolor": "#233136", "zerolinecolor": "#34444a"},
    yaxis={"gridcolor": "#233136", "zerolinecolor": "#34444a", "rangemode": "tozero"},
    hovermode="x unified",
)
st.plotly_chart(timeline, width="stretch")

rates = go.Figure()
rates.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["descent_rate_measured_fpm"],
    mode="markers", name="Vertical speed / noisy",
    marker={"color": "#65777a", "size": 4, "opacity": 0.4},
))
rates.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["descent_rate_filtered_fpm"],
    mode="lines", name="Vertical speed / filtered",
    line={"color": "#e7edf0", "width": 2},
))
rates.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["sink_rate_threshold_fpm"],
    mode="lines", name="Sink Rate threshold",
    line={"color": "#ffb454", "width": 1.5, "dash": "dash"},
))
rates.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["pull_up_threshold_fpm"],
    mode="lines", name="Pull Up threshold",
    line={"color": "#ff7066", "width": 1.5, "dash": "dash"},
))
rates.add_hline(y=0, line_color="#536166", line_width=1)
rates.update_layout(
    title="Vertical speed · negative values are descent",
    height=370,
    margin={"l": 8, "r": 18, "t": 48, "b": 10},
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(8,13,16,.55)",
    font={"family": "DM Mono, monospace", "color": "#aab7b7", "size": 11},
    legend={"orientation": "h", "y": 1.12, "x": 0},
    xaxis={"title": "Elapsed time · seconds", "gridcolor": "#233136"},
    yaxis={"title": "ft/min", "gridcolor": "#233136"},
    hovermode="x unified",
)
st.plotly_chart(rates, width="stretch")

activation = go.Figure()
activation.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["sink_rate"].astype(int),
    mode="lines", name="Sink Rate",
    line={"color": "#ffb454", "width": 3, "shape": "hv"},
    fill="tozeroy", fillcolor="rgba(255,180,84,.13)",
))
activation.add_trace(go.Scatter(
    x=stream["time_s"], y=stream["pull_up"].astype(int) + 1.15,
    mode="lines", name="Pull Up",
    line={"color": "#ff7066", "width": 3, "shape": "hv"},
    fill="tozeroy", fillcolor="rgba(255,112,102,.13)",
))
activation.update_layout(
    title="Alert activation by time",
    height=210,
    margin={"l": 8, "r": 18, "t": 48, "b": 10},
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(8,13,16,.55)",
    font={"family": "DM Mono, monospace", "color": "#aab7b7", "size": 11},
    legend={"orientation": "h", "y": 1.25, "x": 0},
    xaxis={"title": "Elapsed time · seconds", "gridcolor": "#233136"},
    yaxis={
        "tickvals": [0.5, 1.65],
        "ticktext": ["SINK RATE", "PULL UP"],
        "range": [-0.1, 2.1],
        "showgrid": False,
    },
    hovermode="x unified",
)
st.plotly_chart(activation, width="stretch")

st.markdown(
    '<p class="note">Simulation only — this visualization reproduces the supplied Mode 1 equations; it is not certified avionics or a flight-safety instrument.</p>',
    unsafe_allow_html=True,
)
