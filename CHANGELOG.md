# Changelog

## [Unreleased] - 2026-01-29

### Fixed

#### Bug #1: Variable used before assignment in `/api/openalex/id/randomized-unfiltered`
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

#### Bug #2: Malformed URL query string in `get_author_stats()`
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

#### Bug #3: Enum trailing comma creating tuple instead of string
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

#### Bug #4: Swapped labels in data output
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
