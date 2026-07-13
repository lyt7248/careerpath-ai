import pandas as pd
import os

RAW_DATA_PATH = "raw_data"
OUTPUT_PATH = "data"

ROLE_MAPPING = {
    "onet_data_analyst": "Data Analyst",
    "onet_software_developer": "Software Developer",
    "onet_cybersecurity": "Cybersecurity Analyst",
    "onet_cloud_engineer": "Cloud Engineer",
    "onet_ai_ml_engineer": "AI/ML Engineer",
    "onet_devops": "DevOps Engineer",
    "onet_it_pm": "IT Project Manager",
    "onet_network_engineer": "Network Engineer"
}

ONET_CODE_MAPPING = {
    "onet_data_analyst": "15-2051.01",
    "onet_software_developer": "15-1252.00",
    "onet_cybersecurity": "15-1212.00",
    "onet_cloud_engineer": "15-1299.08",
    "onet_ai_ml_engineer": "15-1221.00",
    "onet_devops": "15-1244.00",
    "onet_it_pm": "11-3021.00",
    "onet_network_engineer": "15-1241.00"
}


def read_csv_safe(path):
    for enc in ["utf-8", "latin-1", "cp1252"]:
        try:
            df = pd.read_csv(path, encoding=enc)
            df.columns = df.columns.str.strip()
            return df
        except Exception:
            continue
    return None


def merge_hot_technologies():
    print("Merging Hot Technologies CSVs...")
    all_dfs = []

    for key, role_name in ROLE_MAPPING.items():
        csv_path = os.path.join(RAW_DATA_PATH, f"{key}_hot.csv")
        if not os.path.exists(csv_path):
            print(f"  Missing: {csv_path}")
            continue

        df = read_csv_safe(csv_path)
        if df is None:
            print(f"  Failed to read: {csv_path}")
            continue

        df["ICT_Role"] = role_name
        df["ONET_Code"] = ONET_CODE_MAPPING[key]
        df["Source"] = "ONET Hot Technologies"
        df["Data_Period"] = "Jul 2024 - Jun 2025"
        all_dfs.append(df)
        print(f"  Added {len(df)} rows for {role_name}")

    if all_dfs:
        master_hot = pd.concat(all_dfs, ignore_index=True)
        master_hot = master_hot.rename(columns={
            "Percentage": "Frequency_Percentage",
            "Technology Skill": "Technology_Skill"
        })
        cols = ["ICT_Role", "ONET_Code", "Technology_Skill",
                "Frequency_Percentage", "Source", "Data_Period"]
        existing_cols = [c for c in cols if c in master_hot.columns]
        master_hot = master_hot[existing_cols]
        master_hot = master_hot.sort_values(
            ["ICT_Role", "Frequency_Percentage"],
            ascending=[True, False]
        )
        output_path = os.path.join(OUTPUT_PATH, "onet_hot_technologies_master.csv")
        master_hot.to_csv(output_path, index=False)
        print(f"\nSaved: {output_path}")
        print(f"Total rows: {len(master_hot)}")
        print(f"Roles covered: {master_hot['ICT_Role'].nunique()}")
        return master_hot
    return None


def merge_indemand_technologies():
    print("\nMerging In Demand Technologies CSVs...")
    all_dfs = []

    for key, role_name in ROLE_MAPPING.items():
        csv_path = os.path.join(RAW_DATA_PATH, f"{key}_indemand.csv")
        if not os.path.exists(csv_path):
            print(f"  Missing: {csv_path}")
            continue

        df = read_csv_safe(csv_path)
        if df is None:
            print(f"  Failed to read: {csv_path}")
            continue

        df["ICT_Role"] = role_name
        df["ONET_Code"] = ONET_CODE_MAPPING[key]
        df["Source"] = "ONET In Demand Technologies"
        df["Data_Period"] = "Jul 2024 - Jun 2025"
        all_dfs.append(df)
        print(f"  Added {len(df)} rows for {role_name}")

    if all_dfs:
        master_indemand = pd.concat(all_dfs, ignore_index=True)
        master_indemand = master_indemand.rename(columns={
            "Percentage": "Frequency_Percentage",
            "Technology Skill": "Technology_Skill"
        })
        cols = ["ICT_Role", "ONET_Code", "Technology_Skill",
                "Frequency_Percentage", "Source", "Data_Period"]
        existing_cols = [c for c in cols if c in master_indemand.columns]
        master_indemand = master_indemand[existing_cols]
        master_indemand = master_indemand.sort_values(
            ["ICT_Role", "Frequency_Percentage"],
            ascending=[True, False]
        )
        output_path = os.path.join(OUTPUT_PATH, "onet_indemand_technologies_master.csv")
        master_indemand.to_csv(output_path, index=False)
        print(f"\nSaved: {output_path}")
        print(f"Total rows: {len(master_indemand)}")
        print(f"Roles covered: {master_indemand['ICT_Role'].nunique()}")
        return master_indemand
    return None


def print_summary(hot_df, indemand_df):
    print("\n" + "="*50)
    print("DATASET SUMMARY")
    print("="*50)

    if hot_df is not None:
        print(f"\nHot Technologies Master Dataset:")
        print(f"  File: data/onet_hot_technologies_master.csv")
        print(f"  Total rows: {len(hot_df)}")
        print(f"  Roles: {hot_df['ICT_Role'].nunique()}")
        print(f"  Columns: {list(hot_df.columns)}")
        print(f"\n  Top skill per role:")
        for role in hot_df["ICT_Role"].unique():
            top = hot_df[hot_df["ICT_Role"] == role].iloc[0]
            print(f"    {role}: {top.get('Technology_Skill', 'N/A')} "
                  f"({top.get('Frequency_Percentage', 0)}%)")

    if indemand_df is not None:
        print(f"\nIn Demand Technologies Master Dataset:")
        print(f"  File: data/onet_indemand_technologies_master.csv")
        print(f"  Total rows: {len(indemand_df)}")
        print(f"  Roles: {indemand_df['ICT_Role'].nunique()}")
        print(f"  Columns: {list(indemand_df.columns)}")


if __name__ == "__main__":
    hot_df = merge_hot_technologies()
    indemand_df = merge_indemand_technologies()
    print_summary(hot_df, indemand_df)
    print("\nDone. Two master datasets created in data/ folder.")