from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from contextlib import asynccontextmanager
from utils import remove_id_url_prefix as rm_id_prefix
from classes import Work, Author
from enums import DataJournal
import pandas as pd
import httpx
import random
import io

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient()
    yield
    await app.state.http.aclose()

app = FastAPI(lifespan=lifespan)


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
    datasets, domain_counts, pub_counts = await get_datasets_by_researcher_openalex(openalex_id)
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

@app.get("/api/openalex/data")
async def get_random_s_index_data(sample_size: int = 10, seed: int = 0, csv: bool = False):
    authors = await get_sample(sample_size, seed)
    print("EP: res 1")
    results = []

    for author in authors:
        openalex_id = author["openalex_id"]
        orcid = author["orcid"]
        name = author["display_name"]
        print(author["openalex_id"])
        datasets, domain_counts, pub_counts = await get_datasets_by_researcher_openalex(openalex_id)
        s_index = await calculate_s_index(author["openalex_id"], datasets)
        print("EP: res 2")
        stats = await get_author_stats(author["openalex_id"])
        print("EP: res 3")
        h_index = stats["summary_stats"]["h_index"]
        cited_by_count = stats["cited_by_count"]
        num_datasets = await get_author_num_datasets_openalex(openalex_id)
        print("EP: res 4")

        results.append({
            "openalex_id": openalex_id,
            "orcid": orcid,
            "name": name,
            "s-index": s_index,
            "h-index": h_index,
            "cited_by_count": cited_by_count,
            "num_datasets": num_datasets,
            "life_sciences": domain_counts["Life Sciences"],
            "social_sciences": domain_counts["Social Sciences"],
            "physical_sciences": domain_counts["Physical Sciences"],
            "health_sciences": domain_counts["Health Sciences"],
            "no_domain": domain_counts["no_domain"],
            "scientific_data_pubs": pub_counts[DataJournal.BDS_PUBS],
            "essd_pubs": pub_counts[DataJournal.ESSD_PUBS],
            "gigascience_pubs": pub_counts[DataJournal.GIGASCIENCE_PUBS],
            "bds_pubs": pub_counts[DataJournal.SCIENTIFIC_DATA_PUBS]
        })

    if csv:
        return constructCSV(results)

    return {
        "count": len(results),
        "results": results
    }