from dataclasses import dataclass

from src.models.author import Author


@dataclass
class Work:
    id: str
    doi: str | None
    title: str | None
    type: str | None
    authors: list[Author]

    def get_openalex_ids(self) -> set[str]:
        return {author.openalex_id for author in self.authors if author.openalex_id}
