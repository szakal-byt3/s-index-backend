import re


def remove_id_url_prefix(s: str | None) -> str | None:
    if s is None:
        return None
    return re.sub(r'https?.+\/', '', s)
