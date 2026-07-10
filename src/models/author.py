from dataclasses import dataclass, field


@dataclass
class Author:
    openalex_id: str | None = None
    orcid: str | None = None
    names: dict = field(default_factory=dict)
