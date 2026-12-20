# Koha AI-Augmented Semantic Search (`koha-semantic-search`)

**Course:** CSE325 - Software Construction and Development (COMSATS University Islamabad)  
**Group 11:** Muhammad Usman (`FA23-BSE-082`), Rabia Tahir (`FA23-BSE-085`)  
**Tags:**
- `a3-final` — Assignment 3 Baseline (V1: linear 50/50 hybrid merge, `confidence_threshold=0.39`)
- `a4-final` — Assignment 4 Improved Version (V2: Title-Protected & Lead-Guarded Adaptive Hybrid Merge)

## Architecture
- `koha_ai/rules.py` — Deterministic business rules (validation, masking, output checks, hybrid merge, availability, reviewer role)
- `koha_ai/orchestrator.py` — Search workflow orchestration, fallback handling, and safe logging
- `koha_ai/catalog.py` — Read-only SQLite + FTS5 (BM25) access to Koha tables (`biblio`, `biblioitems`, `items`, `biblio_metadata`, `borrowers`)
- `koha_ai/semantic/` — `SemanticSearchAdapter`, `EmbeddingProvider` (`local`, `http`, `hash`), and `index_worker`
- `koha_ai/ai_store.py` — Persistence for `ai_search_result`, `ai_feedback`, `ai_event_log`, and librarian review queue
- `koha_ai/web.py` — Flask OPAC web interface and librarian review portal
- `embed_service.py` — Standalone HTTP embedding microservice

## Setup & Run Steps

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Download CISI dataset and prepare `all-MiniLM-L6-v2` ONNX model**
   ```bash
   python -m scripts.get_data
   ```

3. **Build the SQLite FTS5 catalogue & vector index (1,460 CISI records)**
   ```bash
   python -m scripts.build_catalogue
   ```

4. **Run the automated test suite (A3 regression + A4 new tests)**
   ```bash
   python -m pytest -v
   ```

5. **Run the Assignment 4 evaluation (V0 vs V1 vs V2 on 36 unseen test cases)**
   ```bash
   python -m scripts.evaluate_a4
   ```
   Outputs: `results/results_a4.csv` and charts in `results/charts/`.

6. **Run the web application (optional interactive demo)**
   ```bash
   cp .env.example .env
   python embed_service.py
   python -m koha_ai.web
   ```
