from fastapi import FastAPI
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from utils import remove_id_url_prefix as rm_id_prefix
import httpx
import random

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient()
    yield
    await app.state.http.aclose()

app = FastAPI(lifespan=lifespan)

@dataclass
class Work:
    id: str
    doi: str
    title: str
    type: str
    field: str
    authors: list

@dataclass
class Author:
    openalex_id: str = None
    orcid: str = None
    names: dict = field(default_factory=dict)

async def get_datacite_orcids():
    url = "https://api.test.datacite.org/dois?random=true&page[size]=1000"
    client = app.state.http
    res = await client.get(url)

async def get_sample_unfiltered(sample: int, per_page: int, include_xpac: bool = False): 
    xpac = ''
    if include_xpac == True:
        xpac = "include_xpac=true&"
    url = f"https://api.openalex.org/works?{xpac}filter=type:types/dataset,authors_count:>0&sample={sample}&per-page={per_page}"
    client = app.state.http
    res = await client.get(url)
    return res.json()

async def check_for_openalex_id(orcid: str) -> str | None:
    client = app.state.http
    url = f"https://api.openalex.org/authors/https://orcid.org/{orcid}?select=id,orcid"
    
    try:
        res = await client.get(url)
        res.raise_for_status()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None
        else:
            raise

    data = res.json()
    if data["id"] != None:
        return data["id"]
    return None

async def get_sample(target_sample_size: int, seed: int, include_xpac: bool = False) -> list:
    # Check for valid target sample size
    max_sample = 10000
    sample_factor = 2
    sample = target_sample_size * sample_factor
    if sample > max_sample:
        return {
            "error": "Target sample size too large",
            "message": f"Please keep target sample size <= {max_sample / sample_factor}"
        }

    xpac = '' if not include_xpac else "include_xpac=true&"
    researchers_by_id = {}
    client = app.state.http
    cur_page = 1
    per_page = 200
    last_page = -(-sample // per_page)  #  -(-a // b) ceiling int division
    
    while len(researchers_by_id) < target_sample_size:
        url = (
            f"https://api.openalex.org/works?{xpac}"
            f"filter=type:types/dataset,authors_count:>0&sample={sample}&seed={seed}"
            f"&per-page={per_page}&page={cur_page}&select=authorships"
        )

        res = await client.get(url)
        data = res.json()

        for result in data["results"]:
            indexes_with_ids = []
            for i in range(len(result["authorships"])):
                cur_author_id = rm_id_prefix(result["authorships"][i]["author"]["id"])
                cur_author_orcid = rm_id_prefix(result["authorships"][i]["author"]["orcid"])
 
                # Guard against A9999999999 -- these are "null" authors: 
                if cur_author_id == "A9999999999":
                    continue

                if cur_author_id != None:
                    indexes_with_ids.append(i)

                # If orcid available, run additional check for OpenAlex ID
                elif cur_author_orcid != None:
                    id_check = await check_for_openalex_id(cur_author_orcid)
                    if id_check != None:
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
            researchers_by_id[openalex_id] = {
                "orcid": orcid,
                "display_name": display_name,
                "raw_name": raw_name
            }
        
        cur_page += 1
        if cur_page > last_page or data["results"] == []:
            break

    researchers = []
    for id, author_info in researchers_by_id.items():
        researchers.append({
            "openalex_id": id,
            "orcid": author_info["orcid"],
            "raw_name": author_info["raw_name"], 
            "display_name": author_info["display_name"]
        })

    return researchers

async def get_author_num_datasets_openalex(id: str, include_xpac: bool = False, use_orcid: bool = False) -> int:
    xpac = ''
    id_type = "id"
    if include_xpac == True:
        xpac = "include_xpac=true&"
    if use_orcid == True:
        id_type = "orcid"
    url = f"https://api.openalex.org/works?{xpac}filter=author.{id_type}:{id},type:dataset&per-page=1"
    client = app.state.http
    res = await client.get(url)
    res.raise_for_status()
    data = res.json()
    return data["meta"]["count"]
    
async def get_author_info_openalex(id: str, include_xpac: bool = False, use_orcid: bool = False):
    xpac = ''
    if include_xpac == True:
        xpac = "include_xpac=true&"
    if use_orcid == True:
        id = f"https://orcid.org/{id}"
    url = f"https://api.openalex.org/authors/{id}"
    client = app.state.http
    res = await client.get(url)
    res.raise_for_status()
    data = res.json()
    return data


async def get_datasets_by_researcher_openalex(id: str, include_xpac: bool = False, use_orcid: bool = False) -> list[Work]:
    xpac = ''
    cursor = '*'
    id_type = "id"
    if include_xpac == True:
        xpac = "include_xpac=true&"
    if use_orcid == True:
        id_type = "orcid"

    datasets = []
    client = app.state.http
    while True:
        url = f"https://api.openalex.org/works?{xpac}filter=author.{id_type}:{id},type:dataset&per-page=200&cursor={cursor}"
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()
        cursor = data["meta"]["next_cursor"]

        for dataset in data["results"]:
            authors = []
            ds_openalex_id = dataset["id"]
            doi = dataset["ids"]["doi"]
            title = dataset["title"]
            field = dataset["primary_topic"]["field"]["display_name"]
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
                authors.append({
                    "openalex_id"
                })
            datasets.append(Work(
                id=ds_openalex_id,
                doi=doi,
                title=title,
                type=work_type,
                field=field,
                authors=authors
            ))
        if cursor == None or data["results"] == None:
            break
    return datasets
    

async def get_citing_works_openalex(work_id: str, include_xpac: bool = False) -> list[Work]:
    xpac = ''
    cursor = '*'
    id_type = "id"
    if include_xpac == True:
        xpac = "include_xpac=true&"
    
    works = []

    client = app.state.http
    while True:
        url = f"https://api.openalex.org/works?filter=cites:{work_id}&per-page=200&cursor={cursor}"
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()
        cursor = data["meta"]["next_cursor"]

        for work in data["results"]:
            authors = []
            id = rm_id_prefix(work["id"])
            doi = work["doi"]
            work_type = work["type"]
            field = work["primary_topic"]["field"]["display_name"]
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
                field=field,
                authors=authors
            ))
        if cursor == None or data["results"] == None:
            break
    return works


