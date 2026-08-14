# SecondSelf — Phase-wise Implementation Plan

This plan turns `architecture.md` and `SecondSelf_Your_Personal_AI_Second_Brain.md` into buildable phases. **Each phase has an exit gate.** Do not start the next phase until the previous gate is green. Use **real** notes, links, and files — not dummy lorem ipsum.

**Convention**

| Track | Phases | Maps to |
|-------|--------|---------|
| Setup | 0 | Scaffold |
| Implement | 1–5 | Weeks 1–4 product code |
| Local test | 6–7 | Acceptance on your machine |
| Ship | 8–9 | Public URL + final proof |

```text
Phase 0  Setup
Phase 1  Capture pipeline          → Week 1 Archivist
Phase 2  PARA classify             → Week 2.1 Librarian
Phase 3  Embeddings + auto-link    → Week 2.2 Librarian
Phase 4  Graph JSON + interactive UI → Week 3 Cartographer
Phase 5  RAG ask() + Streamlit app → Week 4.1–4.2 Oracle (local)
Phase 6  Pipeline local test
Phase 7  Product local test (graph + ask on real corpus)
Phase 8  Deploy public URL
Phase 9  Final E2E + README + GitHub
```

---

## Phase 0 — Setup

**Goal:** Empty but runnable repo: folders, config, secrets pattern, dependencies listed. No product logic yet.

**Depends on:** nothing.

### Tasks

- [ ] Create project root files and directories:
  - `raw/`, `wiki/projects/`, `wiki/areas/`, `wiki/resources/`, `wiki/archives/`
  - `data/`, `prompts/`, `static/`
  - Place `.gitkeep` in empty dirs so Git keeps them
- [ ] Add `config.py` with paths and defaults from architecture §9 (`RAW_DIR`, `WIKI_DIR`, `GRAPH_PATH`, `EMBED_MODEL`, `LINK_THRESHOLD=0.55`, `LINK_TOP_K=8`, `ASK_TOP_K=5`, `GROQ_MODEL`)
- [ ] Add `models.py` stubs: `Capture`, `WikiNote` dataclasses; YAML frontmatter load/save helpers (implement enough to round-trip an empty note, or leave methods as `NotImplemented` with signatures locked)
- [ ] Add `.env.example` with `GROQ_API_KEY=`
- [ ] Add `.gitignore`: `.env`, `__pycache__/`, `.venv/`, `*.pyc`, optional `raw/` if captures are private
- [ ] Add `requirements.txt` (unpinned first is fine; pin before Phase 8):
  - `python-dotenv`, `pyyaml`, `httpx`, `pypdf`, `groq`, `sentence-transformers`, `numpy`, `streamlit`
- [ ] Create `.venv`, install requirements
- [ ] Create Groq account, copy API key into local `.env` (never commit)
- [ ] Add `problemStatement.txt` (short copy of the product problem) if not already present
- [ ] Write a one-paragraph `README.md` placeholder (full README is Phase 9)

### Files

| Create | Role |
|--------|------|
| `config.py` | Paths, thresholds, model names |
| `models.py` | Shared Capture / WikiNote IO |
| `requirements.txt` | Deps |
| `.env.example`, `.gitignore` | Secrets hygiene |
| `raw/`, `wiki/**`, `data/`, `prompts/`, `static/` | Layout |

### Gate (must all pass)

- [ ] `python -c "import config; print(config.RAW_DIR)"` works inside the venv
- [ ] Folder tree matches architecture §5
- [ ] `.env` exists locally and is ignored by Git
- [ ] `GROQ_API_KEY` is set (used from Phase 2)

**Badge:** none (foundation)

---

## Phase 1 — Capture pipeline (Archivist)

**Goal:** One command captures a note, a URL, or a file into `raw/` with timestamp + UUID. Populate **10+ real** items.

**Depends on:** Phase 0.

**Non-goals:** LLM, wiki writes, graph, Streamlit.

### Tasks

- [ ] Implement `Capture` in `models.py`: `id` (UUID), `captured_at` (timezone-aware ISO-8601), `type` ∈ `note | link | file`, `source`, optional `url` / `original_filename`, body text
- [ ] Filename: `{ISO8601_compact}_{uuid8}.{ext}` (architecture §6.1)
- [ ] Implement `capture.py` CLI:
  - `python capture.py "free text"`
  - `python capture.py --url https://...`
  - `python capture.py --file path`
