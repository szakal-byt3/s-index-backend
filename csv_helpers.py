import os
import pandas as pd
from datetime import datetime

CSV_COLUMNS = [
    "openalex_id", "orcid", "name", "team_size", "s-index", "h-index", "cited_by_count",
    "num_datasets", "life_sciences", "social_sciences", "physical_sciences",
    "health_sciences", "no_domain", "scientific_data_pubs", "essd_pubs",
    "gigascience_pubs", "bds_pubs"
]

def create_csv_path(seed: int, sample_size: int) -> str:
    """Generate a unique CSV file path with seed, sample size, and timestamp."""
    data_dir = "data"
    os.makedirs(data_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(data_dir, f"s_index_seed{seed}_n{sample_size}_{timestamp}.csv")

def init_csv(csv_path: str) -> None:
    """Initialize a new CSV file with headers."""
    df = pd.DataFrame(columns=CSV_COLUMNS)
    df.to_csv(csv_path, index=False)

def append_row(csv_path: str, row: dict) -> None:
    """Append a single row to an existing CSV file."""
    df = pd.DataFrame([row], columns=CSV_COLUMNS)
    df.to_csv(csv_path, mode='a', header=False, index=False)
