from fastapi import FastAPI
from utils import remove_id_url_prefix as rm_id_prefix
import httpx
import random

app = FastAPI()

async def get_datacite_orcids():
    url = "https://api.test.datacite.org/dois?random=true&page[size]=1000"
    async with httpx.AsyncClient() as client:
        res = await client.get(url)

async def get_openalex_sample(sample: int, per_page: int, include_xpac: bool = False): 
    xpac = ''
    if include_xpac == True:
        xpac = "include_xpac=true&"
    url = f"https://api.openalex.org/works?{xpac}filter=type:types/dataset,has_orcid:true&sample={sample}&per-page={per_page}"
    async with httpx.AsyncClient() as client:
        res = await client.get(url)
        return res.json()

async def get_openalex_author_num_datasets(openalex_id: str, include_xpac: bool = False) -> int:
    xpac = ''
    if include_xpac == True:
        xpac = "include_xpac=true&"
    url = f"https://api.openalex.org/works?{xpac}filter=author.id:{openalex_id},type:dataset&per-page=1"
    async with httpx.AsyncClient() as client:
        res = await client.get(url)
        data = res.json()
        return data["meta"]["count"]
    
async def get_openalex_author_info(openalex_id: str, include_xpac: bool = False):
    if include_xpac == True:
        xpac = "include_xpac=true&"
    url = f"https://api.openalex.org/{openalex_id}"
    async with httpx.AsyncClient() as client:
        res = await client.get(url)
        data = res.json()
        return data


@app.get("/")
async def root():
    return {"message": "Hello World"}

#############################
# OPENALEX-BASED ENDPOINTS #
###########################

# Grabs some datasets and grabs basic author info for those with ORCIDS -- no randomization
@app.get("/api/openalex/orcid")
async def openalex_orcids():
    data = await get_openalex_sample(100, 20)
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
@app.get("/api/openalex/orcid/randomized")
async def openalex_rand_orcids():
    data = await get_openalex_sample(100, 20)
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


# Grabs some datasets and grabs basic author info for any with OpenAlex IDs* -- randomized**
# * Since this assumes OpenAlex IDs, it cannot be used with XPAC; we could add handling for cases where the id is null later,
#   but XPAC will flood the response with entries lacking an OpenAlex ID
#
# ** Randomized by selecting a random integer between 0 and (number of authors - 1) and using that as the index
@app.get("/api/openalex/id/randomized")
async def openalex_rand_ids():
    data = await get_openalex_sample(100, 20)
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
    num_datasets = await get_openalex_author_num_datasets(openalex_id)
    data = await get_openalex_author_info(openalex_id)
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
