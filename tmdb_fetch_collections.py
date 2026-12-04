"""
Pull collection (franchise) info for each movie from TMDB's movie details endpoint.
Output columns: movie_id, collection_id, collection_name

Reads movie IDs from tmdb_movies.csv (created by tmdb_fetch_movies.py),
so run that script first and keep both files in the same folder.

Setup (same PowerShell window you run this from):
    $env:TMDB_READ_TOKEN = "your_read_access_token"
Run:
    python tmdb_fetch_collections.py
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor

import requests
import pandas as pd

# ---------------- settings you can change ----------------
INPUT_FILE = "tmdb_movies.csv"     # must contain an "id" column
OUTPUT_FILE = "tmdb_collections.csv"
MAX_MOVIES = None                  # None = every movie; e.g. 5000 = only the 5,000 most popular
KEEP_MOVIES_WITHOUT_COLLECTION = False  # True = also keep movies that are not part of a collection
# ---------------------------------------------------------

TOKEN = os.environ["TMDB_READ_TOKEN"]
BASE = "https://api.themoviedb.org/3"

session = requests.Session()
session.headers.update({"accept": "application/json", "Authorization": f"Bearer {TOKEN}"})


def get(path, **params):
    """GET with retry on rate limits (429) and server errors (5xx). Returns None on 404."""
    for attempt in range(6):
        r = session.get(f"{BASE}{path}", params=params, timeout=20)
        if r.status_code == 404:
            return None
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", 2)))
            continue
        if r.status_code >= 500:
            time.sleep(2 ** attempt)
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"Gave up on {path} {params}")


# ---------- 1. Movie IDs from the first script's output ----------
if not os.path.exists(INPUT_FILE):
    raise SystemExit(f"{INPUT_FILE} not found. Run tmdb_fetch_movies.py first, in this same folder.")

movies = pd.read_csv(INPUT_FILE, usecols=["id", "popularity"])
movies = movies.drop_duplicates(subset="id").sort_values("popularity", ascending=False)
movie_ids = movies["id"].tolist()
if MAX_MOVIES:
    movie_ids = movie_ids[:MAX_MOVIES]
print(f"Looking up collections for {len(movie_ids)} movies...")


# ---------- 2. Movie details -> belongs_to_collection ----------
def get_collection(movie_id):
    d = get(f"/movie/{movie_id}", language="en-US")
    if d is None:
        return None
    c = d.get("belongs_to_collection")  # None when the movie is not part of a collection
    return {
        "movie_id": movie_id,
        "collection_id": c["id"] if c else None,
        "collection_name": c["name"] if c else None,
    }


rows = []
with ThreadPoolExecutor(max_workers=8) as pool:
    for i, result in enumerate(pool.map(get_collection, movie_ids), start=1):
        if result is not None:
            rows.append(result)
        if i % 500 == 0:
            print(f"  checked {i}/{len(movie_ids)} movies")

df = pd.DataFrame(rows, columns=["movie_id", "collection_id", "collection_name"])
df["collection_id"] = df["collection_id"].astype("Int64")

if not KEEP_MOVIES_WITHOUT_COLLECTION:
    df = df.dropna(subset=["collection_id"])

df.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")
print(f"\nSaved {len(df)} rows ({df['collection_id'].nunique()} collections) to {OUTPUT_FILE}")
print(df.head())
print(df.info())
