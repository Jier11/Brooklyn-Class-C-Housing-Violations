from pathlib import Path

import pandas as pd

folder = Path(__file__).resolve().parent
csv_files = list(folder.glob("brooklyn_open_class_c_raw.csv*"))

if len(csv_files) != 1:
    raise SystemExit("Put exactly one copy of the raw CSV in the project folder.")

path = csv_files[0]
print(f"Reading {path.name} ({path.stat().st_size:,} bytes)")

df = pd.read_csv(path, dtype="string")
df.columns = df.columns.str.strip().str.lower().str.replace(" ", "", regex=False)

print(f"Data rows: {len(df):,}")
print(f"Matches portal count: {len(df) == 224_409}")

for column, expected in {
    "borough": "BROOKLYN",
    "class": "C",
    "violationstatus": "OPEN",
}.items():
    matches = df[column].str.strip().str.upper().eq(expected).fillna(False)
    print(f"{column}: {(~matches).sum():,} mismatches")
# The export may label the ZIP code column Postcode or ZIP.
zip_column = "postcode" if "postcode" in df.columns else "zip"

violation_ids = df["violationid"].str.strip().replace("", pd.NA)
zip_codes = df[zip_column].str.strip().replace("", pd.NA)
inspection_text = df["inspectiondate"].str.strip().replace("", pd.NA)
inspection_dates = pd.to_datetime(inspection_text, format="mixed", errors="coerce")

print("\nData quality checks")
print(f"Missing violation IDs: {violation_ids.isna().sum():,}")
print(f"Repeated violation IDs after first occurrence: {violation_ids.dropna().duplicated().sum():,}")
print(f"Missing ZIP codes: {zip_codes.isna().sum():,}")
print(f"Missing inspection dates: {inspection_text.isna().sum():,}")
print(f"Unreadable inspection dates: {(inspection_text.notna() & inspection_dates.isna()).sum():,}")
print(f"Inspection date range: {inspection_dates.min()} to {inspection_dates.max()}")
snapshot_date = pd.Timestamp("2026-11-06")

# Use 1900 as a screening cutoff to flag dates for review.
too_old = inspection_dates < pd.Timestamp("1900-01-01")
in_future = inspection_dates.dt.normalize() > snapshot_date
flagged = too_old | in_future

print("\nInspection dates to review")
print(f"Before 1900: {too_old.sum():,}")
print(f"After snapshot date: {in_future.sum():,}")
print(
    df.loc[flagged, ["violationid", zip_column, "inspectiondate"]]
    .head(10)
    .to_string(index=False)
)
# Keep the source date and flag records that cannot be used for age metrics.
clean = df.copy()
clean["zip_code"] = zip_codes
clean["valid_inspection_date"] = inspection_dates.notna() & ~flagged

# Mask invalid dates before subtracting to avoid calculating an age for year 0219.
valid_dates = inspection_dates.where(clean["valid_inspection_date"])
clean["age_days"] = (snapshot_date - valid_dates.dt.normalize()).dt.days.astype("Int64")
clean["over_365_days"] = clean["age_days"].gt(365)

output = folder / "brooklyn_open_class_c_clean.csv"
clean.to_csv(output, index=False)

print(f"\nSaved {len(clean):,} records to {output.name}")
print(f"Records with usable ages: {clean['age_days'].notna().sum():,}")
print(f"Records without ZIP codes: {clean['zip_code'].isna().sum():,}")
# Include only records with five-digit ZIP codes in the ZIP summary.
has_zip = clean["zip_code"].str.fullmatch(r"[0-9]{5}", na=False)

zip_summary = (
    clean.loc[has_zip]
    .groupby("zip_code", as_index=False)
    .agg(
        open_violations=("violationid", "nunique"),
        records_with_usable_age=("age_days", "count"),
        median_age_days=("age_days", "median"),
        older_than_365_days=("over_365_days", "sum"),
    )
    .sort_values(["open_violations", "zip_code"], ascending=[False, True])
)

usable_ages = zip_summary["records_with_usable_age"]
zip_summary["pct_older_than_365_days"] = (
    100 * zip_summary["older_than_365_days"] / usable_ages.where(usable_ages.gt(0))
).round(2)

zip_summary.to_csv(folder / "brooklyn_zip_summary.csv", index=False)

print(f"\nRecords excluded from ZIP summary: {(~has_zip).sum():,}")
print(zip_summary.head(10).to_string(index=False))
invalid_zip = zip_codes.notna() & ~has_zip

print("\nNonblank ZIP values that failed the five-digit check")
print(
    clean.loc[invalid_zip, ["violationid", "zip_code"]]
    .to_string(index=False)
)

print(f"\nViolations included in ZIP summary: {zip_summary['open_violations'].sum():,}")
sql_input = clean[["violationid", "zip_code", "age_days"]].copy()
sql_input["zip_code"] = sql_input["zip_code"].where(has_zip)

sql_input.to_csv(folder / "brooklyn_violations_sql.csv", index=False)
print(f"Saved {len(sql_input):,} rows for PostgreSQL.")