- [ ] Notes: write markdown with YAML frontmatter + raw body
- [ ] URLs: always persist the URL; best-effort fetch title/snippet with timeout; **capture still succeeds if fetch fails**
- [ ] Files: copy bytes into `raw/`; sidecar `.meta.md` (or equivalent) for metadata + extracted text (`txt`/`md`/`pdf` via `pypdf`); if extraction fails, metadata-only
- [ ] Print `id` and path on success
- [ ] Capture **10+ real** scattered items (mix of notes, at least one URL, at least one file)

### Commands

```text
python capture.py "an idea from your actual life"
python capture.py --url https://example.com/article-you-care-about
python capture.py --file ./some-real.pdf
```

### Gate (Week 1 acceptance)

- [ ] `raw/` and `wiki/` exist
- [ ] One command path works for note **and** link **and** file
- [ ] Every capture has timestamp + unique ID
- [ ] 10+ real items in `raw/`
- [ ] Re-running capture never overwrites an older file (always new UUID)

**Badge:** The Archivist

---

## Phase 2 — Auto-classify (Sorting Hat / Librarian 2.1)

**Goal:** Any raw capture → PARA category + tags + one-line summary → wiki markdown. Do not delete raw.

**Depends on:** Phase 1 corpus.

### Tasks

- [ ] Write `prompts/classify.txt`: PARA definitions (architecture §7.2 table), JSON-only output, no markdown fences
- [ ] Groq client helper (small function in `classify.py` or `llm.py`): model from `config.GROQ_MODEL`, key from env
- [ ] Truncate payload (~8k tokens worth of text); include `type` and `url` when present
- [ ] Validate JSON schema: `title`, `category` ∈ `{projects, areas, resources, archives}`, `tags[]`, `summary`
- [ ] Invalid JSON: retry once (“fix this JSON”); then fallback `category=resources`, tag `unclassified`, log warning
- [ ] Write `wiki/{category}/{slug}-{id8}.md` with frontmatter (`id`, `raw_id`, `raw_path`, `title`, `category`, `tags`, `summary`, `created_at`, `updated_at`, `links: []`)
- [ ] CLI: `python classify.py --all` (skip raw ids that already have a wiki page) and `python classify.py --id <uuid>`
- [ ] Idempotent: re-classify overwrites the wiki page for that id, does not duplicate files
- [ ] Run on **all** Phase 1 captures; add more real captures if needed so you are heading toward 15+ for Phase 3

### Gate

- [ ] Any raw capture produces category + tags + summary automatically
- [ ] PARA folders contain real notes (not a single bucket unless the LLM honestly put them there — spot-check 5 notes)
- [ ] Raw files unchanged
- [ ] Missing/invalid Groq key fails loudly (no fake wiki pages)

**Badge:** partial Librarian (complete in Phase 3)

---

## Phase 3 — Embeddings and auto-link (Connect the Dots / Librarian 2.2)

**Goal:** Local embeddings; related wiki notes auto-linked. Corpus ≥ **15 real** wiki notes.

**Depends on:** Phase 2 wiki.

### Tasks

- [ ] Load embeddable text per note: title + summary + body (truncated)
- [ ] Embed with `sentence-transformers` / `all-MiniLM-L6-v2` in batches of 8–16
- [ ] Cache `data/embeddings.npz` (or JSON) keyed by note id + `content_hash`; skip unchanged notes
- [ ] Cosine similarity; link if `sim >= LINK_THRESHOLD` (0.55); cap `LINK_TOP_K` (8) per note
- [ ] No self-links; `sim >= 0.95` still one edge (`reason: duplicate` optional)
- [ ] Store undirected pairs once (`source < target` lexicographically) in memory; write both notes’ `links:` and `## Related`
- [ ] Keep `[[wikilinks]]` (or markdown links to sibling files) in sync with `links:`
- [ ] CLI: `python link.py` (full rebuild of links is OK if idempotent)
- [ ] Grow corpus to **15+** real items (capture extra → classify → link)

### Gate (Week 2 acceptance)

- [ ] Embeddings exist per note
- [ ] Related notes auto-linked with **no manual tagging**
- [ ] 15+ organized wiki notes
- [ ] Re-running `link.py` does not explode link lists (top-k cap holds)

**Badge:** The Librarian

---

## Phase 4 — Graph model and living brain (Cartographer)

