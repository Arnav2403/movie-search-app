# 🎬 Movie Search & Recommendation System

Streamlit app for searching movies and viewing poster, IMDb rating, genre, cast, director, and plot from the [OMDb API](https://www.omdbapi.com/). Now includes **content-based movie recommendations** using **TF-IDF (1–2 grams) and cosine similarity** on plot, genre, cast, and director metadata.

## How recommendations work

1. Search for a movie and select the correct title.
2. The app fetches its metadata from OMDb.
3. It collects a limited pool of candidate movies using related title keyword searches (OMDb's free API has no full-catalog or similar-movies endpoint).
4. It transforms target and candidate movie metadata into TF-IDF vectors.
5. Cosine similarity scores candidates and shows up to five closest matches.

**Limitation:** These are *similarity-ranked movies from a small discovery pool*, not exhaustive or personalized recommendations. OMDb title search does not guarantee strong coverage. For production-quality recommendations, use a maintained movie metadata dataset or a richer discovery API.

## Run locally

```bash
pip install -r requirements.txt
```

Obtain an API key from [OMDb](https://www.omdbapi.com/apikey.aspx), then set an environment variable:

macOS/Linux:
```bash
export OMDB_API_KEY="your_key_here"
streamlit run movie.py
```

Windows PowerShell:
```powershell
$env:OMDB_API_KEY="your_key_here"
streamlit run movie.py
```

Alternatively place `OMDB_API_KEY = "your_key_here"` in `.streamlit/secrets.toml` locally (do not commit secrets).

## Stack
Python, Streamlit, Requests, scikit-learn, OMDb API.

## Testing
Run `python -m pytest` after installing `pytest` to run the core similarity unit tests.
