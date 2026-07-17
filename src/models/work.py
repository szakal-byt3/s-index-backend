from dataclasses import dataclass

from src.models.author import Author


@dataclass
class Work:
    id: str
    doi: str | None
    title: str | None
    type: str | None
    authors: list[Author]
    publication_year: int | None = None
    cited_by_count: int | None = None
