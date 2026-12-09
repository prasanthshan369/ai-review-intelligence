# Frontend Step 7: Brand Settings & Custom Attribute Catalog

Date: 2026-12-07. Status: implemented (`pytest -q`, `pytest -m db`, `mypy core api`, `ruff check .`, `npm run lint`, `npm run typecheck`, `npm test`, and `npm run build` pass; live browser walkthrough not executed).

> **Update 2026-12-09:** the brand name is now a dropdown of existing brands (collected from stored replies, `useKnownBrands`) plus **+ New brand**; the page opens on the most recently used brand and no longer uses `localStorage`. The category filter is hidden when the brand's category can be inferred from its custom attributes. The **Brand Voice & Replies** tab (`BrandVoiceForm.tsx`, `features/brands/voice/`) offers tone and language dropdowns (Auto-detect = empty), guideline suggestion chips, add/remove chips for vocabulary and avoid phrases, a similarity slider (Strict 0.80, Balanced = server default 0.85, Relaxed 0.90; lower = stricter; custom saved values are kept), an auto-approve switch, a static example reply (no AI call), and unsaved-changes / Saved feedback. The flow below describes the original typed brand input.

## Flow (`BrandSettingsPage` -> API -> Cache Refresh)

```mermaid
sequenceDiagram
  participant User
  participant Page as BrandSettingsPage
  participant Form as AddAttributeForm
  participant API as FastAPI (/brands/{brand}/attributes)
  participant Cache as TanStack Query (brandKeys)

  User->>Page: Type brand name (~400ms debounce, saved in localStorage)
  Page->>API: GET /brands/{brand}/attributes
  API-->>Page: list[BrandAttributeItem] (defaults + brand custom rows)
  User->>Form: Enter name (auto-slugged attribute_id), category, optional parent
  Form->>API: POST /brands/{brand}/attributes (201 AttributeDefinition)
  API-->>Form: Created attribute
  Form->>Cache: Invalidate brandKeys.all(brand)
  Cache->>API: Refetch GET /brands/{brand}/attributes
```

1. **Brand input & category filter**: `BrandSettingsPage` saves the latest brand name in `localStorage` (`brand_settings_last_brand`) and debounces edits by `400ms` before enabling `useBrandAttributes`. When a category is chosen, the category `<select>` options stay populated from the unfiltered brand query while `filteredAttributesQuery` fetches `?category=...` via `brandKeys.attributes(brand, category)`.
2. **Hierarchy display (`AttributeList.tsx`)**: `buildCategoryGroups` (`attributeTree.ts`) groups items by `category`, indents children beneath their `parent_id` using a cycle-guarded DFS, renders `attribute_id` in muted monospace, and shows a `"Custom"` `Badge` when `is_custom` is `true`.
3. **Validation & error mapping (`AddAttributeForm.tsx`, `attributeValidation.ts`)**: Client checks enforce non-empty fields, `^[a-z0-9_]+$` on `attribute_id`, and `AttributeCreate` length caps (`128` for IDs, `255` for `name`/`category`). Server `409` responses render `"This attribute_id already exists in this category"` inline, `422` renders the FastAPI `detail` inline, and `onSuccess` resets the form and invalidates `brandKeys.all(brand)`.

## `is_custom` Rule (`api/routers/brands.py`, `api/services/brands.py`)

- `GET /brands/{brand_name}/attributes` delegates to `list_brand_attributes_for_brand` (`api/services/brands.py`), which calls `list_brand_custom_attribute_keys` (`api/db/catalog_repository.py`) to build a normalized `(attribute_id, bucket_key)` lookup set for `Brand.name == clean_brand`.
- Every returned `BrandAttributeItem` sets `is_custom = True` when its `(attribute_id, normalized_category)` matches a persisted `BrandAttribute` row for that brand, and `False` for default `DEFAULT_ATTRIBUTES` entries (or rows belonging to other brands).
- `POST /brands/{brand_name}/attributes` delegates to `create_brand_custom_attribute` and remains `201 Created` returning `AttributeDefinition`.

## Why New Attributes Apply Only to New Jobs

- In `api/services/review_intelligence_jobs.py`, `run_job` calls `_mark_running_and_load_catalog` (`load_catalog`) once at job startup before executing `run_agent3_batch`, passing the loaded catalog snapshot to Node 2 prompts.
- Completed jobs persist their extracted `review_analyses` and `attribute_sentiments` rows in PostgreSQL and reconstruct results from those saved rows (`load_batch_for_export`), so adding a custom attribute never retroactively alters historical jobs.
