import ast
from pathlib import Path

# Static checks: Streamlit should not need an API key just to import a test.
SOURCE = Path(__file__).resolve().parents[1].joinpath("movie.py").read_text()
TREE = ast.parse(SOURCE)


def test_recommender_uses_tfidf_and_cosine_similarity():
    assert "TfidfVectorizer" in SOURCE
    assert "cosine_similarity" in SOURCE
    assert "recommend_movies" in {node.name for node in ast.walk(TREE) if isinstance(node, ast.FunctionDef)}


def test_api_key_not_hardcoded():
    assert "5db739c4" not in SOURCE
    assert "OMDB_API_KEY" in SOURCE


def test_uses_https():
    assert 'https://www.omdbapi.com/' in SOURCE
