import re

def remove_id_url_prefix(s: str):
    """
    Remove URL prefix from OpenAlex IDs (e.g., 'https://openalex.org/A123' -> 'A123').
    
    Returns None if input is None. This explicit check is necessary because
    re.sub() raises TypeError on None input, and many OpenAlex fields (like orcid)
    can be null in the API response.
    """
    if s is None:
        return None
    return re.sub(r'https?.+\/', '', s)
