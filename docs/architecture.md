# SecondSelf — Architecture

SecondSelf is a personal knowledge system: capture anything, let AI file and link it, explore it as a live graph, and ask questions that are answered only from your notes. This document describes **how** the system is built — components, data contracts, pipelines, and deployment — so implementation can follow it week by week.

---

## 1. Problem and product shape

Notes apps fail at retrieval. SecondSelf is not a notes UI and not a generic chatbot. It is a **self-organizing corpus** with four capabilities:

1. **Capture** — one command lands a note, URL, or file into a durable store.
2. **Organize** — an LLM classifies with PARA (Projects, Areas, Resources, Archives), tags, and summarizes; embeddings auto-link related notes.
3. **See** — notes and links become a force-directed graph you can hover, drag, and zoom.
4. **Ask** — retrieval-augmented generation (RAG) answers in plain English from *your* wiki, then the whole product ships as one Streamlit app on a public URL.

**Constraint from the brief:** each week is self-contained; each week's output is the next week's input; use **real** captures, not dummy data.

---

## 2. Design principles

| Principle | Implication |
|-----------|-------------|
| File-first | `raw/` and `wiki/` are the source of truth. No required database for v1. |
| Idempotent pipelines | Re-running classify/link/graph on the same corpus must be safe (overwrite derived artifacts, never silently duplicate captures). |
| Local-first compute where free | Embeddings via `sentence-transformers` on CPU. LLM via Groq (Llama 3) for classify + answer synthesis. |
| Derived vs source | `graph.json`, embedding caches, and Streamlit views are **derived**. Never treat them as canonical over wiki markdown. |
| Thin UI | Streamlit composes existing Python functions (`ask()`, graph JSON). Capture/classify/link stay CLI-runnable without the UI. |
| Privacy-aware public deploy | A public URL must not leak `raw/` secrets, API keys, or unpublished captures. Wiki content on a public app is a product decision (see §11). |

---

## 3. System context

```text
┌─────────────┐     CLI / Streamlit      ┌──────────────────────────────────┐
│  You        │ ───────────────────────► │  SecondSelf (Python)             │
│  notes,     │                          │  capture → classify → link       │
│  links,     │                          │  → graph → ask                   │
│  files      │ ◄── graph + answers ───  │                                  │
└─────────────┘                          └───────────┬──────────────────────┘
                                                     │
                          ┌──────────────────────────┼──────────────────────┐
                          ▼                          ▼                      ▼
                   ┌────────────┐            ┌─────────────┐        ┌─────────────┐
                   │ Local FS   │            │ Groq API    │        │ HF /        │
                   │ raw/, wiki/│            │ Llama 3     │        │ Streamlit   │
                   │ graph.json │            │ classify +  │        │ Cloud       │
                   │ .cache/    │            │ synthesize  │        │ public URL  │
                   └────────────┘            └─────────────┘        └─────────────┘
                          ▲
                          │ sentence-transformers (local)
                   ┌────────────┐
                   │ Embedding  │
                   │ model      │
                   └────────────┘
```

**Actors**

- **Owner (you):** captures, reviews wiki, asks questions, deploys.
- **Groq:** classification JSON + RAG synthesis. No long-term storage of your notes on Groq beyond API request/response.
- **Hosting platform:** serves Streamlit; must receive only what you intend to publish (typically `wiki/` + `graph.json` + embedding index, not secrets).

---

## 4. Logical architecture (layers)

```text
┌─────────────────────────────────────────────────────────────┐
│ Presentation                                                │
│   app.py  — Streamlit: graph canvas + ask bar + capture UI  │
└───────────────────────────────┬─────────────────────────────┘
                                │ calls
┌───────────────────────────────▼─────────────────────────────┐
│ Application services (pure-ish Python, CLI-friendly)        │
│   capture.py   classify.py   link.py   build_graph.py       │
│   ask.py                                                    │
└───────────────────────────────┬─────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────┐
│ Domain                                                      │
│   Capture, WikiNote, PARA category, Link, Graph, RAGAnswer  │
└───────────────────────────────┬─────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────┐
│ Infrastructure                                              │
│   filesystem (raw/, wiki/), JSON graph, embedding cache     │
│   Groq client, sentence-transformers, vis-network/Cytoscape │
└─────────────────────────────────────────────────────────────┘
```

Keep **domain types** in a small shared module (recommended: `models.py` or `secondself/models.py`) so scripts do not parse YAML frontmatter in five different ways.

---

