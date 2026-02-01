from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from contextlib import asynccontextmanager
from utils import remove_id_url_prefix as rm_id_prefix
from classes import Work, Author
from enums import DataJournal
from csv_helpers import create_csv_path, init_csv, append_row
from dotenv import load_dotenv
import pandas as pd
import httpx
import random
import io
import time
import os

load_dotenv()

# Warn if API key is missing
if not os.getenv("OPENALEX_API_KEY"):
    print("WARNING: OPENALEX_API_KEY not set. You are limited to 100 API credits/day?")
    print("Get a free API key at: https://openalex.org/settings/api")

# Constants
OPENALEX_API_BASE = "https://api.openalex.org"
REQUEST_TIMEOUT = 30.0
OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY")
DATACITE_PAGE_SIZE = 1000
MAX_CITED_DATASETS = 2000

def api_key() -> str:
    """Return api_key query parameter if configured."""
    return f"api_key={OPENALEX_API_KEY}&" if OPENALEX_API_KEY else ""

def xpac_param(include_xpac: bool) -> str:
    """Return xpac query parameter if enabled."""
    return "include_xpac=true&" if include_xpac else ""

def has_api_error(data: dict) -> bool:
    """Check if API response contains an error and log it. Returns True if error found."""
    if isinstance(data, dict) and "error" in data:
        print(f"[API Error] {data.get('error')}: {data.get('message', 'No message')}")
        return True
    return False

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage the lifespan of the FastAPI application."""
    app.state.http = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)
    yield
    await app.state.http.aclose()

app = FastAPI(lifespan=lifespan)

# NOTE: Unused function - kept for potential future use with DataCite API
async def get_datacite_orcids():
    """Fetch random DOIs from DataCite test API."""
    url = f"https://api.test.datacite.org/dois?random=true&page[size]={DATACITE_PAGE_SIZE}"
    client = app.state.http
    res = await client.get(url)

async def get_sample_unfiltered(sample: int, per_page: int, include_xpac: bool = False):
    """Fetch a raw sample of datasets from OpenAlex without filtering."""
    xpac = xpac_param(include_xpac)
    url = f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}filter=type:types/dataset,authors_count:>0&sample={sample}&per-page={per_page}"
    client = app.state.http
    try:
        res = await client.get(url)
        res.raise_for_status()
    except httpx.HTTPStatusError as e:
        return {"error": "OpenAlex API error", "message": str(e)}

    data = res.json()
    if "error" in data or "results" not in data:
        return {"error": "OpenAlex API error", "message": data.get("message", str(data))}
    return data

async def check_for_openalex_id(orcid: str) -> str | None:
    """Look up OpenAlex ID for an author by their ORCID."""
    client = app.state.http
    url = f"{OPENALEX_API_BASE}/authors/https://orcid.org/{orcid}?{api_key()}select=id,orcid"
    
    try:
        res = await client.get(url)
        res.raise_for_status()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None
        else:
            raise

    data = res.json()
    if data["id"] is not None:
        return data["id"]
    return None

async def get_sample(target_sample_size: int, seed: int, include_xpac: bool = False) -> list:
    """Get a filtered sample of dataset authors with valid OpenAlex IDs."""
    # Check for valid target sample size
    max_sample = 10000
    sample_factor = 2
    sample = target_sample_size * sample_factor
    if sample > max_sample:
        return {
            "error": "Target sample size too large",
            "message": f"Please keep target sample size <= {max_sample / sample_factor}"
        }

    xpac = xpac_param(include_xpac)
    researchers_by_id = {}
    client = app.state.http
    cur_page = 1
    per_page = 200
    last_page = -(-sample // per_page)  #  -(-a // b) ceiling int division
    
    while len(researchers_by_id) < target_sample_size:
        url = (
            f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}"
            f"filter=type:types/dataset,authors_count:>0&sample={sample}&seed={seed}"
            f"&per-page={per_page}&page={cur_page}&select=authorships"
        )

        res = await client.get(url)
        res.raise_for_status()
        data = res.json()

        if "error" in data or "results" not in data:
            return {"error": "OpenAlex API error", "message": data.get("message", str(data))}

        for result in data["results"]:
            indexes_with_ids = []
            for i in range(len(result["authorships"])):
                cur_author_id = rm_id_prefix(result["authorships"][i]["author"]["id"])
                cur_author_orcid = rm_id_prefix(result["authorships"][i]["author"]["orcid"])
 
                # Guard against A9999999999 -- these are "null" authors: 
                if cur_author_id == "A9999999999":
                    continue

                if cur_author_id is not None:
                    indexes_with_ids.append(i)

                # If orcid available, run additional check for OpenAlex ID
                elif cur_author_orcid is not None:
                    id_check = await check_for_openalex_id(cur_author_orcid)
                    if id_check is not None:
                        result["authorships"][i]["author"]["id"] = id_check
                        indexes_with_ids.append(i)
            
            # Skip dataset if no authors have OpenAlex ID
            if not indexes_with_ids:
                continue

            rand_index = random.choice(indexes_with_ids)
            author = result["authorships"][rand_index]
            openalex_id = rm_id_prefix(author["author"]["id"])
            orcid = rm_id_prefix(author["author"]["orcid"])
            display_name = author["author"]["display_name"]
            raw_name = author["raw_author_name"]
            team_size = len(result["authorships"])
            researchers_by_id[openalex_id] = {
                "orcid": orcid,
                "display_name": display_name,
                "raw_name": raw_name,
                "team_size": team_size
            }
        
        cur_page += 1
        if cur_page > last_page or not data["results"]:
            break

    researchers = []
    for id, author_info in researchers_by_id.items():
        researchers.append({
            "openalex_id": id,
            "orcid": author_info["orcid"],
            "raw_name": author_info["raw_name"], 
            "display_name": author_info["display_name"],
            "team_size": author_info["team_size"]
        })

    return researchers

async def get_author_num_datasets_openalex(id: str, include_xpac: bool = False, use_orcid: bool = False) -> int:
    """Get the total number of datasets authored by a researcher."""
    xpac = xpac_param(include_xpac)
    id_type = "orcid" if use_orcid else "id"
    url = f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}filter=author.{id_type}:{id},type:dataset&per-page=1&select=id"
    client = app.state.http
    res = await client.get(url)
    res.raise_for_status()
    data = res.json()
    return data["meta"]["count"]
    
async def get_author_info_openalex(id: str, include_xpac: bool = False, use_orcid: bool = False):
    """Fetch full author profile from OpenAlex."""
    xpac = xpac_param(include_xpac)
    if use_orcid:
        id = f"https://orcid.org/{id}"
    url = f"{OPENALEX_API_BASE}/authors/{id}?{api_key()}{xpac}"
    client = app.state.http
    res = await client.get(url)
    res.raise_for_status()
    data = res.json()
    return data

async def get_author_stats(id: str, include_xpac: bool = False, use_orcid: bool = False):
    """Fetch citation count and summary stats (h-index, etc.) for an author."""
    xpac = xpac_param(include_xpac)
    if use_orcid:
        id = f"https://orcid.org/{id}"
    url = f"{OPENALEX_API_BASE}/authors/{id}?{api_key()}{xpac}select=cited_by_count,summary_stats"
    client = app.state.http
    res = await client.get(url)
    res.raise_for_status()
    return res.json()


async def get_author_work_stats(id: str, include_xpac: bool = False) -> tuple[dict[str,int], dict[str,int]]:
    """
    Get domain and data-journal publication counts for ALL works by an author.
    Uses OpenAlex group_by API for efficient single-request aggregation.
    """
    xpac = xpac_param(include_xpac)
    client = app.state.http

    domain_counts: dict[str, int] = {
        "Life Sciences": 0,
        "Social Sciences": 0,
        "Physical Sciences": 0,
        "Health Sciences": 0,
        "no_domain": 0
    }

    data_journal_counts: dict[str, int] = {
        DataJournal.BDS_PUBS: 0,
        DataJournal.ESSD_PUBS: 0,
        DataJournal.GIGASCIENCE_PUBS: 0,
        DataJournal.SCIENTIFIC_DATA_PUBS: 0
    }

    # Get domain counts via group_by
    domain_url = f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}filter=author.id:{id}&group_by=primary_topic.domain.id:include_unknown"
    res = await client.get(domain_url)
    res.raise_for_status()
    data = res.json()
    
    for group in data.get("group_by", []):
        display_name = group.get("key_display_name", "")
        count = group.get("count", 0)
        if display_name in domain_counts:
            domain_counts[display_name] = count
        elif display_name == "unknown":
            domain_counts["no_domain"] = count

    # Get journal counts - query each data journal source directly (articles only)
    # Filter by type:article to exclude errata, editorials, preprints, reviews
    for journal in DataJournal:
        journal_url = f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}filter=author.id:{id},primary_location.source.id:{journal.value},type:article&per-page=1"
        res = await client.get(journal_url)
        res.raise_for_status()
        data = res.json()
        data_journal_counts[journal] = data.get("meta", {}).get("count", 0)

    return domain_counts, data_journal_counts


async def get_cited_dataset_count(id: str, include_xpac: bool = False) -> int:
    """Get count of cited datasets for an author (used for skip threshold check)."""
    xpac = xpac_param(include_xpac)
    url = f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}filter=author.id:{id},type:dataset,cited_by_count:>0&per-page=1"
    client = app.state.http
    res = await client.get(url)
    res.raise_for_status()
    data = res.json()
    return data["meta"]["count"]


async def get_datasets_by_researcher_openalex(id: str, include_xpac: bool = False, use_orcid: bool = False) -> list[Work]:
    """Fetch all cited datasets by an author for S-index calculation."""
    xpac = xpac_param(include_xpac)
    cursor = '*'
    id_type = "orcid" if use_orcid else "id"

    datasets = []
    client = app.state.http
    page_num = 1
    while True:
        url = f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}filter=author.{id_type}:{id},type:dataset,cited_by_count:>0&per-page=200&cursor={cursor}"
        res = await client.get(url)
        print(f"  [Datasets] Fetching page {page_num}...")
        res.raise_for_status()
        data = res.json()
        cursor = data["meta"]["next_cursor"]
        page_num += 1

        for dataset in data["results"]:
            authors = []
            ds_openalex_id = dataset["id"]
            doi = dataset["ids"].get("doi")
            title = dataset["title"]

            work_type = dataset["type"]
            for author in dataset["authorships"]:
                author_openalex_id = rm_id_prefix(author["author"]["id"])
                author_orcid = rm_id_prefix(author["author"]["orcid"])
                author_display_name = author["author"]["display_name"]
                authors.append(Author(
                    openalex_id=author_openalex_id,
                    orcid=author_orcid,
                    names={"display_name": author_display_name}
                ))
            datasets.append(Work(
                id=ds_openalex_id,
                doi=doi,
                title=title,
                type=work_type,
                authors=authors
            ))
        if cursor is None or not data["results"]:
            break
    return datasets


async def get_citing_works_openalex(work_id: str, include_xpac: bool = False) -> list[Work]:
    """Fetch all works that cite a given work."""
    xpac = xpac_param(include_xpac)
    cursor = '*'
    works = []

    client = app.state.http
    while True:
        url = (
            f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}filter=cites:{work_id}&per-page=200"
            f"&select=id,doi,title,type,authorships,primary_topic&cursor={cursor}"
        )
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()
        cursor = data["meta"]["next_cursor"]

        for work in data["results"]:
            authors = []
            id = rm_id_prefix(work["id"])
            doi = work["doi"]
            work_type = work["type"]
            # field = work["primary_topic"]["field"]["display_name"]
            title = work["title"]

            for author in work["authorships"]:
                author_openalex_id = rm_id_prefix(author["author"]["id"])
                author_orcid = rm_id_prefix(author["author"]["orcid"])
                author_display_name = author["author"]["display_name"]
                authors.append(Author(
                    openalex_id=author_openalex_id,
                    orcid=author_orcid,
                    names={"display_name": author_display_name}
                ))

            works.append(Work(
                id=id,
                doi=doi,
                title=title,
                type=work_type,
                # field=field,
                authors=authors
            ))
        if cursor is None or not data["results"]:
            break
    return works


def get_coauthor_ids(id: str, work: Work) -> list[str]:
    """Extract OpenAlex IDs of all coauthors (excluding the main author).
    
    Note: OpenAlex can merge author IDs over time. If the main author's ID
    has changed, we log a warning but still return the coauthor list.
    """
    coauthor_ids: list[str] = []
    selected_author_found = False

    for author in work.authors:
        if author.openalex_id is None:
            continue
        if author.openalex_id != id:
            coauthor_ids.append(author.openalex_id)
        else:
            selected_author_found = True

    if not selected_author_found:
        print(f"    [Warning] Main author {id} not found in work {work.id} - possible ID merge")
    
    return coauthor_ids


def is_publication(work_type: str) -> bool:
    """Check if a work type counts as a publication for S-index."""
    PUB_TYPES = ["article", "book-chapter", "dissertation", "preprint", "book", "review", "letter", "report"]
    if work_type in PUB_TYPES:
        return True
    return False


async def has_direct_publication(id: str, include_xpac: bool = False) -> bool:
    """Check if a dataset is cited by at least one publication."""
    PUB_TYPES = ["article", "book-chapter", "dissertation", "preprint", "book", "review", "letter", "report"]
    PUB_FILTER = "|".join(PUB_TYPES)
    xpac = xpac_param(include_xpac)
    url = (
        f"{OPENALEX_API_BASE}/works?{api_key()}{xpac}filter=cites:{id},"
        f"type:{PUB_FILTER}&per-page=1&select=id,doi,type"
    )
    client = app.state.http
    res = await client.get(url)
    res.raise_for_status()
    data = res.json()
    if data["results"]:
        return True
    return False


async def calculate_s_index(id: str, datasets: list[Work], include_xpac: bool = False) -> int:
    """Calculate the S-index: count of unique non-coauthor researchers who cited the author's datasets."""
    if not datasets:
        return 0
    total_datasets = len(datasets)
    print(f"  [S-Index] Calculating for {total_datasets} dataset(s)...")
    all_valid_users: set[str] = set()

    for idx, dataset in enumerate(datasets, start=1):
        coauthors = get_coauthor_ids(id, dataset)
        users: set[str] = set()

        citing_works = await get_citing_works_openalex(dataset.id, include_xpac)
        print(f"    [S-Index] Dataset {idx}/{total_datasets}: {len(citing_works)} citing work(s) - {dataset.id}")
        
        for work in citing_works:
            if work.type == "dataset":
                if await has_direct_publication(work.id, include_xpac):
                    print(f"      [S-Index] Dataset has direct publication, adding authors")
                    users.update(work.get_openalex_ids())

            elif is_publication(work.type):
                users.update(work.get_openalex_ids())
        
        users.difference_update(coauthors)
        all_valid_users.update(users)
    all_valid_users.discard(id)

    return len(all_valid_users)

