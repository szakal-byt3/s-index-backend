# Changelog

## [Unreleased] - 2026-01-29

### Bug Fixes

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