## 5. Repository layout (target)

The brief’s suggested tree is the public contract. Architecture adds a few files that prevent spaghetti without changing the weekly story.

```text
secondself/
├── raw/                      # immutable captures (Week 1)
├── wiki/                     # classified, linked markdown (Week 2+)
│   ├── projects/
│   ├── areas/
│   ├── resources/
│   └── archives/
├── data/
│   ├── graph.json            # derived graph (Week 3)
│   └── embeddings.npz        # optional cache of note_id → vector
├── capture.py
├── classify.py
├── link.py
├── build_graph.py
├── ask.py
├── app.py
├── models.py                 # Capture / WikiNote dataclasses + IO
├── config.py                 # paths, thresholds, model names
├── prompts/                  # classify + ask system prompts
│   ├── classify.txt
│   └── ask.txt
├── static/                   # graph HTML/JS for Streamlit components
│   └── graph.html
├── requirements.txt
├── .env.example              # GROQ_API_KEY=  (never commit .env)
├── .gitignore
└── README.md
```

If you prefer zero extra files, fold `models.py` / `config.py` into the scripts — but **one parser for frontmatter** is non-negotiable.

---

## 6. Data architecture

### 6.1 Capture record (`raw/`)

Every capture is **append-only**. Filename and body both carry identity.

**Filename pattern**

```text
{ISO8601_compact}_{uuid8}.{ext}
```

Example: `20260813T143055_a3f91c2e.md` or `.txt`, `.pdf`, `.png` for files.

**Markdown / text body (notes and URLs)**

```markdown
---
id: a3f91c2e-7b1d-4c0a-9e2f-1a2b3c4d5e6f
captured_at: 2026-08-13T14:30:55+05:30
type: note | link | file
source: cli | streamlit
original_filename: optional-for-files.pdf
url: optional-for-links
---

<raw user content>
```

**Files:** copy the binary into `raw/` with the same id/timestamp naming; a sidecar `.meta.md` (or YAML next to the file) holds metadata and extracted text when possible.

**Invariants**

- `id` is a UUID; unique across the corpus.
- `captured_at` is timezone-aware ISO-8601.
- Raw files are never rewritten by classify/link. Classification writes **new** wiki pages that **point back** to `raw_id`.

### 6.2 Wiki note (`wiki/`)

One note per capture after classification. Path encodes PARA:

```text
wiki/{category}/{slug}-{id8}.md
```

`category` ∈ `projects | areas | resources | archives`.

**Frontmatter**

```yaml
id: <same uuid as capture>
raw_id: <same>
raw_path: raw/...
title: <short title>
category: resources
tags: [llm, embeddings]
summary: <one line>
created_at: <from capture>
updated_at: <last classify/link run>
links: [<peer note ids>]
embedding_model: all-MiniLM-L6-v2
```

**Body**

```markdown
# {title}

{summary}

## Content

{normalized / extracted text}

## Related

- [[{title of related}]]  # or markdown links to sibling files
```

Wiki-style `[[wikilinks]]` plus `links:` in frontmatter stay in sync. `link.py` owns both.

### 6.3 Graph (`data/graph.json`)

Derived, regenerable from wiki.

```json
{
  "generated_at": "ISO-8601",
  "nodes": [
    {
      "id": "uuid",
      "label": "title",
      "category": "resources",
      "tags": ["llm"],
      "summary": "...",
      "preview": "first ~400 chars of body",
      "path": "wiki/resources/...."
    }
  ],
  "edges": [
    {
      "source": "uuid-a",
      "target": "uuid-b",
      "weight": 0.82,
      "reason": "embedding"
    }
  ]
}
```

Undirected similarity links are stored once (`source < target` lexicographically) to avoid duplicate edges in the viz.

### 6.4 Embedding store

- **Compute:** `sentence-transformers` (`all-MiniLM-L6-v2` recommended: small, CPU-friendly, 384-d).
- **Cache:** `data/embeddings.npz` or a JSON map `{id: [float, ...]}`.
- **Invalidation:** recompute when note body hash changes (store `content_hash` in cache sidecar).

---

## 7. Component design

### 7.1 `capture.py` — The Archivist

**CLI**

```text
python capture.py "free text note"
python capture.py --url https://example.com
python capture.py --file ./paper.pdf
```

**Behavior**

| Input | Handling |
|-------|----------|
| Note (string) | Write markdown capture with `type: note`. |
| URL | Store URL + optional fetched title/snippet (best-effort; timeout; never fail the capture if fetch fails). |
| File | Copy bytes; extract text for pdf/txt/md when libraries allow; otherwise metadata-only + path. |

