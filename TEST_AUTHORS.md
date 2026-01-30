# Test Authors for S-Index Data Paper Verification

This file contains **verified** test authors who have published in the data journals tracked by the S-index backend.
All authors and publication counts were verified via OpenAlex API on Jan 29, 2026.

## Journals Tracked
1. **Scientific Data** (Nature) - OpenAlex ID: S2607323502
2. **Earth System Science Data (ESSD)** - OpenAlex ID: S106909380
3. **GigaScience** - OpenAlex ID: S2735135405
4. **Biodiversity Data Journal (BDS)** - OpenAlex ID: S2764367193

---

## Verified Test Authors (9 Total)

### 1. Pierre Friedlingstein ✓
- **OpenAlex ID**: A5006387896
- **ORCID**: 0000-0003-3309-4739
- **Affiliation**: University of Exeter, UK
- **Journal(s)**: ESSD (19 pubs), Scientific Data (1 pub)
- **Sample Works**: "Global Carbon Budget 2020", "Global Carbon Budget 2019"
- **Online Verification**: Confirmed via essd.copernicus.org

### 2. Philippe Ciais ✓
- **OpenAlex ID**: A5070378593
- **ORCID**: 0000-0001-8560-4943
- **Affiliation**: LSCE/IPSL, CEA-CNRS-UVSQ, France
- **Journal(s)**: ESSD (44 pubs), Scientific Data (20 pubs)
- **Sample Works**: "Global Carbon Budget" series, "Gridded fossil CO2 emissions"
- **Online Verification**: Confirmed via Global Carbon Budget publications

### 3. Susanna-Assunta Sansone ✓
- **OpenAlex ID**: A5008806860
- **ORCID**: 0000-0001-5306-5690
- **Affiliation**: University of Oxford
- **Journal(s)**: Scientific Data (14 pubs), GigaScience (6 pubs)
- **Sample Works**: "The FAIR Guiding Principles for scientific data management"
- **Online Verification**: Confirmed at nature.com/articles/sdata201618

### 4. Libby Hemphill ✓
- **OpenAlex ID**: A5077179813
- **ORCID**: 0000-0002-3793-7281
- **Affiliation**: University of Michigan, ICPSR
- **Journal(s)**: Scientific Data (2 pubs)
- **Sample Works**: "A dataset for measuring the impact of research data" (2024)
- **Online Verification**: Confirmed at nature.com/articles/s41597-024-03303-2

### 5. Huanming Yang ✓
- **OpenAlex ID**: A5004969934
- **ORCID**: 0000-0002-0858-3410
- **Affiliation**: BGI Genomics
- **Journal(s)**: GigaScience (46 pubs), Scientific Data (4 pubs)
- **Sample Works**: "SOAPdenovo2", "SOAPnuke"
- **Online Verification**: Confirmed at gigascience.biomedcentral.com

### 6. Björn Grüning ✓
- **OpenAlex ID**: A5006559585
- **ORCID**: 0000-0002-3079-6586
- **Affiliation**: University of Freiburg, Germany
- **Journal(s)**: GigaScience (16 pubs), Scientific Data (1 pub)
- **Sample Works**: "NCBI BLAST+ integrated into Galaxy", "NanoGalaxy"

### 7. Lyubomir Penev ✓
- **OpenAlex ID**: A5036757765
- **ORCID**: 0000-0002-2186-5033
- **Affiliation**: Bulgarian Academy of Sciences, Pensoft Publishers
- **Journal(s)**: Biodiversity Data Journal (11 pubs), GigaScience (2 pubs)
- **Sample Works**: "Fauna Europaea", "Biodiversity inventories in high gear"

### 8. Pavel Stoev ✓
- **OpenAlex ID**: A5030314279
- **ORCID**: 0000-0002-5702-5677
- **Affiliation**: National Museum of Natural History Sofia, Pensoft
- **Journal(s)**: Biodiversity Data Journal (6 pubs), GigaScience (1 pub)
- **Sample Works**: "Eupolybothrus cavernicolus" species description (2013)
- **Online Verification**: Confirmed at NCBI PMC3964625

### 9. Scott Chamberlain ✓ (NEGATIVE TEST)
- **OpenAlex ID**: A5051081715
- **ORCID**: 0000-0003-1444-9135
- **Affiliation**: rOpenSci
- **Journal(s)**: **NONE** (0 pubs in all 4 data journals)
- **Purpose**: Validates that authors WITHOUT data journal publications return 0 counts
- **Note**: Has 476 total works, but none in Scientific Data, ESSD, GigaScience, or BDJ

---

## Journal Coverage Summary

| Journal | Authors | Verified Pub Counts |
|---------|---------|---------------------|
| Scientific Data | Philippe Ciais (20), Susanna-Assunta Sansone (14), Huanming Yang (4), Libby Hemphill (2), others | 40+ |
| ESSD | Philippe Ciais (44), Pierre Friedlingstein (19) | 63+ |
| GigaScience | Huanming Yang (46), Björn Grüning (16), Susanna-Assunta Sansone (6), Lyubomir Penev (2), Pavel Stoev (1) | 71+ |
| Biodiversity Data Journal | Lyubomir Penev (11), Pavel Stoev (6) | 17+ |

---

## Multi-Journal Authors (Cross-Validation)

| Author | Journals Published In |
|--------|----------------------|
| Philippe Ciais | Scientific Data + ESSD |
| Susanna-Assunta Sansone | Scientific Data + GigaScience |
| Huanming Yang | GigaScience + Scientific Data |
| Lyubomir Penev | BDJ + GigaScience |
| Pavel Stoev | BDJ + GigaScience |

---

## Known Issues Discovered

### OpenAlex `longest_name` Field Bug
**Issue**: OpenAlex's `longest_name` field can return incorrect names due to author disambiguation problems.

**Examples**:
- Libby Hemphill (A5077179813): `display_name` = "Libby Hemphill", but `longest_name` = "Eshwar Chandrasekharan"
- Pavel Stoev (A5030314279): `display_name` = "Павел Стоев", but `longest_name` = "Benjamin Burkhard"

**Impact**: The backend's `/api/openalex/orcid/{orcid}` endpoint returns the wrong name in `longest_name` field.

**Root Cause**: This is an OpenAlex data quality issue, NOT a code bug. The underlying data (OpenAlex ID, works, citations) is correct.

**Recommendation**: Consider using `display_name` instead of `longest_name` in the backend code.

---

## Test Commands

```bash
# Run automated test
python test_authors.py

# Test individual author via ORCID
curl "http://localhost:8000/api/openalex/orcid/0000-0003-3309-4739"

# Test individual author via OpenAlex ID
curl "http://localhost:8000/api/openalex/id/A5006387896"

# Direct OpenAlex API verification
curl "https://api.openalex.org/works?filter=author.id:A5006387896,primary_location.source.id:https://openalex.org/S106909380&per-page=1"
```

## Verification Summary
- ✅ All 9 test authors pass automated testing
- ✅ Publication counts verified via direct OpenAlex API calls
- ✅ Sample papers manually verified online (Nature.com, NCBI, GigaScience)
- ✅ Negative test case (Scott Chamberlain) correctly returns 0 for all journals
- ⚠️ `longest_name` field has known data quality issues in OpenAlex
