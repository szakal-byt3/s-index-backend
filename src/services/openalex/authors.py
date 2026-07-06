async def check_for_openalex_id(orcid: str) -> str | None:
    client = app.state.http
    url = f"https://api.openalex.org/authors/https://orcid.org/{orcid}&select=id,orcid"
    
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


async def get_author_num_datasets_openalex(id: str, include_xpac: bool = False, use_orcid: bool = False) -> int:
    xpac = ''
    id_type = "id"
    if include_xpac == True:
        xpac = "include_xpac=true&"
    if use_orcid == True:
        id_type = "orcid"
    url = f"https://api.openalex.org/works?{xpac}filter=author.{id_type}:{id},type:dataset&per-page=1&select=id"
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


async def get_author_stats(id: str, include_xpac: bool = False, use_orcid: bool = False):
    xpac = ''
    if include_xpac == True:
        xpac = "include_xpac=true&"
    if use_orcid == True:
        id = f"https://orcid.org/{id}"
    url = f"https://api.openalex.org/authors/{id}&select=cited_by_count,summary_stats"
    client = app.state.http
    res = await client.get(url)
    res.raise_for_status()
    return res.json()