**Outputs:** file(s) under `raw/`. Print `id` and path.

**Non-goals (Week 1):** no LLM, no wiki, no graph.

### 7.2 `classify.py` — Sorting Hat

**Input:** one raw capture or `--all` unmatched raw ids.

**LLM contract (Groq / Llama 3)**

- System prompt: PARA definitions + JSON-only response.
- User payload: truncated raw text (cap ~8k tokens) + type/url.

**Expected JSON**

```json
{
  "title": "string",
  "category": "projects|areas|resources|archives",
  "tags": ["kebab-or-lowercase"],
  "summary": "one sentence"
}
```

Validate with a schema. On invalid JSON: retry once with a “fix this JSON” prompt; then fall back to `resources` + tag `unclassified` and log.

**Output:** wiki markdown at `wiki/{category}/...`. Do not delete raw.

**PARA mapping (product rules)**

| Category | Use when |
|----------|----------|
| Projects | Time-bounded outcome with an end (ship SecondSelf, exam, trip). |
| Areas | Ongoing responsibility (health, career, finance). |
| Resources | Topics and reference material (articles, papers, how-tos). |
| Archives | Inactive / completed / cold storage. |

### 7.3 `link.py` — Connect the Dots

**Algorithm**

1. Load all wiki notes’ embeddable text (title + summary + body, truncated).
2. Embed (batch). Write/update cache.
3. For each note, cosine similarity vs others.
4. If `sim >= LINK_THRESHOLD` (start at **0.55**, tune on real corpus), add undirected link.
5. Cap **top-k** (e.g. 8) per note to avoid hairball graphs.
6. Rewrite `links:` and `## Related` sections.

**Do not** link a note only to itself. Skip near-duplicates (`sim >= 0.95`) as “same item” — still one edge, optional `reason: duplicate`.

### 7.4 `build_graph.py` — Cartographer data

Read wiki → emit `data/graph.json`. Node color/group = PARA category (consumed by the front-end). Edge `weight` = similarity.

### 7.5 Graph UI

- **Library:** vis-network (Streamlit-friendly via `components.html`) or Cytoscape.js.
- **Behaviors:** force-directed layout, drag, zoom, hover tooltip = title + summary + preview.
- **Styling:** nodes “alive” via subtle size by degree or a slow pulse in CSS/JS — keep it light for Streamlit Cloud CPU.

### 7.6 `ask.py` — Oracle (RAG)

```text
question
   → embed question
   → top-k wiki notes by cosine sim (k=5 default)
   → optional 1-hop expansion via graph edges (add neighbors if still under token budget)
   → prompt LLM with question + retrieved passages + citation ids
   → return {answer, sources: [{id, title, path, score}]}
```

**Grounding rule:** the system prompt must say: answer only from provided notes; if insufficient, say so. Cite note titles.

**CLI:** `python ask.py "What did I save about PARA?"`

### 7.7 `app.py` — Single product surface

Streamlit pages or tabs:

1. **Brain** — interactive graph from `graph.json`.
2. **Ask** — text input → `ask()` → answer + source expanders.
3. **Capture** (optional in Week 4) — text/url/file uploader calling `capture.py` functions; on Cloud, writes may be ephemeral unless persisted (see §10).

Locally, expose a “Rebuild wiki / graph” button that runs classify → link → build_graph for new raw items.

---

## 8. End-to-end sequences

### 8.1 Capture → wiki

```text
User  → capture.py → raw/{ts}_{id}.md
User  → classify.py → Groq JSON → wiki/{para}/{slug}-{id}.md
User  → link.py → embeddings → update wiki frontmatter + Related
User  → build_graph.py → data/graph.json
```

### 8.2 Ask

```text
User question
  → ask.embed(q)
  → cosine(q, cached note vectors)
  → select top-k passages
  → Groq chat completion
  → Answer + sources in Streamlit
```

---

## 9. Configuration

`config.py` / env:

| Key | Default | Role |
|-----|---------|------|
| `RAW_DIR` | `raw/` | Captures |
| `WIKI_DIR` | `wiki/` | Notes |
| `GRAPH_PATH` | `data/graph.json` | Viz |
| `EMBED_MODEL` | `all-MiniLM-L6-v2` | Local embeddings |
| `LINK_THRESHOLD` | `0.55` | Auto-link cutoff |
| `LINK_TOP_K` | `8` | Max neighbors |
| `ASK_TOP_K` | `5` | RAG retrieval |
| `GROQ_MODEL` | e.g. `llama-3.1-8b-instant` | Classify + ask |
| `GROQ_API_KEY` | env only | Secret |

