from src.core.enums import DataJournal
from src.models.work import Work
from src.services.openalex.authors import get_author_num_datasets_openalex, get_author_stats
from src.services.openalex.sampling import get_sample
from src.services.openalex.works import get_citing_works_openalex, get_datasets_by_researcher_openalex
from src.services.s_index.publication_filter import has_direct_publication, is_publication
from src.services.openalex.authors import (
    get_author_num_datasets_openalex,
    get_author_stats,
    get_author_summary,
)


def get_coauthor_ids(id: str, work: Work) -> list[str]:
    coauthor_ids: list[str] = []
    selected_author_found = False

    for author in work.authors:
        if author.openalex_id != id:
            if author.openalex_id is not None:
                coauthor_ids.append(author.openalex_id)
        else:
            selected_author_found = True

    if not selected_author_found:
        raise ValueError("Main author not found in work")

    return coauthor_ids


async def calculate_s_index(id: str, datasets: list[Work], include_xpac: bool = False) -> int:
    if not datasets:
        return 0

    all_valid_users: set[str] = set()

    for dataset in datasets:
        coauthors = set(get_coauthor_ids(id, dataset))
        users: set[str] = set()

        citing_works = await get_citing_works_openalex(dataset.id, include_xpac)

        for work in citing_works:
            if work.type == "dataset":
                if await has_direct_publication(work.id):
                    users.update(work.get_openalex_ids())
            elif is_publication(work.type):
                users.update(work.get_openalex_ids())

        users.difference_update(coauthors)
        all_valid_users.update(users)

    all_valid_users.discard(id)
    return len(all_valid_users)


async def calculate_s_index_for_sample(
    sample_size: int = 10,
    seed: int = 0,
) -> list[dict]:
    authors = await get_sample(sample_size, seed)
    results: list[dict] = []

    for author in authors:
        openalex_id = author["openalex_id"]
        datasets, domain_counts, pub_counts = await get_datasets_by_researcher_openalex(openalex_id)
        s_index = await calculate_s_index(openalex_id, datasets)
        stats = await get_author_stats(openalex_id)
        num_datasets = await get_author_num_datasets_openalex(openalex_id)

        results.append(
            {
                "openalex_id": openalex_id,
                "orcid": author.get("orcid"),
                "name": author.get("display_name"),
                "s-index": s_index,
                "h-index": stats.get("summary_stats", {}).get("h_index"),
                "cited_by_count": stats.get("cited_by_count"),
                "num_datasets": num_datasets,
                "life_sciences": domain_counts["Life Sciences"],
                "social_sciences": domain_counts["Social Sciences"],
                "physical_sciences": domain_counts["Physical Sciences"],
                "health_sciences": domain_counts["Health Sciences"],
                "no_domain": domain_counts["no_domain"],
                "scientific_data_pubs": pub_counts[DataJournal.SCIENTIFIC_DATA_PUBS],
                "essd_pubs": pub_counts[DataJournal.ESSD_PUBS],
                "gigascience_pubs": pub_counts[DataJournal.GIGASCIENCE_PUBS],
                "bds_pubs": pub_counts[DataJournal.BDS_PUBS],
            }
        )

    return results


async def calculate_s_index_for_author(
    id: str,
    *,
    use_orcid: bool = False,
    include_xpac: bool = False,
) -> dict:
    author = await get_author_summary(
        id,
        include_xpac=include_xpac,
        use_orcid=use_orcid,
    )

    openalex_id = author["openalex_id"]

    datasets, domain_counts, pub_counts = await get_datasets_by_researcher_openalex(
        id,
        include_xpac=include_xpac,
        use_orcid=use_orcid,
    )

    s_index = await calculate_s_index(
        openalex_id,
        datasets,
        include_xpac=include_xpac,
    )

    stats = await get_author_stats(
        id,
        include_xpac=include_xpac,
        use_orcid=use_orcid,
    )

    return {
        "openalex_id": openalex_id,
        "orcid": author["orcid"],
        "name": author["longest_name"],
        "s-index": s_index,
        "h-index": stats.get("summary_stats", {}).get("h_index"),
        "cited_by_count": stats.get("cited_by_count"),
        "num_datasets": author["num_datasets"],
        "life_sciences": domain_counts["Life Sciences"],
        "social_sciences": domain_counts["Social Sciences"],
        "physical_sciences": domain_counts["Physical Sciences"],
        "health_sciences": domain_counts["Health Sciences"],
        "no_domain": domain_counts["no_domain"],
        "scientific_data_pubs": pub_counts[DataJournal.SCIENTIFIC_DATA_PUBS],
        "essd_pubs": pub_counts[DataJournal.ESSD_PUBS],
        "gigascience_pubs": pub_counts[DataJournal.GIGASCIENCE_PUBS],
        "bds_pubs": pub_counts[DataJournal.BDS_PUBS],
    }