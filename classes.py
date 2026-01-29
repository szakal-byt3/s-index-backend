from dataclasses import dataclass, field

@dataclass
class Work:
    id: str
    doi: str
    title: str
    type: str
    # field: str
    authors: list

    def get_openalex_ids(self) -> set[str]:
        return {
            a.openalex_id for a in self.authors if getattr(a, "openalex_id", None)
        }

@dataclass
class Author:
    openalex_id: str = None
    orcid: str = None
    names: dict = field(default_factory=dict)
