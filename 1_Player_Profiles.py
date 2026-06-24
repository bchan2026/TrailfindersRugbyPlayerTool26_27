import streamlit as st
import pandas as pd
import math
import os
from utils.data_loader import load_and_merge_players

import yaml

def load_profile_descriptors(path="config/descriptors_profile.yaml"):
    with open(path, "r") as f:
        return yaml.safe_load(f)

descriptors = load_profile_descriptors()

# ---------------------------------------------------------
# PAGE + THEME
# ---------------------------------------------------------
st.set_page_config(
    page_title="Player Profiles – Oval Trailfinders Recruitment Tool",
    layout="wide",
)

# (styling block unchanged...)

# ---------------------------------------------------------
# HELPERS
# ---------------------------------------------------------
def format_number(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    try:
        v = float(value)
        return str(int(v)) if v.is_integer() else f"{v:.1f}"
    except:
        return str(value)

def format_percentage(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    try:
        v = float(value)
        if v > 1: v = v / 100.0
        pct = v * 100.0
        return f"{int(pct)}%" if pct.is_integer() else f"{pct:.1f}%"
    except:
        return ""

def is_percentage_metric(name: str) -> bool:
    if not name: return False
    n = name.lower()
    return "%" in n or "percent" in n or "rate" in n

def strip_prefix(metric_name: str) -> str:
    return metric_name.split("__", 1)[1] if "__" in metric_name else metric_name

# ---------------------------------------------------------
# LOAD DATA
# ---------------------------------------------------------
@st.cache_data
def get_data():
    players = load_and_merge_players("data")
    return players

players = get_data()

if players.empty:
    st.error("No player data loaded. Add Excel files to /data.")
    st.stop()

universal_metrics = descriptors.get("universal_metrics", {})
position_groups = descriptors.get("position_groups", {})

# ---------------------------------------------------------
# FILTERS — NON-RESETTING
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
# PLAYER SELECTION — PERSISTENT
# ---------------------------------------------------------

st.subheader("🎯 Select Players")

if "selected_players" not in st.session_state:
    st.session_state.selected_players = ["None"] * 4

player_options = ["None"] + sorted(filtered["player"].dropna().unique())
cols = st.columns(4)
new_selections = []

for i in range(4):
    current_value = st.session_state.selected_players[i]
    options = player_options if current_value in player_options else player_options + [current_value]
    new_value = cols[i].selectbox(
        f"Player {i+1}",
        options,
        index=options.index(current_value) if current_value in options else 0,
        key=f"profile_select_{i}"
    )
    new_selections.append(new_value)

st.session_state.selected_players = new_selections
selected_players = [p for p in new_selections if p != "None"]

if not selected_players:
    st.info("Select at least one player.")
    st.stop()
    
# ---------------------------------------------------------
# COLLAPSE MULTI‑COMPETITION PLAYERS
# ---------------------------------------------------------
df_selected_raw = players[players["player"].isin(selected_players)].copy()
group_key = "player_id" if "player_id" in df_selected_raw.columns else "player"

numeric_cols = df_selected_raw.select_dtypes(include="number").columns.tolist()
percentage_cols = [c for c in numeric_cols if ("%" in c) or ("percent" in c.lower()) or ("rate" in c.lower())]
sum_cols = [c for c in numeric_cols if c not in percentage_cols]

agg_dict = {}
for col in ["player", "team", "league", "league_id", "position"]:
    if col in df_selected_raw.columns:
        agg_dict[col] = "first"
for col in sum_cols: agg_dict[col] = "sum"
for col in percentage_cols: agg_dict[col] = "mean"

df_selected = df_selected_raw.groupby(group_key, as_index=False).agg(agg_dict)
df_selected = df_selected.set_index("player")

# ---------------------------------------------------------
# PER‑80 MINUTES TOGGLE
# ---------------------------------------------------------
per_80_toggle = st.sidebar.toggle("Normalize metrics per 80 minutes", value=False)

if per_80_toggle and "Minutes Played" in df_selected.columns:
    minutes = df_selected["Minutes Played"].replace(0, pd.NA)
    for metric in sum_cols:
        if metric in df_selected.columns and metric != "Minutes Played":
            df_selected[metric] = df_selected[metric] / (minutes / 80)

# ---------------------------------------------------------
# PROFILE SECTIONS
# ---------------------------------------------------------
PROFILE_SECTIONS = ["General","Attack","Defence","Discipline","Set Piece","Breakdown","Kicking","Error Rate"]

st.subheader("📇 Player Profiles")

for name in selected_players:
    if name not in df_selected.index:
        continue

    row = df_selected.loc[name]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]

    position = row.get("position", "")
    with st.expander(f"{name} – {position}", expanded=True):
        st.markdown("<div class='neon-card'>", unsafe_allow_html=True)
        st.write(f"**Team:** {row.get('team', '')}")
        st.write(f"**League:** {row.get('league', '')} (ID: {row.get('league_id', '')})")
        st.write(f"**Position:** {position}")

        pos_key = None
        pos_str = position if isinstance(position, str) else ""
        for key, group in position_groups.items():
            positions_list = [p.lower() for p in group.get("positions", [])]
            if pos_str and pos_str.lower() in positions_list:
                pos_key = key
                break

        tabs = st.tabs(PROFILE_SECTIONS)
        for tab, section in zip(tabs, PROFILE_SECTIONS):
            with tab:
                st.markdown(f"### {section}")
                metrics = []
                if section in universal_metrics:
                    metrics.extend(universal_metrics[section])
                if pos_key and section in position_groups[pos_key].get("metrics", {}):
                    metrics.extend(position_groups[pos_key]["metrics"][section])
                metrics = list(dict.fromkeys(metrics))

                cols_tab = st.columns(4)
                idx = 0
                for metric in metrics:
                    if metric in row.index and pd.notna(row.get(metric)):
                        val = row.get(metric)
                        value = format_percentage(val) if is_percentage_metric(metric) else format_number(val)
                        cols_tab[idx % 4].metric(strip_prefix(metric), value)
                        idx += 1

        st.markdown("</div>", unsafe_allow_html=True)