def constructCSV(data) -> StreamingResponse:
    """Convert results list to a downloadable CSV response."""
    df = pd.DataFrame(data)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="openalex_data.csv"'
        }
    )

#===================#
# GENERAL ENDPOINTS #
#===================#

@app.get("/")
async def root():
    """Return a simple message."""
    return {"message": "Hello World"}

#==========================#
# OPENALEX-BASED ENDPOINTS #
#==========================#

# Grabs some datasets and grabs basic author info for those with ORCIDS -- no randomization
@app.get("/api/openalex/orcid")
async def openalex_orcids():
    """Fetch a sample of authors with ORCIDs."""
    data = await get_sample_unfiltered(20, 20)
    if has_api_error(data):
        return data
    researchers_by_orcid = {}
    for result in data["results"]:
        for author in result["authorships"]:
            if author["author"]["orcid"] is not None:
                openalex_id = rm_id_prefix(author["author"]["id"])
                display_name = author["author"]["display_name"]
                raw_name = author["raw_author_name"]
                orcid = rm_id_prefix(author["author"]["orcid"])
                researchers_by_orcid[orcid] = {
                    "openalex_id": openalex_id,
                    "raw_name": raw_name, 
                    "display_name": display_name
                }

    researchers = []
    for orcid, author_info in researchers_by_orcid.items():
        researchers.append({
            "orcid": orcid,
            "openalex_id": author_info["openalex_id"],
            "raw_name": author_info["raw_name"], 
            "display_name": author_info["display_name"]
        })

    return {
        "count": len(researchers),
        "researchers": researchers 
    }


