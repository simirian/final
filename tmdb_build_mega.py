"""
Combine tmdb_movies.csv and tmdb_collections.csv into one mega dataset,
joining on the movie ID (id in the movies file, movie_id in the collections file).

If either CSV is missing, the script that creates it is run first
(tmdb_fetch_movies.py, then tmdb_fetch_collections.py). This needs the token set:
    $env:TMDB_READ_TOKEN = "your_read_access_token"
Run:
    python tmdb_build_mega.py
"""
import os
import subprocess
import sys

import pandas as pd

# ---------------- settings you can change ----------------
MOVIES_FILE = "tmdb_movies.csv"
COLLECTIONS_FILE = "tmdb_collections.csv"
OUTPUT_FILE = "tmdb_mega.csv"
# ---------------------------------------------------------


def ensure_file(csv_path, script_path):
    """Run the script that builds csv_path if the CSV does not exist yet."""
    if os.path.exists(csv_path):
        return
    if not os.path.exists(script_path):
        raise SystemExit(f"Missing both {csv_path} and {script_path}. Put them in this folder.")
    print(f"{csv_path} not found. Running {script_path}...")
    subprocess.run([sys.executable, script_path], check=True)


ensure_file(MOVIES_FILE, "tmdb_fetch_movies.py")
ensure_file(COLLECTIONS_FILE, "tmdb_fetch_collections.py")

# utf-8-sig strips the invisible BOM the other scripts write, so the first column is named "id"
movies = pd.read_csv(MOVIES_FILE, encoding="utf-8-sig")
collections = pd.read_csv(COLLECTIONS_FILE, encoding="utf-8-sig")

# One collection row per movie, so the merge cannot duplicate movie rows
collections = collections.drop_duplicates(subset="movie_id")

# Left join keeps every movie row (and every actor row); movies outside a collection get blanks
mega = movies.merge(collections, left_on="id", right_on="movie_id", how="left")
mega = mega.drop(columns=["movie_id"])  # same as id, so drop the duplicate
mega["collection_id"] = mega["collection_id"].astype("Int64")
mega["in_collection"] = mega["collection_id"].notna()

# Sanity checks
movies_with_collection = mega.loc[mega["in_collection"], "id"].nunique()
unmatched = ~collections["movie_id"].isin(movies["id"])
print(f"Movies file:       {movies['id'].nunique()} movies, {len(movies)} rows")
print(f"Collections file:  {len(collections)} movies in collections")
print(f"Mega file:         {mega['id'].nunique()} movies, {len(mega)} rows")
print(f"Movies matched to a collection: {movies_with_collection}")
if unmatched.sum():
    print(f"Note: {unmatched.sum()} collection rows had a movie ID not in {MOVIES_FILE} and were left out.")
if len(mega) != len(movies):
    print("WARNING: row count changed after the merge. Check for duplicate IDs.")

mega.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")
print(f"\nSaved {OUTPUT_FILE}")
print(mega.head())
print(mega.info())
