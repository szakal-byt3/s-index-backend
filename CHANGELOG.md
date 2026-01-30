# Changelog

## [Unreleased] - 2026-01-29

### Bug Fixes (Code Review Round 2)

#### `get_coauthor_ids()` exception on merged author IDs
**File:** `main.py` (lines 365-385)

**Problem:** OpenAlex can merge author IDs over time. If the queried ID differs from the ID in authorship records, the function raised an exception, crashing S-index calculation.

**Fix:** Changed exception to a warning log. Also filters out `None` coauthor IDs.

---

#### `has_direct_publication()` missing error handling and hardcoded xpac
**File:** `main.py` (lines 396-411)

**Problem:** 
1. Missing `raise_for_status()` - HTTP errors would cause `KeyError` on `data["results"]`
2. Hardcoded `include_xpac=true` regardless of parameter passed to `calculate_s_index`

**Fix:** Added `raise_for_status()` and `include_xpac` parameter with `xpac_param()` helper.

---

#### S-index "NA" string breaks summary statistics
**File:** `main.py` (lines 722-724, 783-784)

**Problem:** When S-index was set to `"NA"` (string) for authors with >1000 cited datasets, pandas `.mean()` would fail or give incorrect results on mixed types.

**Fix:** Use `pd.NA` instead of string `"NA"`. Summary stats now use `pd.to_numeric(errors='coerce')`.

---

#### Stale `num_authors` in `/api/openalex/id/randomized-unfiltered`
**File:** `main.py` (lines 582-596)

**Problem:** `team_size` used the last loop iteration's `num_authors` value, not each researcher's actual team size.

**Fix:** Store `team_size` in the dict per-researcher during the first loop.

---

#### Missing `raise_for_status()` in `get_sample()`
**File:** `main.py` (line 121)

**Problem:** HTTP errors in the main sampling loop would not raise an exception, potentially causing silent failures or confusing error messages.

**Fix:** Added `raise_for_status()` for consistent error handling.

---

#### CSV column ordering fragility
**File:** `csv_helpers.py` (line 26)

**Problem:** `append_row()` relied on dict insertion order matching `CSV_COLUMNS`. If the row dict keys were reordered, CSV values would misalign with headers.

**Fix:** Explicitly pass `columns=CSV_COLUMNS` to `pd.DataFrame()` to enforce column order.

---

### Bug Fixes (Previous)

#### High Priority

##### Bug #1: Variable used before assignment in `/api/openalex/id/randomized-unfiltered`
**File:** `main.py` (lines 486-491)

**Problem:** `rand_index` was used to access `result["authorships"][rand_index]` before it was defined. The code attempted to select a random author before calculating the random index.

**Before:**
```python
for result in data["results"]:
    author = result["authorships"][rand_index]  # Used here
    ...
    rand_index = random.randint(0, num_authors - 1)  # Defined here
```

**After:**
```python
for result in data["results"]:
    num_authors = len(result["authorships"])
    rand_index = random.randint(0, num_authors - 1)  # Defined first
    author = result["authorships"][rand_index]  # Then used
```

**Impact:** Would have caused `NameError` crash on first call to this endpoint.

---

##### Bug #2: Malformed URL query string in `get_author_stats()`
**File:** `main.py` (line 164)

**Problem:** Used `&` instead of `?` for the first query parameter, causing the `select` parameter to be ignored by the OpenAlex API.

**Before:**
```python
url = f"https://api.openalex.org/authors/{id}&select=cited_by_count,summary_stats"
```

**After:**
```python
url = f"https://api.openalex.org/authors/{id}?select=cited_by_count,summary_stats"
```

**Verification:** Tested both URLs against OpenAlex API:
- Malformed (`&`): Returns full author object (~1800 chars), `select` ignored
- Correct (`?`): Returns only selected fields (~90 chars)

**Impact:** Code worked but was inefficient, fetching ~20x more data than needed.

---

##### Bug #3: Enum trailing comma creating tuple instead of string
**File:** `enums.py` (lines 4-5)

**Problem:** Trailing commas on enum values created tuples instead of strings, causing dict key mismatches when comparing with string values from API responses.

**Before:**
```python
SCIENTIFIC_DATA_PUBS = "https://openalex.org/S2607323502",  # Tuple!
ESSD_PUBS = "https://openalex.org/S106909380",              # Tuple!
```

**After:**
```python
SCIENTIFIC_DATA_PUBS = "https://openalex.org/S2607323502"   # String
ESSD_PUBS = "https://openalex.org/S106909380"               # String
```

**Impact:** `data_journal_counts` lookups would silently fail to match, resulting in incorrect publication counts.

---

##### Bug #4: Swapped labels in data output
**File:** `main.py` (lines 630, 633)

**Problem:** Output labels were swapped - `scientific_data_pubs` was using `BDS_PUBS` key and vice versa.

**Before:**
```python
"scientific_data_pubs": pub_counts[DataJournal.BDS_PUBS],
"bds_pubs": pub_counts[DataJournal.SCIENTIFIC_DATA_PUBS]
```

**After:**
```python
"scientific_data_pubs": pub_counts[DataJournal.SCIENTIFIC_DATA_PUBS],
"bds_pubs": pub_counts[DataJournal.BDS_PUBS]
```

**Impact:** Data would be mislabeled in API responses and CSV exports.

---

#### Low Priority