# Grabs some datasets and grabs basic author info for those with ORCIDS -- randomized*
# * Randomized by identifying indexes where the author has an ORCID, then chooses a random index to use
@app.get("/api/openalex/orcid/randomized-unfiltered")
async def openalex_unfiltered_rand_orcids():
    """Fetch a randomized sample of authors with ORCIDs."""
    data = await get_sample_unfiltered(20, 20)
    if has_api_error(data):
        return data
    researchers_by_orcid = {}
    for result in data["results"]:
        indexes_with_orcids = []
        for i in range(len(result["authorships"])):
            if result["authorships"][i]["author"]["orcid"] is not None:
                indexes_with_orcids.append(i)
        if not indexes_with_orcids:
            continue  # Skip datasets where no authors have ORCIDs
        rand_index = random.choice(indexes_with_orcids)
        author = result["authorships"][rand_index]
        orcid = rm_id_prefix(author["author"]["orcid"])
        openalex_id = rm_id_prefix(author["author"]["id"])
        display_name = author["author"]["display_name"]
        raw_name = author["raw_author_name"]
        researchers_by_orcid[orcid] = {
            "openalex_id": openalex_id,
            "display_name": display_name,
            "raw_name": raw_name
        }

    researchers = []
    for orcid, author_info in researchers_by_orcid.items():
        researchers.append({
            "orcid": orcid,
            "openalex_id": author_info["openalex_id"],
            "raw_name": author_info["raw_name"], 
            "display_name": author_info["display_name"]
        })

    return {
        "count": len(researchers),
        "researchers": researchers 
    }


