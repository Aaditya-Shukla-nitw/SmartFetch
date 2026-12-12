# Smart Fetch Search Workflow: Code-Level Report

**Updated:** 12 December 2026

**Scope:** The desktop Home search and the search/indexing code it calls. This describes the current working-tree implementation.

## 1. Architecture at a glance

Search starts in Home, but Home does not implement retrieval itself. It owns the visible query field and intent buttons. The result widget embedded below them is the existing `FindView`; it owns the file-type filters, result panels, asynchronous search thread, previews, and result rendering. `SmartVaultWindow` connects the two.

Document/OCR search and visual-image search are separate lanes. They have separate indexes, embeddings, result models, ranking, and UI panels. In **All**, each lane runs separately and the results are displayed side by side; their scores are never combined.

Key code:

- Home controls and live-search timer: [`home_view.py`](../src/sfs/desktop/views/home_view.py#L25)
- Home/Find composition and signal connections: [`main_window.py`](../src/sfs/desktop/main_window.py#L170)
- Search state, filters, dispatch, and rendering: [`find_view.py`](../src/sfs/desktop/views/find_view.py#L409)
- Worker-side dispatch: [`workers.py`](../src/sfs/desktop/workers.py#L20)

## 2. What happens when a user searches

1. **Typing:** Home’s `QLineEdit.textChanged` calls `_on_search_text_changed`. Non-empty text starts a single-shot 260 ms `QTimer`. If the user keeps typing, the timer restarts; when typing pauses, it calls `submit_search`. Enter and the Search button submit immediately. Erasing the query immediately emits an empty search, which calls `FindView.clear_search()` and restores the empty states. See [`home_view.py`](../src/sfs/desktop/views/home_view.py#L129).

2. **Intent selection:** Home maintains `filename` or `content`. Changing it updates the corresponding hidden FindView state and immediately resubmits a non-empty query. Intent is separate from the file-type mode. See [`home_view.py`](../src/sfs/desktop/views/home_view.py#L129) and the connection in [`main_window.py`](../src/sfs/desktop/main_window.py#L183).

3. **Main-window handoff:** `_on_search_requested` navigates to Home and calls `find_view.set_query_and_search(q, intent=...)`. It does not pass a mode, so the already-selected file-type filter is preserved. Empty queries clear the current results. See [`main_window.py`](../src/sfs/desktop/main_window.py#L457).

4. **Search state and request:** `FindView.run_search_now` trims the query, advances a sequence number, renders a searching state, emits the busy indicator, chooses the result limit, and submits `(query, mode, intent, sequence, limit)` to its worker. The current limit is **10 per lane in All** and **16 in a single lane/type mode**. See [`find_view.py`](../src/sfs/desktop/views/find_view.py#L780).

5. **Background execution:** A persistent `QThread` keeps one latest pending request. Rapidly submitted requests replace a pending request. A query already executing is not interrupted; its result is ignored if its sequence number is stale. Search errors are logged and sent back to the UI. See [`workers.py`](../src/sfs/desktop/workers.py#L174).

6. **Rendering:** The result bundle returns to FindView. A matching sequence ID updates the document and image panels independently. Document rows include filename, path, page information/snippet, and Open/Explorer/Copy actions. Images use list rows or a grid and load thumbnails on a separate worker. Selecting a result opens the preview pane. See [`find_view.py`](../src/sfs/desktop/views/find_view.py#L803) and [`find_view.py`](../src/sfs/desktop/views/find_view.py#L943).

## 3. Search modes and filters

`SearchMode` is declared in [`workers.py`](../src/sfs/desktop/workers.py#L21). The current dispatcher behaves as follows:

| Mode | Document lane | Image lane |
| --- | --- | --- |
| `all` | All document types except `image_ocr` | Visual image search |
| `documents` | All document types except `image_ocr` | Off |
| `images` | Off | Visual image search |
| `pdf`, `docx`, `pptx`, `text` | Only that document type | Off |
| `ocr` | Only `image_ocr` records | Off |

The UI mode buttons call `FindView.set_mode`, which updates visibility and reruns a non-empty query. The Documents and Images sidebar destinations also select their respective mode. Home submission now uses the mode already held by FindView; it does not reset it to All. Mode state starts as `all` when a new FindView is created. See [`find_view.py`](../src/sfs/desktop/views/find_view.py#L700), [`find_view.py`](../src/sfs/desktop/views/find_view.py#L735), and [`main_window.py`](../src/sfs/desktop/main_window.py#L407).

The desktop dispatch currently does not pass `path_prefix`, `modified_after`, or `modified_before` into the search engines. Although the lower-level image `SearchQuery` supports path/date filters, those are not active Home controls in this workflow.

## 4. Document and OCR indexing

The document pipeline recognizes PDF, DOCX, PPTX, TXT, Markdown, CSV, TSV, JSON, and LOG files, plus supported image formats for OCR. It recursively walks a watched folder, skips excluded/hidden directories, and processes smaller files first. See [`pipeline.py`](../src/sfs/docs/pipeline.py#L95) and the extension settings in [`config.py`](../src/sfs/config.py#L38).

For each file, `_index_one` first checks whether stored size and modification time match; unchanged files are skipped. It hashes content to deduplicate identical files, extracts text, chunks it, embeds the chunks with the document text model, and stores file metadata and vectors. Empty-text files are still stored as file records, but have no chunks. Those can be found by direct filename lookup, not by the text/vector lanes. See [`pipeline.py`](../src/sfs/docs/pipeline.py#L203).

PDF extraction is page-based. The app reads selectable PDF text first. WinRT OCR is attempted on a page only when extracted text is under 30 characters, and PDF processing is capped at 60 pages by default. This means a scanned page that contains a small amount of selectable text plus an image of the important text may not trigger OCR. See [`extractors.py`](../src/sfs/docs/extractors.py#L130) and [`config.py`](../src/sfs/config.py#L38).

Extracted text is cleaned and split into chunks of up to 280 words, with 40-word overlap by default; a file is capped at 80 chunks. Each chunk gets an embedding. FTS5 stores both the chunk text and the filename for each chunk, using Porter stemming and Unicode tokenization. See [`chunker.py`](../src/sfs/docs/chunker.py#L14), [`config.py`](../src/sfs/config.py#L38), [`repository.py`](../src/sfs/docs/repository.py#L218), and [`schema.sql`](../src/sfs/storage/schema.sql#L109).

## 5. Document retrieval and ranking

`DocSearchEngine.search` runs three candidate paths when **Filename** intent is selected, and two when **What was in the file** is selected:

### 5.1 FTS5 keyword lane

`extract_query_terms` tokenizes the query and removes common filler words such as “and,” “the,” and “file.” If removing stop words would remove every token, it falls back to the original tokens. `_sanitize_fts_query` quotes up to 16 terms, adds a prefix operator to terms of length 3 or more, and only accepts the internal `AND` or `OR` joiner. For queries with two or more meaningful terms, FTS tries **AND** first. If AND returns fewer than 5 chunks or fails, it retries with **OR**. A one-term query uses OR directly. The FTS table contains both text and filename columns, so filename terms can match this lane when chunks exist. See [`repository.py`](../src/sfs/docs/repository.py#L99), [`repository.py`](../src/sfs/docs/repository.py#L110), and [`repository.py`](../src/sfs/docs/repository.py#L443).

The selected FTS query returns at most 50 chunk hits, ordered by SQLite BM25. An FTS query error is logged; a failed AND attempt falls back to OR, and a failed OR attempt leaves the document keyword lane empty while the semantic lane can still run.

### 5.2 Semantic document lane

The text embedder converts the query to a vector. SQLite vector search first retrieves binary-vector candidates from a pool of 100, then computes cosine similarity from stored float16 embeddings and returns up to 50 chunk hits. A semantic-only chunk is kept only if its similarity is at least **0.62** (the container setting); chunks also found by FTS survive this threshold. See [`repository.py`](../src/sfs/docs/repository.py#L496), [`search.py`](../src/sfs/docs/search.py#L41), and [`config.py`](../src/sfs/config.py#L38).

### 5.3 Combining and filtering document candidates

Keyword and vector ranks are combined by Reciprocal Rank Fusion with `k = 60`: each lane contributes `1 / (60 + rank)` to a chunk. A query code token containing a digit can receive `+0.025` when present in chunk text. For queries with at least two meaningful words, matching content terms can add up to `+0.015` according to term coverage. With at least three meaningful words, a weak semantic candidate must also contain two query terms or an exact code token to survive. See [`search.py`](../src/sfs/docs/search.py#L12) and [`search.py`](../src/sfs/docs/search.py#L80).

The engine keeps the best chunk/page per document content ID, maps it to file records, applies the requested document type/include/exclude/path filters, skips files that no longer exist, and sorts by score. It applies the weak-tail cutoff to content/FTS-derived results before direct filename results are merged: when the top content result is at least 0.030, content results below 52% of that score are removed. A direct filename match therefore cannot turn off pruning for weak content results. It then returns at most the caller’s limit. See [`search.py`](../src/sfs/docs/search.py#L145).

### 5.4 Filename-intent retrieval

Filename intent adds a direct SQL lookup against indexed `doc_files.filename`. It searches for any meaningful query term with `LIKE`, orders candidates by the number of matching terms, then by whether the raw query appears in the filename, and takes at most 500 rows. This is independent of OCR text and semantic candidate generation, but it only searches files already registered in the document index. See [`repository.py`](../src/sfs/docs/repository.py#L468).

Each direct result gets an internal score of:

```text
0.45 + 0.35 × (matched query terms / meaningful query terms)
+ 0.20 if the raw query is a substring of the filename
```

Thus a full meaningful-term match scores at least 0.80; a literal full-query substring scores 1.00. Direct filename rows use `match_kind="filename"` and are merged by file ID, replacing a lower-scoring content result for the same file. The weak-tail cutoff is applied to content results first; the direct matches are then merged and sorted with them. This is a ranking heuristic, not edit-distance/fuzzy matching. It can miss misspellings and filename matches absent from the indexed `doc_files` table; the 500-candidate cap also means SQL ordering matters.

Text-derived candidates receive an additional filename bonus in both intents. Filename intent uses `+0.18 × term coverage`, plus `+0.12` when the raw query is a substring of the filename. Content intent uses the smaller `+0.03 × term coverage`, plus `+0.02` for the raw-query substring. Only Filename intent runs the direct `doc_files` lookup. The FTS filename column remains active in either intent. See [`search.py`](../src/sfs/docs/search.py#L176).

## 6. Visual image retrieval and ranking

Image search is not OCR search. It embeds the query with the vision/text model and retrieves image vectors through a binary-vector KNN candidate pass, then reorders the candidates using cosine similarity against float16 image embeddings. Desktop search asks for `max(30, 4 × limit)` vector results and drops candidates below **0.16** similarity by default. The relative-dropoff cutoff is unset by default. See [`engine.py`](../src/sfs/search/engine.py#L13), [`repositories.py`](../src/sfs/storage/repositories.py#L529), and [`config.py`](../src/sfs/config.py#L58).

Filename intent also runs a direct SQL `LIKE` search against indexed image basenames. Those results are merged with the visual-KNN candidates, deduplicated by file ID, and ranked above visual-only candidates using filename-term coverage and a full-query bonus. The UI labels them **Filename match** and does not present their zero placeholder similarity as a visual score. The visual candidates retain their actual cosine score for display; their filename bonus changes their ordering only. Content intent ranks images by visual similarity alone. Neither direct metadata lookup searches files outside the photo index. See [`repositories.py`](../src/sfs/storage/repositories.py#L430) and [`engine.py`](../src/sfs/search/engine.py#L50).

## 7. Current ranking implications and limits

- **AND-first recall:** Multi-term FTS begins with AND and broadens to OR if fewer than 5 chunk hits are found. If fallback occurs, OR can again admit one-term matches; later coverage and semantic checks influence which survive.
- **Filename vs content:** Filename intent can retrieve indexed document and image basenames independently of text/visual candidates. Content intent keeps a smaller document filename bonus, while the FTS filename column is searchable in either intent. Its image lane remains visual-only.
- **OCR coverage:** Only extracted/indexed text is searchable as content. PDF OCR is conditional per page (<80 extracted characters by default); scans with partial text layers above that threshold may still skip OCR. A file absent from `doc_files` cannot be returned by direct document filename lookup.
- **Result caps:** All returns up to 10 document and 10 image results. A single lane/type mode returns up to 16. Document FTS and semantic lanes each start with 50 chunks; filename SQL candidates are capped at 500.
- **No cross-lane score comparison:** A document score is an RRF-derived value with boosts; an image score is cosine similarity. The UI keeps the lanes separate because those numbers are not on the same scale.
- **No global filename search:** The current desktop implementation searches indexed metadata, not every file currently on disk. Unwatched or unindexed files are outside the candidate set.

## 8. End-to-end pseudocode

```text
Home textChanged:
    if empty: clear FindView results
    else: restart 260 ms timer

timer / Enter / Search button:
    emit(query, intent)

MainWindow:
    preserve FindView mode
    set query + intent
    increment request sequence
    submit to persistent search thread

Worker:
    mode all -> document search (excluding image_ocr) + visual image search
    mode documents/type/OCR -> document search with matching type constraint
    mode images -> visual image search only

Documents:
    FTS5 OR terms + semantic vector candidates
    RRF + content/code boosts + per-document best chunk
    filename intent -> direct indexed filename lookup + filename score

Images:
    vision embedding -> binary KNN candidates -> cosine rerank
    filename intent -> filename bonus among those candidates only

FindView:
    ignore stale sequence
    render documents and images in separate panels
```

## Main code references

- Home input and intent: [`home_view.py`](../src/sfs/desktop/views/home_view.py)
- Main-window search handoff and mode navigation: [`main_window.py`](../src/sfs/desktop/main_window.py)
- Search state and result rendering: [`find_view.py`](../src/sfs/desktop/views/find_view.py)
- Search worker and mode dispatch: [`workers.py`](../src/sfs/desktop/workers.py)
- Document index/search storage: [`repository.py`](../src/sfs/docs/repository.py)
- Document ranking: [`search.py`](../src/sfs/docs/search.py)
- PDF extraction and OCR fallback: [`extractors.py`](../src/sfs/docs/extractors.py)
- Document traversal and indexing: [`pipeline.py`](../src/sfs/docs/pipeline.py)
- Visual image ranking: [`engine.py`](../src/sfs/search/engine.py)
- Search defaults and thresholds: [`config.py`](../src/sfs/config.py)
