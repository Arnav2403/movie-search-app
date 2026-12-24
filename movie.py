"""Streamlit movie search with content-based recommendations from OMDb metadata.

Recommendations compare TF-IDF vectors of plot, genre, cast and director.
OMDb does not expose a full catalog; candidates come from several related
title searches and are limited to movies returned by the API.
"""
import os
import re
import requests
import pandas as pd
import streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BASE_URL = "https://www.omdbapi.com/"
REQUEST_TIMEOUT = 12
MAX_CANDIDATES = 35


def api_key():
    try:
        key = st.secrets.get("OMDB_API_KEY", "")
    except Exception:
        key = ""
    return key or os.getenv("OMDB_API_KEY", "")


@st.cache_data(ttl=3600, show_spinner=False)
def omdb_request(params, key):
    try:
        response = requests.get(
            BASE_URL,
            params={"apikey": key, **params},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        return data if data.get("Response") == "True" else {}
    except (requests.RequestException, ValueError):
        return {}


@st.cache_data(ttl=3600, show_spinner=False)
def search_movies(query, key, max_pages=2):
    """OMDb's s= endpoint is a keyword/title search, not a recommendation API."""
    hits, seen = [], set()
    for page in range(1, max_pages + 1):
        data = omdb_request({"s": query, "type": "movie", "page": page}, key)
        for entry in data.get("Search", []):
            imdb_id = entry.get("imdbID")
            if imdb_id and imdb_id not in seen:
                seen.add(imdb_id)
                hits.append(entry)
        if len(data.get("Search", [])) < 10:
            break
    return hits


@st.cache_data(ttl=3600, show_spinner=False)
def movie_details(imdb_id, key):
    return omdb_request({"i": imdb_id, "plot": "full"}, key)


@st.cache_data(ttl=3600, show_spinner=False)
def movie_by_title(title, key):
    return omdb_request({"t": title, "type": "movie", "plot": "full"}, key)


def tokenize(text):
    return re.findall(r"[a-zA-Z]{3,}", text or "")


def content_text(movie):
    # Weight exact genres, cast names, and director more than incidental plot words.
    genres = movie.get("Genre", "").replace(",", " ")
    cast = movie.get("Actors", "").replace(",", " ")
    director = movie.get("Director", "").replace(",", " ")
    plot = movie.get("Plot", "")
    return " ".join([genres] * 3 + [cast] * 2 + [director] * 2 + [plot])


def candidate_queries(movie):
    """Gather a modest candidate pool via related title keywords.

    OMDb search only indexes titles, so some searches may return no matches.
    These queries do not guarantee broad or globally best recommendations.
    """
    title_words = tokenize(movie.get("Title", ""))
    plot_words = tokenize(movie.get("Plot", ""))
    genre_words = tokenize(movie.get("Genre", "").replace(",", " "))
    stopwords = {"the", "and", "for", "with", "from", "that", "this", "into",
                 "who", "are", "was", "his", "her", "their", "movie", "film",
                 "story", "after", "when", "about"}
    terms = title_words[:2] + genre_words[:3] + plot_words[:12]
    unique = []
    for word in terms:
        w = word.lower()
        if w not in stopwords and len(w) >= 4 and w not in unique:
            unique.append(w)
    return unique[:10]


def recommend_movies(target, key, top_n=5):
    """Rank a discovered candidate pool by TF-IDF cosine similarity."""
    target_id = target.get("imdbID")
    found = {}
    for query in candidate_queries(target):
        for hit in search_movies(query, key, max_pages=1):
            imdb_id = hit.get("imdbID")
            if imdb_id and imdb_id != target_id and imdb_id not in found:
                found[imdb_id] = hit
            if len(found) >= MAX_CANDIDATES:
                break
        if len(found) >= MAX_CANDIDATES:
            break

    candidates = []
    for imdb_id in found:
        details = movie_details(imdb_id, key)
        if details.get("Type") != "movie":
            continue
        if not details.get("Plot") or details.get("Plot") == "N/A":
            continue
        candidates.append(details)

    if not candidates:
        return []

    documents = [content_text(target)] + [content_text(m) for m in candidates]
    if not documents[0].strip():
        return []
    try:
        vectors = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform(documents)
    except ValueError:
        return []
    similarities = cosine_similarity(vectors[0:1], vectors[1:]).ravel()
    ranked = sorted(zip(candidates, similarities), key=lambda pair: pair[1], reverse=True)
    return [(m, float(score)) for m, score in ranked[:top_n] if score > 0]


def show_movie(movie, score=None):
    title = movie.get("Title", "Unknown movie")
    year = movie.get("Year", "N/A")
    st.subheader(f"{title} ({year})")
    left, right = st.columns([1, 3])
    with left:
        poster = movie.get("Poster")
        if poster and poster != "N/A":
            st.image(poster, width=180)
    with right:
        if score is not None:
            st.caption(f"TF-IDF cosine similarity: {score:.2f} (relative similarity, not a rating)")
        st.write(f"**IMDb rating:** {movie.get('imdbRating', 'N/A')}")
        st.write(f"**Genre:** {movie.get('Genre', 'N/A')}")
        st.write(f"**Cast:** {movie.get('Actors', 'N/A')}")
        st.write(f"**Director:** {movie.get('Director', 'N/A')}")
        st.write(f"**Plot:** {movie.get('Plot', 'N/A')}")


st.set_page_config(page_title="Movie Search & Recommender", page_icon="🎬")
st.title("🎬 Movie Search & Recommendation System")
st.caption("Search OMDb movies and discover related titles using TF-IDF + cosine similarity.")
key = api_key()
if not key:
    st.error("Set OMDB_API_KEY in Streamlit secrets or an environment variable.")
    st.stop()

query = st.text_input("Enter a movie title", value="Inception")
if st.button("Search movies", type="primary"):
    if not query.strip():
        st.warning("Please enter a movie title.")
    else:
        with st.spinner("Searching OMDb..."):
            results = search_movies(query.strip(), key)
            exact = movie_by_title(query.strip(), key)
            if exact and exact.get("imdbID") not in {m.get("imdbID") for m in results}:
                results.insert(0, exact)
            st.session_state["results"] = results
            st.session_state.pop("recommendations", None)
            st.session_state.pop("selected_id", None)

results = st.session_state.get("results", [])
if results:
    choices = {f"{m.get('Title', 'Unknown')} ({m.get('Year', 'N/A')}) — {m['imdbID']}": m["imdbID"] for m in results}
    selected = st.selectbox("Choose a movie", choices, key="movie_selection")
    selected_id = choices[selected]
    details = movie_details(selected_id, key)
    if details:
        show_movie(details)
        if st.button("Recommend similar movies"):
            with st.spinner("Collecting candidates and comparing movie metadata..."):
                st.session_state["recommendations"] = recommend_movies(details, key)
                st.session_state["selected_id"] = selected_id

    if st.session_state.get("selected_id") == selected_id and "recommendations" in st.session_state:
        st.header("Movies you might like")
        recommendations = st.session_state["recommendations"]
        if recommendations:
            for movie, similarity in recommendations:
                show_movie(movie, similarity)
                st.divider()
        else:
            st.info("No suitable similar movies found in the limited OMDb search pool. Try another movie.")
elif "results" in st.session_state:
    st.warning("No matching movies found. Check spelling and try again.")

st.caption("Note: OMDb offers title search, not a complete recommendation catalog. Similarity results are limited to discoverable titles and are not personalized.")
