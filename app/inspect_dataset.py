
import json
from pathlib import Path

DATASET_DIR = Path("../dataset")

files = [
    "restaurants.json",
    "dishes.json",
    "intents.json"
]

for filename in files:
    file_path = DATASET_DIR / filename

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    print("\n" + "=" * 50)
    print("FILE:", filename)
    print("DATA TYPE:", type(data).__name__)

    if isinstance(data, list):
        print("NUMBER OF RECORDS:", len(data))

        if data:
            print("FIRST RECORD:")
            print(json.dumps(data[0], indent=2))

    elif isinstance(data, dict):
        print("TOP LEVEL KEYS:", list(data.keys()))

        for key, value in data.items():
            if isinstance(value, list):
                print(f"{key}: {len(value)} records")
                if value:
                    print("FIRST RECORD:")
                    print(json.dumps(value[0], indent=2))
                break