def get_coauthors(id: str, work: Work) -> tuple[list[Author], Author]:
    coauthors = []
    for author in work.authors:
        if author.id != id:
            coauthors.append(author)
        else:
            selected_author = author
    return coauthors, selected_author


def is_publication(work_type: str) -> bool:
    pub_types = ["article", "book-chapter", "dissertation", "preprint", "book", "review", "letter", "report"]
    if work_type in pub_types:
        return True
    return False


async def has_direct_publication(id: str) -> bool:
    client = app.state.http
    citing_works = get_citing_works_openalex(id)
    for work in citing_works:
        if is_publication(work):
            return True
    return False


async def calculate_s_index(id: str, include_xpac: bool = False, use_orcid: bool = False) -> int:
    datasets = await get_datasets_by_researcher_openalex(id, include_xpac, use_orcid)
    all_valid_users = set()

    for dataset in datasets:
        coauthors, author = get_coauthors(id, dataset)
        users = set()
        valid_users = set()
        citing_works = await get_citing_works_openalex(dataset.id, include_xpac)
        
        for work in citing_works:
            if work.type == "dataset":
                if await has_direct_publication(work.id):
                    users.update(work.authors)

            elif is_publication(work.type):
                users.update(work.authors)
        
        valid_users.update(users.difference_update(coauthors))
        all_valid_users.update(valid_users)
    all_valid_users.remove(author)

    return len(all_valid_users)

#===================#
# GENERAL ENDPOINTS #
#===================#

@app.get("/")
async def root():
    return {"message": "Hello World"}

#==========================#
# OPENALEX-BASED ENDPOINTS #
#==========================#

# Grabs some datasets and grabs basic author info for those with ORCIDS -- no randomization
@app.get("/api/openalex/orcid")
async def openalex_orcids():
    data = await get_sample_unfiltered(20, 20)
    researchers_by_orcid = {}
    for result in data["results"]:
        for author in result["authorships"]:
            if author["author"]["orcid"] != None:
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
    data = await get_sample_unfiltered(20, 20)
    researchers_by_orcid = {}
    for result in data["results"]:
        indexes_with_orcids = []
        for i in range(len(result["authorships"])):
            if result["authorships"][i]["author"]["orcid"] != None:
                indexes_with_orcids.append(i)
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
    data = await get_sample_unfiltered(20, 20)
    researchers_by_id = {}
    for result in data["results"]:
        author = result["authorships"][rand_index]
        openalex_id = rm_id_prefix(author["author"]["id"])
        orcid = rm_id_prefix(author["author"]["orcid"])
        num_authors = len(result["authorships"])
        rand_index = random.randint(0, num_authors - 1)
        display_name = author["author"]["display_name"]
        raw_name = author["raw_author_name"]
        researchers_by_id[openalex_id] = {
            "orcid": orcid,
            "display_name": display_name,
            "raw_name": raw_name,
        }

    researchers = []
    for id, author_info in researchers_by_id.items():
        researchers.append({
            "openalex_id": id,
            "orcid": author_info["orcid"],
            "raw_name": author_info["raw_name"], 
            "display_name": author_info["display_name"],
            "team_size": num_authors
        })

    return {
        "count": len(researchers),
        "researchers": researchers 
    }


# Endpoint to fetch more information for a single author; needs their OpenAlex ID
@app.get("/api/openalex/id/{openalex_id}")
async def openalex_detailed_author_info(openalex_id: str):
    num_datasets = await get_author_num_datasets_openalex(openalex_id)
    data = await get_author_info_openalex(openalex_id)
    cited_by_count = data["cited_by_count"]
    summary_stats = data["summary_stats"]
    longest_name = data["longest_name"]
    parsed_longest_name = data["parsed_longest_name"]
    orcid = rm_id_prefix(data["orcid"])

    return {
        "openalex_id": openalex_id,
        "orcid": orcid,
        "longest_name": longest_name,
        "num_datasets": num_datasets,
        "cited_by_count": cited_by_count,
        "summary_stats": summary_stats,
        "parsed_longest_name": parsed_longest_name
    }


# Endpoint to fetch more information for a single author; uses ORCID instead of OpenAlex ID
@app.get("/api/openalex/orcid/{orcid}")
async def openalex_detailed_author_info(orcid: str):
    num_datasets = await get_author_num_datasets_openalex(orcid, use_orcid=True)
    data = await get_author_info_openalex(orcid, use_orcid=True)
    cited_by_count = data["cited_by_count"]
    summary_stats = data["summary_stats"]
    longest_name = data["longest_name"]
    parsed_longest_name = data["parsed_longest_name"]
    orcid = rm_id_prefix(data["orcid"])
    openalex_id = rm_id_prefix(data["id"])

    return {
        "openalex_id": openalex_id,
        "orcid": orcid,
        "longest_name": longest_name,
        "num_datasets": num_datasets,
        "cited_by_count": cited_by_count,
        "summary_stats": summary_stats,
        "parsed_longest_name": parsed_longest_name
    }


@app.get("/api/openalex/id/{openalex_id}/datasets")
async def openalex_author_datasets(openalex_id: str):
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

