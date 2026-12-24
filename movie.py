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


def show_movie(movie, compact=False):
    title = movie.get("Title", "Unknown movie")
    year = movie.get("Year", "N/A")
    poster = movie.get("Poster")
    rating = movie.get("imdbRating", "N/A")
    genre = movie.get("Genre", "N/A")
    with st.container(border=True):
        if compact:
            if poster and poster != "N/A":
                st.image(poster, use_container_width=True)
            st.markdown(f"**{title} ({year})**")
            st.caption(f"⭐ {rating} / 10  ·  {genre}")
            with st.expander("Movie details"):
                st.write(movie.get("Plot", "N/A"))
                st.write(f"**Cast:** {movie.get('Actors', 'N/A')}")
                st.write(f"**Director:** {movie.get('Director', 'N/A')}")
        else:
            left, right = st.columns([1, 2.5], gap="large")
            with left:
                if poster and poster != "N/A":
                    st.image(poster, use_container_width=True)
            with right:
                st.caption("SELECTED MOVIE")
                st.header(f"{title} ({year})")
                st.markdown(f":orange-background[⭐ IMDb {rating}/10]")
                st.markdown(" ".join(f":gray-background[{g.strip()}]" for g in genre.split(",")))
                st.write(movie.get("Plot", "N/A"))
                st.caption("DIRECTOR")
                st.write(movie.get("Director", "N/A"))
                st.caption("CAST")
                st.write(movie.get("Actors", "N/A"))


st.set_page_config(page_title="Movie Search & Recommender", page_icon="🎬", layout="wide")
st.markdown("""
<style>
.stApp {background: #101116; color: #f5f5f5;}
.block-container {max-width: 1150px; padding-top: 3rem; padding-bottom: 3rem;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 16px;}
.stButton button {border-radius: 10px; font-weight: 600;}
.stButton button[kind="primary"] {background: #e50914; color: white; border: none;}
[data-testid="stImage"] img {border-radius: 10px;}
</style>
""", unsafe_allow_html=True)
st.title("🎬 Movie Explorer")
st.caption("Find your next favorite movie.")
key = api_key()
if not key:
    st.error("Set OMDB_API_KEY in Streamlit secrets or an environment variable.")
    st.stop()

with st.form("movie_search", border=False):
    search_col, button_col = st.columns([5, 1], vertical_alignment="bottom")
    with search_col:
        query = st.text_input("Movie title", placeholder="Search for a movie...", value="Inception")
    with button_col:
        submitted = st.form_submit_button("Search", type="primary", use_container_width=True)
if submitted:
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
    choices = {m["imdbID"]: f"{m.get('Title', 'Unknown')} ({m.get('Year', 'N/A')})" for m in results}
    selected_id = st.selectbox("Choose a movie", list(choices), format_func=lambda imdb_id: choices[imdb_id], key="movie_selection")
    details = movie_details(selected_id, key)
    if details:
        show_movie(details)
        if st.button("Recommend Similar Movies", type="primary", use_container_width=True):
            with st.spinner("Finding movies you might enjoy..."):
                st.session_state["recommendations"] = recommend_movies(details, key)
                st.session_state["selected_id"] = selected_id

    if st.session_state.get("selected_id") == selected_id and "recommendations" in st.session_state:
        st.header("Movies you might like")
        recommendations = st.session_state["recommendations"]
        if recommendations:
            columns = st.columns(min(5, len(recommendations)), gap="medium")
            for column, (movie, _) in zip(columns, recommendations):
                with column:
                    show_movie(movie, compact=True)
        else:
            st.info("No suitable similar movies found in the limited OMDb search pool. Try another movie.")
elif "results" in st.session_state:
    st.warning("No matching movies found. Check spelling and try again.")

st.caption("Movie information provided by OMDb. Recommendations are based on available movie information.")
