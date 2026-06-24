import os
import pandas as pd

PLAYERS_BY_MATCH_SHEET = "Players by Match"
ALL_PLAYERS_SEASON_SHEET = "All Players Season"

ID_COLS = [
    "Player Name",
    "Team Name",
    "Team Id",
    "Opp Team Id",
    "Opp Team Name",
]

UNIVERSAL_METRICS = [
    "Minutes Played",
    "Try Scored",
    "Points",
    "Penalty Conceded",
    "Yellow Card",
    "Red Card",
    "Carries",
    "Carry Metres Made",
    "Passes",
    "Post Contact Metres",
    "Offload",
    "Try Assist",
    "Defender Beaten",
    "Clean Break",
    "Total Turnovers",
    "Total Attempted Tackles",
    "Percent Tackle Made",
    "Turnover Won",
]

HOOKER_METRICS = ["Lineout Throws Won", "Lineout Throws Lost", "PercentThrow"]
FORWARD_METRICS = ["Lineout Steals", "Lineouts Won Own Throw"]
BACK_METRICS = [
    "Kicks In Play",
    "Kick Metres",
    "Retained Kick",
    "Fifty Twenty Two Kick",
    "Total Restarts",
    "Percent Goals",
    "Percent Restarts Retained",
]


def load_players_vs_opponent(folder_path="data"):
    """Load Players by Match and merge with position info from All Players Season."""
    all_data = []

    for file in os.listdir(folder_path):
        if not file.endswith(".xlsx") or file.startswith("~$"):
            continue

        path = os.path.join(folder_path, file)
        try:
            xls = pd.ExcelFile(path, engine="openpyxl")
        except Exception as e:
            print(f"Skipping {file} – not a valid Excel file ({e})")
            continue

        if PLAYERS_BY_MATCH_SHEET not in xls.sheet_names or ALL_PLAYERS_SEASON_SHEET not in xls.sheet_names:
            continue

        match_df = pd.read_excel(path, sheet_name=PLAYERS_BY_MATCH_SHEET, header=3, engine="openpyxl")
        match_df = match_df.dropna(axis=1, how="all")
        match_df.columns = match_df.columns.astype(str).str.strip().str.replace("\n", " ")

        season_df = pd.read_excel(path, sheet_name=ALL_PLAYERS_SEASON_SHEET, header=3, engine="openpyxl")
        season_df = season_df.dropna(axis=1, how="all")
        season_df.columns = season_df.columns.astype(str).str.strip().str.replace("\n", " ")

        if "Player Name" not in season_df.columns or "Normal Position" not in season_df.columns:
            continue

        season_df = season_df[["Player Name", "Normal Position"]].drop_duplicates()
        merged = pd.merge(match_df, season_df, on="Player Name", how="left")

        keep_cols = ID_COLS + ["Normal Position"] + UNIVERSAL_METRICS + HOOKER_METRICS + FORWARD_METRICS + BACK_METRICS
        merged = merged[[c for c in keep_cols if c in merged.columns]]

        # --- Calculate PercentThrow per game ---
        if "Lineout Throws Won" in merged.columns and "Lineout Throws Lost" in merged.columns:
            merged["PercentThrow"] = (
                merged["Lineout Throws Won"] / (merged["Lineout Throws Won"] + merged["Lineout Throws Lost"])
            ).replace([pd.NA, float("inf")], 0) * 100

        all_data.append(merged)

    if not all_data:
        return pd.DataFrame()

    combined = pd.concat(all_data, ignore_index=True)
    return combined


def aggregate_player_vs_opponent(df, per_appearance=False):
    """Aggregate per-game data correctly: sum totals, average percentages, recalc PercentThrow.
       If per_appearance=True, divide raw totals by appearances (percent metrics untouched)."""
    numeric_cols = df.select_dtypes(include="number").columns
    agg = {}

    # Sum totals for numeric metrics
    for col in numeric_cols:
        if "percent" in col.lower() or "%" in col.lower():
            continue
        agg[col] = "sum"

    # Average for percent metrics (except PercentThrow)
    for col in numeric_cols:
        if "percent" in col.lower() or "%" in col.lower():
            agg[col] = "mean"

    grouped = df.groupby(
        ["Player Name", "Team Name", "Opp Team Name", "Normal Position"], as_index=False
    ).agg(agg)

    # Recalculate PercentThrow from totals
    if "Lineout Throws Won" in df.columns and "Lineout Throws Lost" in df.columns:
        throws = df.groupby(
            ["Player Name", "Team Name", "Opp Team Name"], as_index=False
        )[["Lineout Throws Won", "Lineout Throws Lost"]].sum()
        throws["PercentThrow"] = (
            throws["Lineout Throws Won"]
            / (throws["Lineout Throws Won"] + throws["Lineout Throws Lost"])
        ).replace([pd.NA, float("inf")], 0) * 100

        grouped = pd.merge(
            grouped,
            throws[["Player Name", "Opp Team Name", "PercentThrow"]],
            on=["Player Name", "Opp Team Name"],
            how="left",
        )

    # Apply per-appearance toggle (divide raw totals only)
    appearances = len(df)
    if per_appearance:
        for col in grouped.columns:
            if col in ["Player Name", "Team Name", "Opp Team Name", "Normal Position"]:
                continue
            if "percent" in col.lower() or "%" in col.lower():
                continue
            grouped[col] = grouped[col] / appearances
    grouped["Appearances"] = appearances

    return grouped


def get_metrics_by_tab(position):
    """Return metrics grouped by tab based on position."""
    position = str(position).lower().strip()

    tabs = {
        "General": ["Minutes Played", "Try Scored", "Points"],
        "Attack": [
            "Carries",
            "Carry Metres Made",
            "Passes",
            "Post Contact Metres",
            "Offload",
            "Try Assist",
            "Defender Beaten",
            "Clean Break",
        ],
        "Defence": ["Total Attempted Tackles", "Percent Tackle Made", "Turnover Won"],
        "Set Piece": [],
        "Kicking": [],
        "Discipline": ["Penalty Conceded", "Yellow Card", "Red Card"],
        "Error Rate": ["Total Turnovers"],
    }

    if position == "hooker":
        tabs["Set Piece"] = ["Lineout Throws Won", "Lineout Throws Lost", "PercentThrow"]
    elif position in ["flanker", "lock", "no. 8", "number 8"]:
        tabs["Set Piece"] = ["Lineout Steals", "Lineouts Won Own Throw"]
    elif position in ["centre", "fly-half", "scrum-half", "wing", "fullback"]:
        tabs["Kicking"] = [
            "Kicks In Play",
            "Kick Metres",
            "Retained Kick",
            "Fifty Twenty Two Kick",
            "Total Restarts",
            "Percent Goals",
            "Percent Restarts Retained",
        ]

    return tabs
