def get_coauthor_ids(id: str, work: Work) -> list[str]:
    coauthor_ids: list[str] = []
    selected_author_found = False

    for author in work.authors:
        if author.openalex_id != id:
            coauthor_ids.append(author.openalex_id)
        else:
            selected_author_found = True

    if not selected_author_found:
        raise Exception("Main author not found in work")
    
    return coauthor_ids


async def calculate_s_index_for_sample(id: str, datasets: list[Work], include_xpac: bool = False) -> int:
    if not datasets:
        return 0
    print("SI: res 1")
    all_valid_users: set[str] = set()

    for dataset in datasets:
        coauthors = get_coauthor_ids(id, dataset)
        users: set[str] = set()

        citing_works = await get_citing_works_openalex(dataset.id, include_xpac)
        print("SI: res 2")
        
        for work in citing_works:
            if work.type == "dataset":
                if await has_direct_publication(work.id):
                    print("SI: res 3")
                    users.update(work.get_openalex_ids())

            elif is_publication(work.type):
                users.update(work.get_openalex_ids())
        
        users.difference_update(coauthors)
        all_valid_users.update(users)
    all_valid_users.discard(id)

    return len(all_valid_users)