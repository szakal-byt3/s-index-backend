from dataclasses import dataclass

@dataclass
class Author:
    openalex_id: str = None
    orcid: str = None
    names: dict = field(default_factory=dict)