# Random collection of authors filtered for valid OpenAlex IDs
@app.get("/api/openalex/id/randomized")
async def openalex_rand_ids(sample_size: int = 10, seed: int = 0):
    """Fetch a randomized sample of authors with valid OpenAlex IDs."""
    researchers = await get_sample(sample_size, seed)
    return {
        "count": len(researchers),
        "researchers": researchers 
    }


# Grabs some datasets and grabs basic author info for any with OpenAlex IDs* -- randomized**
# * Since this assumes OpenAlex IDs, it cannot be used with XPAC; we could add handling for cases where the id is null later,
#   but XPAC will flood the response with entries lacking an OpenAlex ID
#
# ** Randomized by selecting a random integer between 0 and (number of authors - 1) and using that as the index
@app.get("/api/openalex/id/randomized-unfiltered")
async def openalex_unfiltered_rand_ids():
    """Fetch a randomized sample of authors with OpenAlex IDs."""
    data = await get_sample_unfiltered(20, 20)
    if has_api_error(data):
        return data
    researchers_by_id = {}
    for result in data["results"]:
        num_authors = len(result["authorships"])
        rand_index = random.randint(0, num_authors - 1)
        author = result["authorships"][rand_index]
        openalex_id = rm_id_prefix(author["author"]["id"])
        orcid = rm_id_prefix(author["author"]["orcid"])
        display_name = author["author"]["display_name"]
        raw_name = author["raw_author_name"]
        researchers_by_id[openalex_id] = {
            "orcid": orcid,
            "display_name": display_name,
            "raw_name": raw_name,
            "team_size": num_authors,
        }

    researchers = []
    for id, author_info in researchers_by_id.items():
        researchers.append({
            "openalex_id": id,
            "orcid": author_info["orcid"],
            "raw_name": author_info["raw_name"], 
            "display_name": author_info["display_name"],
            "team_size": author_info["team_size"]
        })

    return {
        "count": len(researchers),
        "researchers": researchers 
    }


