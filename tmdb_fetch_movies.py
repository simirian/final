"""
Pull a large movie dataset from TMDB for viewing-trend analysis.

Setup (same PowerShell window you run this from):
    $env:TMDB_READ_TOKEN = "your_read_access_token"
Run:
    python tmdb_fetch_movies.py
"""
import os
import time
import calendar
import datetime as dt
from concurrent.futures import ThreadPoolExecutor

import requests
import pandas as pd

# ---------------- settings you can change ----------------
START_YEAR = 2015        # first release year to pull
END_YEAR = dt.date.today().year
MIN_VOTES = 20           # skip obscure titles with fewer votes (lower = bigger file)
TOP_N_DETAILS = 0        # e.g. 2000 to also fetch runtime/budget/revenue for the most popular N
TOP_N_ACTORS = 5             # e.g. 2000 to also fetch the top N billed actors for the most popular N
CREDIT_FOR_TOP_N_MOVIES = None # None = every movie (one extra API call each, slower); e.g. 5000 to limit
OUTPUT_FILE = "tmdb_movies.csv"
# ---------------------------------------------------------

TOKEN = os.environ["TMDB_READ_TOKEN"]
BASE = "https://api.themoviedb.org/3"

session = requests.Session()
session.headers.update({"accept": "application/json", "Authorization": f"Bearer {TOKEN}"})


def get(path, **params):
    """GET with retry on rate limits (429) and server errors (5xx)."""
    for attempt in range(6):
        r = session.get(f"{BASE}{path}", params=params, timeout=20)
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", 2)))
            continue
        if r.status_code >= 500:
            time.sleep(2 ** attempt)
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"Gave up on {path} {params}")


genres = {g["id"]: g["name"] for g in get("/genre/movie/list", language="en")["genres"]}


def month_ranges():
    today = dt.date.today()
    for y in range(START_YEAR, END_YEAR + 1):
        for m in range(1, 13):
            first = dt.date(y, m, 1)
            if first > today:
                return
            last = dt.date(y, m, calendar.monthrange(y, m)[1])
            yield first.isoformat(), last.isoformat()


def fetch_slice(start, end):
    rows, page = [], 1
    while True:
        d = get(
            "/discover/movie",
            sort_by="popularity.desc",
            include_adult="false",
            language="en-US",
            page=page,
            **{
                "primary_release_date.gte": start,
                "primary_release_date.lte": end,
                "vote_count.gte": MIN_VOTES,
            },
        )
        rows.extend(d["results"])
        total_pages = d["total_pages"]
        if page >= min(total_pages, 500):
            break
        page += 1
    if total_pages > 500:
        print(f"  WARNING: {start}..{end} has >10,000 results; raise MIN_VOTES to avoid truncation")
    return rows


# ---------- 1. Movies ----------
all_rows = []
for start, end in month_ranges():
    rows = fetch_slice(start, end)
    all_rows.extend(rows)
    print(f"{start[:7]}: {len(rows):>5} movies (running total {len(all_rows)})")

# print(all_rows[0])  # print a sample row to see what fields are available 

df = pd.DataFrame(all_rows).drop_duplicates(subset="id")
df["genres"] = df["genre_ids"].apply(lambda ids: "|".join(genres.get(i, str(i)) for i in ids))

# Release month / year instead of the full release date
df["release_date"] = pd.to_datetime(df["release_date"], errors="coerce")
df["release_year"] = df["release_date"].dt.year.astype("Int64")
df["release_month"] = df["release_date"].dt.month.astype("Int64")

# Fetch runtime because discover results do not include it.
def get_runtime(movie_id):
    d = get(f"/movie/{movie_id}", language="en-US")
    return {"id": movie_id, "runtime": d.get("runtime")}


with ThreadPoolExecutor(max_workers=8) as pool:
    runtime_df = pd.DataFrame(list(pool.map(get_runtime, df["id"])))
df = df.merge(runtime_df, on="id", how="left")

# Keep only the 100 most popular movies from each release year.
df = (
    df.dropna(subset=["release_year"])
    .loc[lambda movies: movies["runtime"] > 40]
    .sort_values(["release_year", "popularity"], ascending=[True, False])
    .groupby("release_year", sort=False)
    .head(100)
)

# print(df.columns.tolist())

keep = [
    "id", "title", "original_title", "original_language", "release_year", "release_month",
    "genres", "popularity", "vote_average", "vote_count", "overview",
]
df = df[keep]

# ---------- 2. Optional: runtime, budget, revenue for the most popular titles ----------
if TOP_N_DETAILS > 0:
    top_ids = df.sort_values("popularity", ascending=False)["id"].head(TOP_N_DETAILS).tolist()

    def details(movie_id):
        d = get(f"/movie/{movie_id}", language="en-US")
        return {
            "id": movie_id,
            "runtime": d.get("runtime"),
            "budget": d.get("budget"),
            "revenue": d.get("revenue"),
            "status": d.get("status"),
            "production_companies": "|".join(c["name"] for c in d.get("production_companies", [])),
        }

    with ThreadPoolExecutor(max_workers=8) as pool:
        extra = pd.DataFrame(list(pool.map(details, top_ids)))
    df = df.merge(extra, on="id", how="left")

# ---------- 3. Actors (actor_id, actor_name) ----------
credit_ids = df.sort_values("popularity", ascending=False)["id"].tolist()
if CREDIT_FOR_TOP_N_MOVIES:
    credit_ids = credit_ids[:CREDIT_FOR_TOP_N_MOVIES]


def get_actors(movie_id):
    d = get(f"/movie/{movie_id}/credits", language="en-US")
    return [
        {"id": movie_id, "actor_id": a["id"], "actor_name": a["name"]}
        for a in d.get("cast", [])[:TOP_N_ACTORS]
    ]


print(f"\nFetching cast for {len(credit_ids)} movies...")
actor_rows = []
with ThreadPoolExecutor(max_workers=8) as pool:
    for i, result in enumerate(pool.map(get_actors, credit_ids), start=1):
        actor_rows.extend(result)
        if i % 500 == 0:
            print(f"  cast fetched for {i}/{len(credit_ids)} movies")

actors_df = pd.DataFrame(actor_rows, columns=["id", "actor_id", "actor_name"])

# Left merge keeps movies that have no cast listed (actor columns will be empty)
df = df.merge(actors_df, on="id", how="left")

df.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")
print(f"\nSaved {len(df)} rows ({df['id'].nunique()} movies) to {OUTPUT_FILE}")
print(df.head())
print(df.info())