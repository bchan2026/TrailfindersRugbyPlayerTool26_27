import os
import pandas as pd
import yaml

# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

IGNORE_SHEETS = {
    "All Players 80 min Average",
    "Players by Match",
}

VALID_SHEETS = [
    "All Players Season",
    "Carries",
    "Kicks",
    "Tackles",
    "Ruck Entries",
    "Passes",
    "Lineout Throws",
    "Lineout Catch",
    "Turnover Conceded",
    "Turnover Won",
    "Restarts",
    "Pens Conceded",
]

ID_COLS = ["Player Name", "Team Name", "Normal Position"]

LEAGUE_MAP = {
    "1001": "New Zealand NPC",
    "1002": "Top 14",
    "1008": "European Cup",
    "1039": "Currie Cup",
    "1011": "Gallagher Premiership",
    "1020": "Super Rugby Pacific",
    "1026": "European Challenge Cup",
    "1034": "Under-20 World Cup",
    "1051": "Elior Championship",
    "1062": "Six Nations U20",
    "1068": "United Rugby Championship",
    "1297": "Premiership Rugby Cup",
    "2114": "Rugby Championship U20",
}

# ---------------------------------------------------------
# LEAGUE DETECTION
# ---------------------------------------------------------

def detect_new_leagues(folder_path="data", yaml_path="config/league_map.yaml"):
    """Scan folder for Excel files and update LEAGUE_MAP with new IDs."""
    updated_map = LEAGUE_MAP.copy()
    for file in os.listdir(folder_path):
        if not file.endswith(".xlsx") or file.startswith("~$"):
            continue
        parts = file.split("_")
        if len(parts) < 3:
            continue
        league_id = parts[0]
        league_name = parts[2].replace("-", " ").replace(".xlsx", "").strip()
        if league_id not in updated_map:
            updated_map[league_id] = league_name
            print(f"🆕 Detected new league: {league_id} → {league_name}")

    os.makedirs(os.path.dirname(yaml_path), exist_ok=True)
    with open(yaml_path, "w") as f:
        yaml.safe_dump(updated_map, f)
    return updated_map

# ---------------------------------------------------------
# MAIN PLAYER LOADER
# ---------------------------------------------------------

def load_and_merge_players(folder_path="data"):
    league_map = detect_new_leagues(folder_path)
    all_players = None

    for file in os.listdir(folder_path):
        if not file.endswith(".xlsx") or file.startswith("~$"):
            continue

        path = os.path.join(folder_path, file)
        try:
            xls = pd.ExcelFile(path, engine="openpyxl")
        except Exception as e:
            print(f"Skipping {file} – not a valid Excel file ({e})")
            continue

        filename = os.path.basename(file)
        parts = filename.split("_")
        league_id = parts[0]
        league_name = league_map.get(league_id, "Unknown League")

        sheet_frames = []
        for sheet in xls.sheet_names:
            if sheet in IGNORE_SHEETS or sheet not in VALID_SHEETS:
                continue

            try:
                df = pd.read_excel(path, sheet_name=sheet, header=3, engine="openpyxl")
            except Exception as e:
                print(f"Skipping sheet {sheet} in {file} – error: {e}")
                continue

            df = df.dropna(axis=1, how="all")
            df.columns = df.columns.astype(str).str.strip().str.replace("\n", " ")

            if not all(col in df.columns for col in ID_COLS):
                continue

            df["league_id"] = league_id
            df["league"] = league_name

            metric_cols = [c for c in df.columns if c not in ID_COLS + ["league_id", "league"]]
            df = df[ID_COLS + ["league_id", "league"] + metric_cols]
            df = df.rename(columns={c: f"{sheet}__{c}" for c in metric_cols})

            sheet_frames.append(df)

        if not sheet_frames:
            continue

        merged_file = sheet_frames[0]
        for df in sheet_frames[1:]:
            merged_file = pd.merge(
                merged_file,
                df,
                on=ID_COLS + ["league_id", "league"],
                how="outer",
            )

        all_players = merged_file if all_players is None else pd.concat([all_players, merged_file], ignore_index=True)

    if all_players is None:
        return pd.DataFrame()

    all_players = all_players.groupby(ID_COLS + ["league_id", "league"], as_index=False).first()

    rename_map = {
        "Player Name": "player",
        "Team Name": "team",
        "Normal Position": "position",
    }

    for cand in ["Player Id", "Player ID", "PlayerId"]:
        if cand in all_players.columns:
            rename_map[cand] = "player_id"
            break

    return all_players.rename(columns=rename_map)

# ---------------------------------------------------------
# DESCRIPTORS + POSITION METRICS
# ---------------------------------------------------------

def load_descriptors(path="config/descriptors.yaml"):
    with open(path, "r") as f:
        return yaml.safe_load(f)

def get_metrics_for_position(descriptors: dict, position):
    if isinstance(position, pd.Series):
        if position.empty:
            return []
        position = position.iloc[0]

    if position is None or (isinstance(position, float) and pd.isna(position)):
        return []

    position = str(position).strip()
    if not position:
        return []

    position_lower = position.lower()

    universal_dict = descriptors.get("universal_metrics", {})
    universal_flat = [metric for section, metrics in universal_dict.items() for metric in metrics]

    pos_groups = descriptors.get("position_groups", {})
    pos_flat = []
    for group_name, group_data in pos_groups.items():
        positions = [p.lower() for p in group_data.get("positions", [])]
        if position_lower in positions:
            metrics_dict = group_data.get("metrics", {})
            pos_flat = [metric for section, metrics in metrics_dict.items() for metric in metrics]
            break

    combined = universal_flat + pos_flat
    return list(dict.fromkeys(combined))