---

## 10. Deployment architecture

**Targets:** Streamlit Community Cloud or Hugging Face Spaces (free).

**What ships in the deploy artifact**

- Application code (`*.py`, `static/`, `requirements.txt`)
- `wiki/` + `data/graph.json` + embedding cache (so Ask and graph work without re-embedding on every boot)
- **Not** `.env`; set `GROQ_API_KEY` in the platform secrets UI

**Cold start:** first `sentence-transformers` download is slow on free hosts. Pin the model; consider committing nothing huge; document first-load wait. Alternative: precompute embeddings in CI/local and deploy only the cache (still need the model in `ask.py` to embed *questions* unless you call a remote embed API — v1 keeps question embedding local).

**Filesystem on Streamlit Cloud:** the repo is read-mostly. New captures from the public UI will not persist across restarts unless you add external storage. Architecture for the 4-week product:

- **Authoritative captures** happen locally (CLI) and are committed or synced before deploy.
- Public app is **read + ask + graph**. Capture in the UI is optional and documented as session-local.

**Python deps (indicative)**

```text
streamlit
groq
sentence-transformers
numpy
pyyaml
python-dotenv
pypdf          # optional file text
httpx          # optional URL fetch
```

Keep `requirements.txt` pinned enough to reproduce.

---

## 11. Security and privacy

- Never commit API keys. `.gitignore` `.env`, `__pycache__/`, maybe `raw/` if captures are sensitive.
- Public URL + personal notes = **publication**. README must state that wiki content is visible to anyone with the link.
- Sanitize HTML in hover previews (no raw HTML from notes inside vis-network tooltips).
- Truncate LLM payloads; do not send entire PDFs blindly.
- Rate-limit Ask in the public app (simple session counter) so a shared URL cannot drain Groq quota.

---

## 12. Failure modes (architecture-level)

| Failure | Handling |
|---------|----------|
| Groq down / 429 | Classify: queue raw as pending; Ask: show error, do not fake an answer. |
| Invalid LLM JSON | Retry + fallback category `resources`. |
| Empty wiki | Graph empty state; Ask explains nothing is indexed. |
| Embedding OOM | Batch size 8–16; MiniLM only. |
| Duplicate capture | New UUID always; near-dup links via high similarity. |
| File with no text | Wiki note = filename + type; classify from metadata. |
| Circular wikilinks | Graph allows undirected cycles; layout must not assume DAG. |

Detailed corner cases belong in `edge-case.md` (later).

---

## 13. Testing strategy (maps to weekly acceptance)

| Week | Proof |
|------|--------|
| 1 | 10+ real `raw/` items; CLI handles note, URL, file; each has id + timestamp. |
| 2 | 15+ wiki notes; PARA folders; tags/summaries present; Related links exist without manual tagging. |
| 3 | `graph.json` node count = wiki notes; UI hover/drag/zoom on real data. |
| 4 | `ask()` cites real notes; Streamlit has graph + search; public URL loads both. |

Prefer a `tests/` folder with fixtures later; the brief’s bar is **manual on real data**.

---

## 14. Implementation mapping (4 weeks)

| Week | Badge | Architecture slices |
|------|--------|---------------------|
| 1 | Archivist | dirs, `models.Capture`, `capture.py`, `raw/` |
| 2 | Librarian | Groq classify, PARA paths, embeddings, `link.py` |
| 3 | Cartographer | `build_graph.py`, vis-network/Cytoscape, hover |
| 4 | Oracle | `ask.py` RAG, `app.py`, secrets, public deploy |

Build order matches the brief: scaffold → capture → classify → link → graph JSON → viz → ask → Streamlit → deploy → README.

---

## 15. Out of scope for this version

- Multi-user auth and private hosted brains
- Real-time collaboration
- Vector DB (Pinecone, Chroma) — local arrays are enough at tens–hundreds of notes
- Fine-tuned personal models
- Mobile apps / browser extensions (capture stays CLI + optional Streamlit)

These can sit behind the same `raw/` + `wiki/` contracts later.

---

## 16. Success definition

The architecture is successful when a stranger with the public URL can **see** your knowledge graph and **ask** a question that comes back grounded in notes you actually captured — and you can still capture the next item with one local command without opening the UI.
