import streamlit as st
import pandas as pd
from utils.player_vs_opponent_loader import load_players_vs_opponent, aggregate_player_vs_opponent, get_metrics_by_tab

# ===========================
# PAGE CONFIGURATION
# ===========================
st.set_page_config(page_title="Player vs Opponent – Trailfinders Tool", layout="wide")

# ===========================
# CUSTOM STYLING
# ===========================
st.markdown("""
    <style>
        body {
            font-family: 'Garamond', serif;
            background-color: #0e0e10;
            color: #e0e0e0;
        }
        .metric-card {
            background: linear-gradient(145deg, #1a1a1d, #121214);
            border-radius: 12px;
            padding: 1.2em;
            text-align: center;
            box-shadow: 0 0 10px #00ff88;
            margin: 0.5em;
        }
        .metric-value {
            font-size: 2.2em;
            font-weight: bold;
            color: #00ff88;
        }
        .metric-label {
            font-size: 1.1em;
            color: #cccccc;
        }
        .stTabs [data-baseweb="tab-list"] {
            gap: 2em;
        }
        .stTabs [data-baseweb="tab"] {
            font-size: 1.1em;
            font-weight: 600;
            color: #ccc;
        }
        .stTabs [aria-selected="true"] {
            color: #ff4444 !important;
            border-bottom: 3px solid #ff4444 !important;
        }
    </style>
""", unsafe_allow_html=True)

# ===========================
# LOAD DATA
# ===========================
@st.cache_data
def load_data():
    return load_players_vs_opponent("data")

df = load_data()

if df.empty:
    st.error("⚠️ No data found. Please ensure your Excel files are in the 'data' folder.")
    st.stop()

# ===========================
# SIDEBAR FILTERS
# ===========================
st.sidebar.header("🔍 Filters")

# League filter
league_options = sorted(df["league"].unique()) if "league" in df.columns else []
selected_league = st.sidebar.selectbox("Select League", ["All leagues"] + league_options)

filtered_df = df.copy()
if selected_league != "All leagues" and "league" in df.columns:
    filtered_df = filtered_df[filtered_df["league"] == selected_league]

# Team filter
team_options = sorted(filtered_df["Team Name"].unique())
selected_team = st.sidebar.selectbox("Select Team", team_options)

# Player filter
player_options = sorted(filtered_df[filtered_df["Team Name"] == selected_team]["Player Name"].unique())
selected_player = st.sidebar.selectbox("Select Player", player_options)

# Opponent filter (only teams this player has actually faced)
opponent_options = sorted(filtered_df[filtered_df["Player Name"] == selected_player]["Opp Team Name"].unique())
selected_opponent = st.sidebar.selectbox("Select Opponent", opponent_options)

# Per-appearance toggle
show_average = st.sidebar.toggle("Show metrics per game (average per appearance)", value=False)

# ===========================
# FILTER DATA
# ===========================
filtered = filtered_df[
    (filtered_df["Player Name"] == selected_player)
    & (filtered_df["Team Name"] == selected_team)
    & (filtered_df["Opp Team Name"] == selected_opponent)
]

if filtered.empty:
    st.warning("No data available for this player vs opponent combination.")
    st.stop()

# ===========================
# METRIC CALCULATION
# ===========================
agg_metrics = aggregate_player_vs_opponent(filtered, per_appearance=show_average)

# ===========================
# SUMMARY HEADER
# ===========================
position = filtered["Normal Position"].iloc[0]
tabs = get_metrics_by_tab(position)

st.markdown(f"""
    <h2 style='color:#00ff88;text-align:center;'>Player vs Opponent Summary</h2>
    <h4 style='text-align:center;color:#aaa;'>League: <span style='color:#fff;'>{selected_league}</span> | 
    Player: <span style='color:#fff;'>{selected_player}</span> | 
    Opponent: <span style='color:#fff;'>{selected_opponent}</span> | 
    Position: <span style='color:#fff;'>{position}</span></h4>
""", unsafe_allow_html=True)

# ===========================
# TAB DISPLAY
# ===========================
tab_names = list(tabs.keys())
tab_objects = st.tabs(tab_names)

for tab_name, tab in zip(tab_names, tab_objects):
    with tab:
        st.markdown(f"<h2 style='color:#fff;'>{tab_name}</h2>", unsafe_allow_html=True)
        metrics = tabs[tab_name]
        cols = st.columns(4)
        col_index = 0

        for metric in metrics:
            if metric not in agg_metrics:
                continue
            value = agg_metrics[metric].iloc[0] if isinstance(agg_metrics[metric], pd.Series) else agg_metrics[metric]
            if pd.isna(value):
                display_val = "-"
            elif "percent" in metric.lower() or "%" in metric.lower():
                display_val = f"{value:.1f}%"
            else:
                display_val = int(value) if float(value).is_integer() else f"{value:.1f}"
            cols[col_index].markdown(f"""
                <div class='metric-card'>
                    <div class='metric-value'>{display_val}</div>
                    <div class='metric-label'>{metric}</div>
                </div>
            """, unsafe_allow_html=True)
            col_index = (col_index + 1) % 4

# ===========================
# FOOTER
# ===========================
st.markdown("""
    <hr style='border:1px solid #333;'>
    <p style='text-align:center;color:#666;'>Trailfinders Rugby Analytics © 2026</p>
""", unsafe_allow_html=True)
