# Part 12: PostgreSQL persistence and Alembic migrations

Date: 2026-12-07. Status: implemented with mapper unit tests (`test_db_mappers.py`) and PostgreSQL DB integration tests (`pytest -m db` requires running local/Docker PostgreSQL). The persisted `jobs.type` contract stays `"agent3"`, and future `responses` persistence for the Review Response Intelligence Agent (Agent 4) is **Pending (not yet implemented)**.

## Schema diagram

```mermaid
erDiagram
  brands ||--o{ stores : owns
  brands ||--o{ brand_attributes : configures
  stores ||--o{ reviews : receives
  reviews ||--o| review_analyses : has
  reviews ||--o{ attribute_sentiments : extracts
  jobs ||--o{ review_analyses : produces

  brands {
    int id PK
    string name UK
  }
  stores {
    int id PK
    int brand_id FK
    string business_name
    string business_category
    string gbp_location_id
  }
  brand_attributes {
    int id PK
    int brand_id FK
    string attribute_id
    string name
    string category
    string parent_id
  }
  jobs {
    uuid id PK
    string type
    string status
    int total
    int succeeded
    int failed
    string input_filename
    text error
  }
  reviews {
    text review_id PK
    int store_id FK
    text review_text
    int star_rating
  }
  review_analyses {
    text review_id PK_FK
    uuid job_id FK
    string status
    string overall_sentiment
    float overall_confidence
    jsonb key_topics
  }
  attribute_sentiments {
    int id PK
    text review_id FK
    string attribute_id
    string sentiment
    float importance
  }
```

## Transaction and re-run rules
- **Modular repository layout**: `api/db/` separates `session.py`, `models.py`, `mappers.py`, `job_repository.py`, `review_repository.py`, `catalog_repository.py`, and `agent3_repository.py`, with `repositories.py` preserved as a compatibility facade.
- **Single-transaction persistence**: `get_session()` commits on success and rolls back on any error. `save_agent3_results` never commits internally; if any error occurs mid-save, the entire transaction rolls back so prior analyses and attribute sentiments stay intact.
- **Re-run replacement**: Re-running `save_agent3_results` for existing `review_id`s deletes old `attribute_sentiments` and `review_analyses` rows for those `review_id`s inside the same transaction and writes fresh results (`review_id` is assumed globally unique across brands/stores for this prototype).
- **Zero duplicated domain logic**: `add_brand_attribute` validates through `core.attributes.AttributeCatalog`, and `load_batch_for_export` reconstructs `BatchAnalysisResponse` through `core.aggregation` so Excel exports rebuild identically without calling Gemini.

## Interview line
"PostgreSQL persistence lives strictly in `api/db/` while keeping `core/` DB-free: `save_agent3_results` atomically replaces per-review analyses and attributes in one transaction, validates custom attributes via `AttributeCatalog`, and reconstructs full `BatchAnalysisResponse` exports without re-running Gemini."