**Goal:** `data/graph.json` from wiki; interactive force-directed graph (hover, drag, zoom) on **real** notes.

**Depends on:** Phase 3 linked wiki.

### Tasks

#### 4.1 Data

- [ ] `build_graph.py`: every wiki note → node (`id`, `label`, `category`, `tags`, `summary`, `preview` ~400 chars, `path`)
- [ ] Every relationship → edge (`source`, `target`, `weight`, `reason`)
- [ ] `generated_at` ISO-8601; write `data/graph.json` (architecture also allows repo-root `graph.json` — prefer `data/graph.json` and copy/symlink if a host expects the brief’s name)
- [ ] Node count equals wiki note count

#### 4.2 UI

- [ ] `static/graph.html` using **vis-network** or **Cytoscape.js**
- [ ] Load JSON (Streamlit will inject; for this phase a standalone HTML that fetches/embeds JSON is enough to demo)
- [ ] Force-directed layout; drag; zoom; hover tooltip = title + summary + preview
- [ ] Sanitize tooltip text (no raw HTML from notes)
- [ ] Node group/color by PARA; optional size by degree; keep animation light (CPU on free hosts)
- [ ] Empty-graph state if JSON has zero nodes

### Gate (Week 3 acceptance)

- [ ] Script exports clean JSON
- [ ] Interactive graph renders from that JSON
- [ ] Hover reveals note content
- [ ] Drag + zoom work
- [ ] Built from real notes, not dummy data

**Badge:** The Cartographer

---

## Phase 5 — Ask + Streamlit product (Oracle, local)

**Goal:** `ask()` RAG over your wiki; one Streamlit app with graph + search bar. Deploy is **Phase 8**.

**Depends on:** Phase 4 graph + Phase 3 embeddings.

### Tasks

#### 5.1 `ask.py`

- [ ] Write `prompts/ask.txt`: answer **only** from provided notes; if insufficient, say so; cite titles
- [ ] `ask(question) -> {answer, sources: [{id, title, path, score}]}`
- [ ] Embed question with the same MiniLM model; cosine vs cached note vectors; `ASK_TOP_K=5`
- [ ] Optional 1-hop expansion via `graph.json` edges if under token budget
- [ ] Truncate passages; Groq synthesizes; on 429/outage return error — **never invent an answer**
- [ ] CLI: `python ask.py "a real question about your notes"`

#### 5.2 `app.py`

- [ ] Streamlit tabs/pages: **Brain** (embed `static/graph.html` + `graph.json`), **Ask** (text input → `ask()` → answer + source expanders)
- [ ] Optional **Capture** tab calling capture helpers; label as local/session-only
- [ ] Local **Rebuild** button: classify new raw → link → `build_graph.py` (nice-to-have, not a Week 4 must)
- [ ] Empty wiki / missing graph: friendly message
- [ ] Simple Ask rate limit in session state (prepare for public URL)

### Gate (Week 4 local)

- [ ] `ask()` answers from **your** notes with citations
- [ ] One Streamlit app contains graph **and** search
- [ ] `streamlit run app.py` works locally

**Badge:** The Oracle (local); public URL in Phase 8

---

## Phase 6 — Local test: capture → wiki pipeline

**Goal:** Prove the **write path** on a real corpus without the UI.

**Depends on:** Phases 1–3 (Phase 4–5 may exist; this phase does not require deploy).

### Test script (manual checklist)

- [ ] Fresh capture of one new **note**, one **URL**, one **file**
- [ ] `classify.py --all` creates exactly one new wiki page per new raw id
- [ ] PARA category is plausible (human spot-check)
- [ ] `link.py` adds Related entries; no self-links
- [ ] `build_graph.py`: `len(nodes) ==` number of wiki notes; edges ⊆ wiki ids
- [ ] Idempotence: run classify/link/graph twice; no duplicate wiki files; graph node count stable
- [ ] Failure injection: unset `GROQ_API_KEY` → classify/ask fail clearly
- [ ] Binary with no extractable text still produces a wiki stub from metadata

### Gate

- [ ] End-to-end **capture → classify → link → graph** verified on disk
- [ ] 15+ real wiki notes still intact

---

## Phase 7 — Local test: living brain + Oracle

**Goal:** Prove the **read path**: graph UX and grounded Q&A.

**Depends on:** Phases 4–6.

### Test script

