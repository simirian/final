"""
- calculate the connection scores (weight) between each movies
- weight is calculated based on shared actors, genres, and whether or not the two movies 
  are in the same collection
- genres alone never create a connection (they only add a small bonus to movies that already share an actor or a collection)
- each movie keeps only its strongest connections so no node gets pulled on by too many links
- the connection score will be used to understand the relationships and similarities between 
  movies
"""

import sys
from collections import defaultdict
from itertools import combinations

import pandas as pd

# weights add up to 1.0 (the highest possible score is 1.0)
W_COLLECTION = 0.45 # same non-empty collection
W_ACTORS = 0.45 # shared actors; maxes out at ACTOR_CAP shared actors
W_GENRES = 0.10 # genre overlap, only counted if actors or collection are shared
ACTOR_CAP = 3 # 3 or more shared actors gives the full actor score
TOP_K = 10 # max number of non-collection connections kept per movie


def load_movies(path):
    """
    Read the raw movie file (one row per movie/actor pair) into one entry per movie.

    Parameters:
    path (str): Path to the raw movie CSV.

    Returns:
    dict: A dictionary mapping movie ids to their actors, genres, and collection.
    """
    df = pd.read_csv(path)
    actor_col = 'actor_id' if 'actor_id' in df else 'actor_name'
    movies = {}
    for movie_id, rows in df.groupby('id', sort=False):
        first = rows.iloc[0]
        actors = {str(a).strip() for a in rows[actor_col].dropna().unique() if str(a).strip()}
        genres = {g.strip() for g in str(first['genres']).split('|') if g.strip() and g.strip() != 'nan'}
        coll = first['collection_id']
        collection = str(int(coll)) if pd.notna(coll) else ''
        movies[movie_id] = {'actors': actors, 'genres': genres, 'collection': collection}
    return movies


def same_collection(movie1, movie2):
    """Return True if both movies are in the same non-empty collection."""
    return bool(movie1['collection']) and movie1['collection'] == movie2['collection']


def calculate_connection_score(movie1, movie2):
    """
    Calculate normalized similarity between two movies, from 0.0 to 1.0.

    Parameters:
    movie1 (dict): A dictionary containing information about the first movie.
    movie2 (dict): A dictionary containing information about the second movie.

    Returns:
    float: The weighted sum of collection match, shared actor count (capped), and
        genre Jaccard similarity. Returns 0.0 if the movies share no actors and
        no collection.
    """
    in_collection = same_collection(movie1, movie2)
    shared_actors = len(movie1['actors'] & movie2['actors'])

    # genres alone never make a connection
    if not in_collection and shared_actors == 0:
        return 0.0

    actor_part = min(shared_actors, ACTOR_CAP) / ACTOR_CAP
    union = movie1['genres'] | movie2['genres']
    genre_part = len(movie1['genres'] & movie2['genres']) / len(union) if union else 0.0

    return (
        W_COLLECTION * in_collection
        + W_ACTORS * actor_part
        + W_GENRES * genre_part
    )


def candidate_pairs(movies):
    """
    Find the pairs of movies worth scoring (share an actor or a collection).

    Parameters:
    movies (dict): A dictionary mapping movie ids to movie information.

    Returns:
    set: A set of (id1, id2) tuples, with id1 < id2.
    """
    # group movie ids by actor and by collection
    groups = defaultdict(list)
    for movie_id, movie in movies.items():
        for actor in movie['actors']:
            groups[('actor', actor)].append(movie_id)
        if movie['collection']:
            groups[('collection', movie['collection'])].append(movie_id)

    # every pair inside a group is a candidate
    pairs = set()
    for ids in groups.values():
        for a, b in combinations(sorted(ids), 2):
            pairs.add((a, b))
    return pairs


def precompute_connection_scores(movies):
    """
    Precompute the connection scores between movies, keeping only the strongest.

    Parameters:
    movies (dict): A dictionary mapping movie ids to movie information.

    Returns:
    dict: A dictionary mapping movie pairs to their connection scores.
    """
    scores = {}
    for a, b in candidate_pairs(movies):
        score = calculate_connection_score(movies[a], movies[b])
        if score > 0:
            scores[(a, b)] = score

    # list every connection each movie has
    neighbors = defaultdict(list)
    for (a, b), score in scores.items():
        neighbors[a].append((score, b))
        neighbors[b].append((score, a))

    # each movie nominates its TOP_K strongest connections
    keep = set()
    for movie_id, connections in neighbors.items():
        for _, other in sorted(connections, reverse=True)[:TOP_K]:
            keep.add((min(movie_id, other), max(movie_id, other)))

    # collection connections are always kept so collections can cluster
    for (a, b) in scores:
        if same_collection(movies[a], movies[b]):
            keep.add((a, b))

    return {pair: scores[pair] for pair in keep}


# test the functions with the dataset
if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else 'tmdb_mega.csv'
    dst = sys.argv[2] if len(sys.argv) > 2 else 'tmdb_precomputed_nodes_test.csv'

    movies = load_movies(src)
    connection_scores = precompute_connection_scores(movies)

    out = pd.DataFrame([
        {'movie1_id': k[0], 'movie2_id': k[1], 'score': round(v, 4)}
        for k, v in connection_scores.items()
    ])
    out.to_csv(dst, index=False)

    # print a summary to check the result
    print(f"movies: {len(movies)}, connections: {len(out)}")
    if len(out):
        print(f"average connections per movie: {2 * len(out) / len(movies):.2f}")
        print(out['score'].describe())