# Endpoint to fetch more information for a single author; needs their OpenAlex ID
@app.get("/api/openalex/id/{openalex_id}")
async def openalex_detailed_author_info(openalex_id: str):
    """Fetch detailed author information by OpenAlex ID."""
    num_datasets = await get_author_num_datasets_openalex(openalex_id)
    data = await get_author_info_openalex(openalex_id)
    cited_by_count = data["cited_by_count"]
    summary_stats = data["summary_stats"]
    display_name = data["display_name"]
    longest_name = data["longest_name"]
    parsed_longest_name = data["parsed_longest_name"]
    orcid = rm_id_prefix(data["orcid"])

    return {
        "openalex_id": openalex_id,
        "orcid": orcid,
        "display_name": display_name,
        "longest_name": longest_name,
        "num_datasets": num_datasets,
        "cited_by_count": cited_by_count,
        "summary_stats": summary_stats,
        "parsed_longest_name": parsed_longest_name
    }


# Endpoint to fetch more information for a single author; uses ORCID instead of OpenAlex ID
@app.get("/api/openalex/orcid/{orcid}")
async def openalex_detailed_author_info_by_orcid(orcid: str):
    """Fetch detailed author information by ORCID."""
    num_datasets = await get_author_num_datasets_openalex(orcid, use_orcid=True)
    data = await get_author_info_openalex(orcid, use_orcid=True)
    cited_by_count = data["cited_by_count"]
    summary_stats = data["summary_stats"]
    display_name = data["display_name"]
    longest_name = data["longest_name"]
    parsed_longest_name = data["parsed_longest_name"]
    orcid = rm_id_prefix(data["orcid"])
    openalex_id = rm_id_prefix(data["id"])

    return {
        "openalex_id": openalex_id,
        "orcid": orcid,
        "display_name": display_name,
        "longest_name": longest_name,
        "num_datasets": num_datasets,
        "cited_by_count": cited_by_count,
        "summary_stats": summary_stats,
        "parsed_longest_name": parsed_longest_name
    }