- [ ] Open graph (standalone HTML or Streamlit Brain tab)
- [ ] Hover a high-degree node; preview matches wiki content
- [ ] Drag a node; pinch/scroll zoom
- [ ] Ask 5 **real** questions you know the answers to (facts that exist in your notes)
- [ ] Each answer cites at least one real source path; hallucinated titles = fail
- [ ] Ask something **absent** from the wiki → model admits it does not know
- [ ] Empty-index behavior: temporarily point at empty `wiki/` (or mock) → no crash

### Gate

- [ ] Graph + ask both work locally on the real corpus
- [ ] Grounding rule holds for the “unknown” question

---

## Phase 8 — Deploy public URL

**Goal:** Hosted Streamlit (Community Cloud or Hugging Face Spaces) with a URL anyone can open.

**Depends on:** Phase 7 green.

### Tasks

- [ ] Pin versions in `requirements.txt` from a working local freeze (`pip freeze` curated — do not dump the entire venv blindly if it includes unrelated packages)
- [ ] Confirm `.gitignore` excludes `.env`; wiki (and `data/graph.json` + embedding cache) **are** committed if they are what the public app should show
- [ ] Do **not** commit `GROQ_API_KEY`; set it in the platform secrets UI
- [ ] Do **not** deploy secrets inside `raw/` if that folder is sensitive; public app is read + graph + ask (architecture §10)
- [ ] README note: wiki on a public URL is **publication**
- [ ] Create Streamlit Cloud or HF Space; point at `app.py`
- [ ] First load: expect MiniLM download delay; document it
- [ ] Verify public graph hover + ask from a **second** browser / incognito

### Gate (Week 4 deploy)

- [ ] Live public URL
- [ ] Graph and Ask both work on that URL
- [ ] API key not visible in the repo

---

## Phase 9 — Final E2E, README, GitHub

**Goal:** Project-level deliverables from the brief.

**Depends on:** Phase 8.

### Tasks

- [ ] Full flow one more time **locally**: capture → classify → link → graph → ask, then redeploy or confirm hosted wiki still matches (if you added notes, commit and redeploy)
- [ ] README: what it is, setup (venv, `.env`, Groq), CLI cheatsheet, how to run Streamlit, deploy notes, privacy warning, public URL
- [ ] Push public GitHub repo
- [ ] Record: repo URL, live app URL, badge list (Archivist, Librarian, Cartographer, Oracle)

### Gate (final deliverables)

- [ ] Public GitHub repo with clean README + setup
- [ ] Live URL: interactive graph + ask-your-brain, both working
- [ ] E2E verified: capture → classify → link → graph → ask
- [ ] All four weekly milestones complete

---

## Mapping: weeks ↔ phases ↔ files

| Week | Badge | Phases | Primary files |
|------|--------|--------|----------------|
| — | Setup | 0 | `config.py`, `models.py`, dirs, `requirements.txt` |
| 1 | Archivist | 1 | `capture.py`, `raw/` |
| 2 | Librarian | 2, 3 | `classify.py`, `link.py`, `prompts/classify.txt`, `wiki/` |
| 3 | Cartographer | 4 | `build_graph.py`, `data/graph.json`, `static/graph.html` |
| 4 | Oracle | 5, 8, 9 | `ask.py`, `app.py`, `prompts/ask.txt` |
| — | Quality | 6, 7 | checklists above |

Cursor build order from the brief, aligned:

1. Phase 0 scaffold  
2. Phase 1 `capture.py`  
3. Phase 2 `classify.py`  
4. Phase 3 `link.py`  
5. Phase 4.1 `build_graph.py`  
6. Phase 4.2 graph render  
7. Phase 5.1 `ask.py`  
8. Phase 5.2 `app.py`  
9. Phase 8 deploy  
10. Phase 9 README + GitHub  

---

## Implementation rules (every phase)

1. **CLI before UI** — capture/classify/link/graph/ask must work without Streamlit until Phase 5.
2. **One frontmatter parser** — only `models.py` reads/writes YAML on notes.
3. **Idempotent derived steps** — classify/link/graph may overwrite derived artifacts; never duplicate captures.
4. **Real data** — gates that say “10+” / “15+” mean your actual information.
5. **Secrets** — Groq key in env only.
6. **Out of scope** (do not pull into Phases 1–9): auth, Pinecone/Chroma, mobile apps, multi-user.

---

## Suggested next action

Implement **Phase 0** exactly as listed, then stop and confirm the Phase 0 gate before Phase 1.
