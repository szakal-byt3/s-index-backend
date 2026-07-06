async def get_datasets_by_researcher_openalex(id: str, include_xpac: bool = False, use_orcid: bool = False) -> tuple[list[Work], dict[str,int], dict[str,int]]:
    xpac = ''
    cursor = '*'
    id_type = "id"
    if include_xpac == True:
        xpac = "include_xpac=true&"
    if use_orcid == True:
        id_type = "orcid"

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

    datasets = []
    client = app.state.http
    while True:
        url = f"https://api.openalex.org/works?{xpac}filter=author.{id_type}:{id},type:dataset,cited_by_count:>0&per-page=200&cursor={cursor}"
        res = await client.get(url)
        print("GD: res 1")
        res.raise_for_status()
        data = res.json()
        cursor = data["meta"]["next_cursor"]

        for dataset in data["results"]:
            authors = []
            ds_openalex_id = dataset["id"]
            doi = dataset["ids"]["doi"]
            title = dataset["title"]

            try:
                domain = dataset["primary_topic"]["domain"]["display_name"]
                if domain_counts.get(domain):
                    domain_counts[domain] += 1
                else:
                    domain_counts["no_domain"] += 1
            except KeyError:
                domain_counts["no_domain"] += 1
            except TypeError as e:
                if "NoneType" in str(e):
                    domain_counts["no_domain"] += 1

            try:
                publisher = dataset["primary_location"]["id"]
                if data_journal_counts.get(publisher):
                    data_journal_counts[publisher] += 1
            except KeyError:
                pass

            # field = dataset["primary_topic"]["field"]["display_name"]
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
                # field=field,
                authors=authors
            ))
        if cursor == None or data["results"] == []:
            break
    return datasets, domain_counts, data_journal_counts

    

async def get_citing_works_openalex(work_id: str, include_xpac: bool = False) -> list[Work]:
    xpac = ''
    cursor = '*'
    if include_xpac == True:
        xpac = "include_xpac=true&"
    
    works = []

    client = app.state.http
    while True:
        url = (
            f"https://api.openalex.org/works?{xpac}filter=cites:{work_id}&per-page=200"
            f"&select=id,doi,title,type,authorships,primary_topic&cursor={cursor}"
        )
        res = await client.get(url)
        print("CW: res 1")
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
        if cursor == None or data["results"] == []:
            break
    return works
