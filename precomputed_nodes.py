"""
- calculate the connection scores (weight) between each movies
- weight is calculated based on shared actors, genres, and whether or not the two movies 
  are in the same collection
- the connection score will be used to understand the relationships and similarities between 
  movies
"""

import pandas as pd


def _as_set(value, separator=None):
    """Normalize a CSV value into a set of non-empty values."""
    if isinstance(value, str):
        values = value.split(separator) if separator else [value]
    elif isinstance(value, (list, tuple, set)):
        values = value
    else:
        values = [] if pd.isna(value) else [value]
    return {str(item).strip() for item in values if str(item).strip() not in ('', 'nan')}


def _jaccard_similarity(values1, values2):
    """Return the fraction of unique values shared by two sets."""
    union = values1.union(values2)
    return len(values1.intersection(values2)) / len(union) if union else 0.0


def calculate_connection_score(movie1, movie2):
    """
    Calculate normalized similarity between two movies, from 0.0 to 1.0.
    
    Parameters:
    movie1 (dict): A dictionary containing information about the first movie.
    movie2 (dict): A dictionary containing information about the second movie.

    Returns:
    float: The mean of actor Jaccard similarity, genre Jaccard similarity,
        with genre similarity downweighted by 50, and collection match
        (1 for same non-empty collection, otherwise 0).
    """
    actors1 = _as_set(movie1.get('actors'))
    actors2 = _as_set(movie2.get('actors'))
    genres1 = _as_set(movie1.get('genres'), '|')
    genres2 = _as_set(movie2.get('genres'), '|')
    collection1 = str(movie1.get('collection', '')).strip()
    collection2 = str(movie2.get('collection', '')).strip()
    collection_similarity = float(bool(collection1) and collection1 == collection2)

    return (
        _jaccard_similarity(actors1, actors2)
        + _jaccard_similarity(genres1, genres2) / 50
        + collection_similarity
    ) / 3


def precompute_connection_scores(movies):
    """
    Precompute the connection scores between all pairs of movies.
    
    Parameters:
    movies (list): A list of dictionaries containing movie information.

    Returns:
    dict: A dictionary mapping movie pairs to their connection scores.
    """
    connection_scores = {}
    for i, movie1 in enumerate(movies):
        for j, movie2 in enumerate(movies):
            if i < j:
                score = calculate_connection_score(movie1, movie2)
                connection_scores[(movie1['id'], movie2['id'])] = score
    return connection_scores

# test the functions with the dataset
if __name__ == "__main__":
    df = pd.read_csv('tmdb_mega.csv')
    movies = []
    for movie_id, rows in df.groupby('id', sort=False):
        rows = rows.copy()
        first = rows.iloc[0]

        actor_values = rows['actor_name'].dropna().unique()
        if 'actor_id' in rows:
            actor_values = rows['actor_id'].dropna().unique()

        movies.append({
            'id': movie_id,
            'actors': set(str(actor).strip() for actor in actor_values if str(actor).strip()),
            'genres': first['genres'],
            'collection': first['collection_id'] if pd.notna(first['collection_id']) else '',
        })

    connection_scores = precompute_connection_scores(movies)
    pd.DataFrame([
        {'movie1_id': k[0], 'movie2_id': k[1], 'score': v} 
        for k, v in connection_scores.items()
    ]).to_csv('tmdb_precomputed_nodes.csv', index=False)
