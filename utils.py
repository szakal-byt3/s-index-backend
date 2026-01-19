import re

def remove_id_url_prefix(s: str):
    try:
        return re.sub(r'https?.+\/', '', s)
    except TypeError as e:
        if "got 'NoneType'" in str(e):
            return None
        else:
            raise