@app.get("/api/openalex/id/{openalex_id}/datasets")
async def openalex_author_datasets(openalex_id: str):
    """Fetch datasets authored by a researcher."""
    datasets = await get_datasets_by_researcher_openalex(openalex_id)
    results = []
    for d in datasets:
        results.append({
            "id": d.id,
            "doi": d.doi,
            "title": d.title,
            "type": d.type,
            "authors": d.authors
        })
    return {
        "num_datasets": len(datasets),
        "results": results
    }


@app.get("/api/openalex/works/{work_id}/cited_by")
async def openalex_works_citing_dataset(work_id: str):
    """Fetch works that cite a given work."""
    works = await get_citing_works_openalex(work_id)
    results = []
    for w in works:
        results.append({
            "id": w.id,
            "doi": w.doi,
            "title": w.title,
            "type": w.type,
            "authors": w.authors
        })
    return {
        "num_works": len(works),
        "results": results
    }


@app.get("/api/openalex/data")
async def get_random_s_index_data(sample_size: int = 10, seed: int = 0, csv: bool = False):
    """Fetch S-index data for a random sample of authors. Saves incrementally to CSV."""
    authors = await get_sample(sample_size, seed)
    if has_api_error(authors):
        return authors
    total_authors = len(authors)
    
    csv_path = create_csv_path(seed, sample_size)
    init_csv(csv_path)
    print(f"\n[Data Endpoint] Processing {total_authors} author(s) (seed={seed})")
    print(f"[Data Endpoint] Saving to: {csv_path}")
    
    start_time = time.time()
    processed_count = 0
    skipped = 0

    for i, author in enumerate(authors):
        openalex_id = author["openalex_id"]
        orcid = author["orcid"]
        name = author["display_name"]
        team_size = author["team_size"]
        elapsed = time.time() - start_time
        avg_time = elapsed / i if i > 0 else 0
        remaining = avg_time * (total_authors - i)
        eta_str = f"~{remaining:.0f}s remaining, avg {avg_time:.1f}s/author" if i > 0 else "estimating..."
        print(f"\n[{i+1}/{total_authors}] Author {openalex_id} - {name} ({eta_str})")

        try:
            # Check cited dataset count - skip S-index calculation if >MAX_CITED_DATASETS
            cited_dataset_count = await get_cited_dataset_count(openalex_id)
            print(f"  Cited datasets: {cited_dataset_count}")
            
            if cited_dataset_count > MAX_CITED_DATASETS:
                print(f"  [Skip] Too many cited datasets (>{MAX_CITED_DATASETS}), setting S-index to NA")
                s_index = pd.NA
            else:
                print(f"  Fetching datasets...")
                datasets = await get_datasets_by_researcher_openalex(openalex_id)
                s_index = await calculate_s_index(author["openalex_id"], datasets)
                print(f"  S-Index calculated: {s_index}")
                del datasets
            
            # Get domain/journal counts for ALL works (not just datasets)
            print(f"  Fetching work stats (domains & journals)...")
            domain_counts, pub_counts = await get_author_work_stats(openalex_id)
            
            stats = await get_author_stats(author["openalex_id"])
            print(f"  Fetched author stats (h-index: {stats['summary_stats']['h_index']})")
            h_index = stats["summary_stats"]["h_index"]
            cited_by_count = stats["cited_by_count"]
            num_datasets = await get_author_num_datasets_openalex(openalex_id)
            print(f"  Complete: {num_datasets} dataset(s) total")

            row = {
                "openalex_id": openalex_id,
                "orcid": orcid,
                "name": name,
                "team_size": team_size,
                "s-index": s_index,
                "h-index": h_index,
                "cited_by_count": cited_by_count,
                "num_datasets": num_datasets,
                "life_sciences": domain_counts["Life Sciences"],
                "social_sciences": domain_counts["Social Sciences"],
                "physical_sciences": domain_counts["Physical Sciences"],
                "health_sciences": domain_counts["Health Sciences"],
                "no_domain": domain_counts["no_domain"],
                "scientific_data_pubs": pub_counts[DataJournal.SCIENTIFIC_DATA_PUBS],
                "essd_pubs": pub_counts[DataJournal.ESSD_PUBS],
                "gigascience_pubs": pub_counts[DataJournal.GIGASCIENCE_PUBS],
                "bds_pubs": pub_counts[DataJournal.BDS_PUBS]
            }
            
            # Save row to CSV immediately
            append_row(csv_path, row)
            print(f"  [Saved] Row written to {csv_path}")
            processed_count += 1
            
        except Exception as e:
            skipped += 1
            print(f"  [Error] Skipping author {openalex_id}: {e}")

    # Calculate summary stats
    total_time = time.time() - start_time
    print(f"\n{'='*50}")
    print(f"[Summary Report]")
    print(f"  Authors processed: {processed_count}/{total_authors}")
    print(f"  Authors skipped:   {skipped}")
    print(f"  Total time:        {total_time:.1f}s")
    
    # Calculate more summary stats from the csv we just made
    if processed_count > 0:
        df = pd.read_csv(csv_path)
        print(f"  Avg time/author:   {total_time / processed_count:.2f}s")
        s_index_numeric = pd.to_numeric(df['s-index'], errors='coerce')
        print(f"  Avg S-index:       {s_index_numeric.mean():.2f} (median: {s_index_numeric.median():.0f})")
        print(f"  Avg H-index:       {df['h-index'].mean():.2f} (median: {df['h-index'].median():.0f})")
        print(f"  Avg datasets:      {df['num_datasets'].mean():.1f} (median: {df['num_datasets'].median():.0f})")
    print(f"{'='*50}\n")

    if csv:
        df = pd.read_csv(csv_path)
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{os.path.basename(csv_path)}"'
            }
        )

    return {
        "count": processed_count,
        "skipped": skipped,
        "csv_path": csv_path,
        "message": "Results saved to CSV. Use csv=true parameter to download."
    }
