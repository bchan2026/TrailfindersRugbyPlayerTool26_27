import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import os

from utils.data_loader import load_and_merge_players, load_descriptors, get_metrics_for_position


# ---------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------

LOWER_IS_BETTER = [
    "Penalty Conceded",
    "Scrum Offence",
    "Total Turnovers",
    "Handling Error",
    "Yellow Card",
    "Red Card",
    "Percent Unforced",
]

# ---------------------------------------------------------
# PAGE + THEME
# ---------------------------------------------------------

st.set_page_config(page_title="Trailfinders Player Comparison Tool", layout="wide")

st.markdown("""
<style>
html, body, [class*="css"] {
    font-family: 'Garamond', serif;
    font-weight: 600;
    color: #FAFAFA;
}
:root {
    --primary: #006400;
}
body { background-color: var(--bg-dark); }
.block-container { padding-top: 1.5rem; }
.neon-card {
    background: var(--bg-card);
    padding: 20px;
    border-radius: 12px;
    border: 1px solid rgba(255,255,255,0.15);
}
hr { border: 1px solid rgba(255,255,255,0.15); }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------
# HELPERS
# ---------------------------------------------------------

def strip_prefix(metric: str) -> str:
    return metric.split("__", 1)[1] if "__" in metric else metric

def is_percentage_metric(name: str) -> bool:
    if not name:
        return False
    n = name.lower()
    return ("percent" in n) or ("%" in n) or ("rate" in n)

def format_raw_value(metric: str, v):
    if pd.isna(v):
        return ""
    if is_percentage_metric(metric):
        try:
            v = float(v)
            if v < 1:
                v = v * 100
            return str(int(round(v)))
        except:
            return ""
    try:
        v = float(v)
        return str(int(v)) if v.is_integer() else f"{v:.1f}"
    except:
        return str(v)

# ---------------------------------------------------------
# LOAD DATA
# ---------------------------------------------------------

@st.cache_data
def get_data():
    players = load_and_merge_players("data")
    descriptors = load_descriptors("config/descriptors.yaml")
    return players, descriptors

players, descriptors = get_data()

universal_dict = descriptors.get("universal_metrics", {})
universal_metrics = [m for section, metrics in universal_dict.items() for m in metrics]

# ---------------------------------------------------------
# HEADER
# ---------------------------------------------------------

st.markdown("<h1 class='neon-title'>Trailfinders Player COMPARISON</h1>", unsafe_allow_html=True)
st.markdown("<hr>", unsafe_allow_html=True)

# ---------------------------------------------------------
# FILTERS
# ---------------------------------------------------------

with st.container():
    st.markdown("<div class='neon-card'>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)

    leagues = sorted(players["league"].dropna().unique())
    league_choice = c1.selectbox("League", ["All leagues"] + leagues)

    filtered = players.copy()
    if league_choice != "All leagues":
        filtered = filtered[filtered["league"] == league_choice]

    teams = sorted(filtered["team"].dropna().unique())
    team_choice = c2.selectbox("Team", ["All teams"] + teams)
    if team_choice != "All teams":
        filtered = filtered[filtered["team"] == team_choice]

    positions = sorted(filtered["position"].dropna().unique())
    pos_choice = c3.selectbox("Position", ["All positions"] + positions)
    if pos_choice != "All positions":
        filtered = filtered[filtered["position"] == pos_choice]

    st.markdown("</div>", unsafe_allow_html=True)

# ---------------------------------------------------------
# PLAYER SELECTION
# ---------------------------------------------------------

st.subheader("Select Players (2–6)")

if "compare_players" not in st.session_state:
    st.session_state.compare_players = ["None"] * 6

player_options = ["None"] + sorted(filtered["player"].dropna().unique())
cols = st.columns(6)
new_sel = []

for i in range(6):
    current = st.session_state.compare_players[i]
    opts = player_options if current in player_options else player_options + [current]
    new_val = cols[i].selectbox(
        f"Player {i+1}",
        opts,
        index=opts.index(current) if current in opts else 0,
        key=f"sel_{i}",
    )
    new_sel.append(new_val)

st.session_state.compare_players = new_sel
selected = [p for p in new_sel if p != "None"]

if len(selected) < 2:
    st.info("Select at least two players.")
    st.stop()

# ---------------------------------------------------------
# COLLAPSE MULTI‑COMPETITION PLAYERS
# ---------------------------------------------------------

df_sel_raw = players[players["player"].isin(selected)].copy()
group_key = "player_id" if "player_id" in df_sel_raw.columns else "player"

numeric_cols = df_sel_raw.select_dtypes(include="number").columns.tolist()
percentage_cols = [c for c in numeric_cols if ("%" in c) or ("percent" in c.lower()) or ("rate" in c.lower())]
sum_cols = [c for c in numeric_cols if c not in percentage_cols]

agg_dict = {}
for col in ["player", "team", "league", "league_id", "position"]:
    if col in df_sel_raw.columns:
        agg_dict[col] = "first"
for col in sum_cols: agg_dict[col] = "sum"
for col in percentage_cols: agg_dict[col] = "mean"

df_sel = df_sel_raw.groupby(group_key, as_index=False).agg(agg_dict)
df_sel = df_sel.set_index("player")

# ---------------------------------------------------------
# RADAR CHART (THEME‑ADAPTIVE + SAFE)
# ---------------------------------------------------------

st.subheader("Radar Chart")

def get_theme_colors():
    base = st.get_option("theme.base")  # "light" or "dark"

    if base == "dark":
        return {
            "bg": "#0E1117",
            "card": "#111318",
            "text": "#FFFFFF",
            "muted": "#A0A4B8",
            "grid": "#2A2D3A",
            "legend_bg": "#111318",
        }
    else:
        return {
            "bg": "#FFFFFF",
            "card": "#FFFFFF",
            "text": "#000000",
            "muted": "#444444",
            "grid": "#CCCCCC",
            "legend_bg": "#FFFFFF",
        }

ui = get_theme_colors()

# -------------------------------
# BUILD RADAR METRIC LIST
# -------------------------------
radar_metrics = list(universal_metrics)
for name in selected:
    if name not in df_sel.index:
        continue
    row = df_sel.loc[name]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]
    pos = row.get("position")
    pos_metrics = get_metrics_for_position(descriptors, pos)
    for m in pos_metrics:
        if m not in radar_metrics:
            radar_metrics.append(m)

labels = [strip_prefix(m) for m in radar_metrics]

# -------------------------------
# CALCULATE PERCENTILES
# -------------------------------
fig = go.Figure()

player_palette = [
    "#1E90FF", "#FFA500", "#32CD32",
    "#FF6347", "#8A2BE2", "#00CED1"
]

for idx, name in enumerate(selected):
    if name not in df_sel.index:
        continue

    row = df_sel.loc[name]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]

    pos = row.get("position")
    league = row.get("league")
    group = players[(players["league"] == league) & (players["position"] == pos)]

    pct_list = []
    for metric in radar_metrics:
        if metric not in row or metric not in group:
            pct_list.append(0)
            continue

        series = group[metric].dropna()
        if series.empty:
            pct_list.append(0)
            continue

        val = row[metric]
        pct = (series < val).mean() * 100
        pct_list.append(pct)

    pct_list = [0 if pd.isna(v) else float(v) for v in pct_list]

    fig.add_trace(go.Scatterpolar(
        r=pct_list,
        theta=labels,
        fill="toself",
        name=name,
        line=dict(color=player_palette[idx % len(player_palette)], width=3),
        opacity=0.55,
    ))

# League average
fig.add_trace(go.Scatterpolar(
    r=[50] * len(labels),
    theta=labels,
    fill="toself",
    name="League Avg",
    line=dict(color=ui["muted"], width=2, dash="dot"),
    opacity=0.35,
))

# -------------------------------
# APPLY THEME-AWARE STYLING
# -------------------------------
fig.update_layout(
    polar=dict(
        bgcolor=ui["card"],
        radialaxis=dict(
            visible=True,
            range=[0, 100],
            gridcolor=ui["grid"],
            tickfont=dict(color=ui["muted"], family="Garamond"),
        ),
        angularaxis=dict(
            tickfont=dict(color=ui["muted"], family="Garamond"),
        ),
    ),
    showlegend=True,
    legend=dict(
        bgcolor=ui["legend_bg"],
        bordercolor=ui["grid"],
        borderwidth=1,
        font=dict(color=ui["text"], family="Garamond", size=12),
        orientation="h",
        yanchor="bottom",
        y=1.05,
        xanchor="right",
        x=1,
    ),
    paper_bgcolor=ui["card"],
    plot_bgcolor=ui["card"],
    font=dict(color=ui["text"], family="Garamond"),
    height=700,
    margin=dict(l=40, r=40, t=60, b=40),
)

st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------
# COMPARISON TABLE (Raw or Per‑80 + Highlighting)
# ---------------------------------------------------------

st.subheader("Comparison Table")

base_df = df_sel.copy()

with st.container():
    st.markdown("<div class='neon-card'>", unsafe_allow_html=True)
    per80_toggle = st.toggle("Show metrics per 80 minutes played", value=False)
    st.markdown("</div>", unsafe_allow_html=True)

df_comp = base_df.copy()

# Detect minutes column
minutes_col = None
for c in df_comp.columns:
    if "minute" in c.lower():
        minutes_col = c
        break

# ---------------------------------------------------------
# APPLY PER‑80 TRANSFORMATION (Appearances + Minutes untouched)
# ---------------------------------------------------------
if per80_toggle and minutes_col is not None:

    mins = df_comp[minutes_col].replace(0, np.nan)

    for col in df_comp.columns:

        if col in ["Appearances", "Minutes Played"]:
            continue

        if col in [
            minutes_col,
            "Games Played",
            "player", "league", "team", "position"
        ]:
            continue

        if is_percentage_metric(col):
            continue

        try:
            df_comp[col] = (df_comp[col] / mins) * 80
        except:
            pass

# ---------------------------------------------------------
# BUILD METRIC LIST
# ---------------------------------------------------------
all_metrics = list(universal_metrics)
for name in selected:
    if name not in df_comp.index:
        continue
    row = df_comp.loc[name]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]
    pos = row.get("position")
    pos_metrics = get_metrics_for_position(descriptors, pos)
    for m in pos_metrics:
        if m not in all_metrics:
            all_metrics.append(m)

# ---------------------------------------------------------
# REMOVE APPEARANCES FROM METRIC LIST WHEN TOGGLE IS ON
# ---------------------------------------------------------
if per80_toggle:
    all_metrics = [m for m in all_metrics if strip_prefix(m) != "Appearances"]

display_index = [strip_prefix(m) for m in all_metrics]
table = pd.DataFrame(index=display_index)

# ---------------------------------------------------------
# FILL TABLE WITH FORMATTED VALUES
# ---------------------------------------------------------
for name in selected:
    if name not in df_comp.index:
        continue
    row = df_comp.loc[name]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]

    table[name] = [
        format_raw_value(strip_prefix(metric), row.get(metric, np.nan))
        for metric in all_metrics
    ]

# ---------------------------------------------------------
# HIGHLIGHTING LOGIC
# ---------------------------------------------------------
style_map = pd.DataFrame("", index=table.index, columns=table.columns)
green_count = {name: 0 for name in table.columns}

for display_name, raw_metric in zip(table.index, all_metrics):

    values = {}
    for name in table.columns:
        base_name = name.replace("🌟 ", "")
        if base_name not in df_comp.index:
            continue
        row = df_comp.loc[base_name]
        if isinstance(row, pd.DataFrame):
            row = row.iloc[0]

        raw_val = row.get(raw_metric, np.nan)

        if pd.notna(raw_val) and is_percentage_metric(raw_metric) and raw_val < 1:
            raw_val = raw_val * 100

        if pd.notna(raw_val):
            try:
                values[name] = float(raw_val)
            except:
                continue

    if len(values) < 2:
        continue

    if display_name in LOWER_IS_BETTER:
        ranked = sorted(values.items(), key=lambda x: x[1])
    else:
        ranked = sorted(values.items(), key=lambda x: x[1], reverse=True)

    if len(ranked) >= 1:
        best = ranked[0][0]
        style_map.loc[display_name, best] = "color:#2ecc71; font-weight:700;"
        green_count[best] += 1

    if len(ranked) >= 2:
        second = ranked[1][0]
        style_map.loc[display_name, second] = "color:#e67e22; font-weight:700;"

    if len(ranked) >= 3:
        third = ranked[2][0]
        style_map.loc[display_name, third] = "color:#e74c3c; font-weight:700;"

# ---------------------------------------------------------
# ADD 🌟 TO BEST OVERALL
# ---------------------------------------------------------
max_greens = max(green_count.values()) if green_count else 0
for name in list(table.columns):
    base_name = name.replace("🌟 ", "")
    if green_count.get(name, 0) == max_greens and max_greens > 0:
        if not name.startswith("🌟 "):
            table.rename(columns={name: f"🌟 {base_name}"}, inplace=True)
            style_map.rename(columns={name: f"🌟 {base_name}"}, inplace=True)

# ---------------------------------------------------------
# RENDER TABLE
# ---------------------------------------------------------
st.dataframe(
    table.style.apply(lambda row: style_map.loc[row.name], axis=1),
    use_container_width=True,
)
