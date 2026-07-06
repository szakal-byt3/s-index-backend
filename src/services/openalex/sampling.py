async def get_sample_unfiltered(sample: int, per_page: int, include_xpac: bool = False): 
    xpac = ''
    if include_xpac == True:
        xpac = "include_xpac=true&"
    url = f"https://api.openalex.org/works?{xpac}filter=type:types/dataset,authors_count:>0&sample={sample}&per-page={per_page}"
    client = app.state.http
    res = await client.get(url)
    return res.json()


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