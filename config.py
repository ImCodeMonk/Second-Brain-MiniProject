"""Paths, model names, and pipeline thresholds. Anchored to the repo root."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent

load_dotenv(ROOT_DIR / ".env")

RAW_DIR = ROOT_DIR / "raw"
WIKI_DIR = ROOT_DIR / "wiki"
DATA_DIR = ROOT_DIR / "data"
PROMPTS_DIR = ROOT_DIR / "prompts"
STATIC_DIR = ROOT_DIR / "static"

GRAPH_PATH = DATA_DIR / "graph.json"
EMBEDDINGS_PATH = DATA_DIR / "embeddings.npz"

PARA_CATEGORIES = ("projects", "areas", "resources", "archives")

EMBED_MODEL = "all-MiniLM-L6-v2"
LINK_THRESHOLD = 0.55
LINK_TOP_K = 8
ASK_TOP_K = 5
GROQ_MODEL = "llama-3.1-8b-instant"

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
