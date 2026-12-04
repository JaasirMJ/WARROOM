# Architecture

Advisory only: nothing in this system taps, swipes, deploys or reads game memory.

```mermaid
flowchart LR
  U[User] -->|screenshot| S[POST /battle/scout]
  S --> IMG[images.py: streamed size limit, Pillow format check, pixel cap, EXIF, re-encode]
  IMG --> SC[Scout agent: forced tool use]
  SC --> SCAN[(scan store: PNG + base map + scout cost)]
  U -->|edit markers, army| A[POST /battle/analyze]
  SCAN --> PV[provenance.normalize: unchanged keeps source, edited -> manual/confirmed]
  A --> PV --> EX[ThreadPoolExecutor, MAX_CONCURRENT_RUNS]
  EX --> P[pipeline.run_battle]
  subgraph P [pipeline.run_battle]
    I[intake] --> V[validate_army]
    V --> T[Tactician] --> PA[validate_plan_against_army]
    PA -->|fail: feedback| T
    PA --> C[Critic: rule checks + LLM]
    C -->|revision_requested, max 2| T
    C --> RU[check_battle user rules] --> R[Chief Reviewer]
  end
  R --> REP[FinalReport + cost incl. scout]
  U -->|poll| RS[GET /runs/id, /events, /cost]
  U -->|override| O[POST /runs/id/override] --> EX
```

**Cost flow.** `/battle/scout` creates its own `CostTracker`; the summary is stored with the scan.
`/battle/analyze` with that `scan_id` seeds the run's tracker with the scout totals
(`includes_scout=true`). Every LLM call is pre-flighted against the worst case before it is sent.

**Layers.** `main.py` (FastAPI adapter) -> `service.py` (endpoint logic, executor) -> `pipeline.py`
-> `agents/*` -> `llm.py` (anthropic via forced tool use, or deterministic `mock`).
Village mode is pure code: `village/planner.py` then an independent `village/reviewer.py`.

**State.** Runs and scans are in memory and are lost when the backend restarts; the frontend must
handle 404 and ask for a re-upload. Rules and the override log are JSON files in `DATA_DIR`
(atomic, locked writes).