##### Bug #5: Function returns `None` instead of `False`
**File:** `main.py` (line 340)

**Problem:** `has_direct_publication()` had type hint `-> bool` but implicitly returned `None` when no results found (missing `else` branch).

**Before:**
```python
async def has_direct_publication(id: str) -> bool:
    ...
    if data["results"]:
        return True
    # implicitly returns None
```

**After:**
```python
async def has_direct_publication(id: str) -> bool:
    ...
    if data["results"]:
        return True
    return False
```

**Impact:** Type hint violation. Code worked because `None` is falsy, but explicit `return False` is cleaner and correct.

---

##### Bug #6: `IndexError` on empty list in `/api/openalex/orcid/randomized-unfiltered`
**File:** `main.py` (lines 441-443)

**Problem:** `random.choice(indexes_with_orcids)` would raise `IndexError` if a dataset had no authors with ORCIDs.

**Before:**
```python
indexes_with_orcids = []
for i in range(len(result["authorships"])):
    if result["authorships"][i]["author"]["orcid"] != None:
        indexes_with_orcids.append(i)
rand_index = random.choice(indexes_with_orcids)  # Crashes if empty!
```

**After:**
```python
indexes_with_orcids = []
for i in range(len(result["authorships"])):
    if result["authorships"][i]["author"]["orcid"] != None:
        indexes_with_orcids.append(i)
if not indexes_with_orcids:
    continue  # Skip datasets where no authors have ORCIDs
rand_index = random.choice(indexes_with_orcids)
```

**Impact:** Prevented potential crash when encountering datasets with no ORCID-holding authors.

---

##### Bug #7: Duplicate function names
**File:** `main.py` (lines 521, 543)

**Problem:** Two endpoint functions were both named `openalex_detailed_author_info`, which is confusing and poor practice even though FastAPI routes by decorator path.

**Before:**
```python
@app.get("/api/openalex/id/{openalex_id}")
async def openalex_detailed_author_info(openalex_id: str):
    ...

@app.get("/api/openalex/orcid/{orcid}")
async def openalex_detailed_author_info(orcid: str):  # Same name!
    ...
```

**After:**
```python
@app.get("/api/openalex/id/{openalex_id}")
async def openalex_detailed_author_info(openalex_id: str):
    ...

@app.get("/api/openalex/orcid/{orcid}")
async def openalex_detailed_author_info_by_orcid(orcid: str):  # Unique name
    ...
```

**Impact:** Code quality improvement - clearer function naming for maintainability.

---

### Code Improvements

#### Streamlined xpac Parameter Handling
Created a centralized helper function `xpac_param()` to consistently handle the `include_xpac` parameter across all API functions. Previously, some functions used multi-line if/else blocks while others used inline conditionals.

**Before (varied implementations):**
```python
xpac = ''
if include_xpac == True:
    xpac = "include_xpac=true&"
```

**After (consistent helper):**
```python
def xpac_param(include_xpac: bool) -> str:
    """Return xpac query parameter if enabled."""
    return "include_xpac=true&" if include_xpac else ""

# Usage:
xpac = xpac_param(include_xpac)
```

---

#### Fixed Inconsistent Boolean Comparison Styles
Changed explicit boolean comparisons (`== True`) to pythonic style throughout the codebase.

**Before:**
```python
if include_xpac == True:
if use_orcid == True:
```

**After:**
```python
if include_xpac:
if use_orcid:
# Or using ternary:
id_type = "orcid" if use_orcid else "id"
```

---

#### Fixed Inconsistent None Comparison Styles
Changed `!= None` and `== None` to pythonic `is not None` and `is None` throughout the codebase.

**Before:**
```python
if data["id"] != None:
if cur_author_id != None:
if cursor == None:
```

**After:**
```python
if data["id"] is not None:
if cur_author_id is not None:
if cursor is None:
```

---

#### Centralized OpenAlex Base URL
Added a constant `OPENALEX_API_BASE` to avoid hardcoding the API URL in multiple places.

```python
OPENALEX_API_BASE = "https://api.openalex.org"
```

---

#### Added HTTP Request Timeout
Added a 30-second timeout to the `httpx.AsyncClient` to prevent requests from hanging indefinitely.

```python
REQUEST_TIMEOUT = 30.0
app.state.http = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)
```

---

#### Enhanced Terminal Output
- Added progress tracking showing `[x/total]` for batch operations
- Added ETA estimates showing remaining time and average time per author
- Added contextual prefixes like `[Data Endpoint]`, `[Datasets]`, `[S-Index]`, `[Citations]`

**Example output:**
```
[7/8] Author A5086806278 - K. Ida (~1s remaining, avg 0.3s/author)
  Fetching datasets...
  [Datasets] Fetching page for author A5086806278...
  [Datasets] Fetching page for author A5086806278...
  [S-Index] Calculating for 1 dataset(s)...
  [Citations] Fetching works citing https://openalex.org/W4389524927...
  [Citations] Fetching works citing https://openalex.org/W4389524927...
    [S-Index] Found 1 citing work(s) for dataset
  S-Index calculated: 15
  Fetched author stats (h-index: 59)
  Complete: 436430 dataset(s) total
```

---

#### Added Function Docstrings
Added one-liner docstrings to all functions for better code documentation.

---

#### Flagged Unused Function
Added a comment to `get_datacite_orcids()` indicating it is unused but kept for potential future use.
