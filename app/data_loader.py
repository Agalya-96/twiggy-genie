
import json
from pathlib import Path

# Find the main project directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Locate the official dataset
DATASET_DIR = PROJECT_ROOT / "dataset"


def load_json(filename):
    """Read a JSON file and return its contents."""

    file_path = DATASET_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(
            f"Dataset file not found: {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_restaurants():
    return load_json("restaurants.json")


def load_dishes():
    return load_json("dishes.json")


def load_intents():
    return load_json("intents.json")
