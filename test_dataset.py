
from app.data_loader import (
    load_restaurants,
    load_dishes,
    load_intents
)

# Load original competition data
restaurants = load_restaurants()
dishes = load_dishes()
intents = load_intents()

print("===== DATASET VALIDATION =====")

print("Restaurants:", len(restaurants))
print("Dishes:", len(dishes))
print("Intents:", len(intents))

print("\nFirst restaurant:")
print(restaurants[0])

print("\nFirst dish:")
print(dishes[0])

print("\nFirst intent:")
print(intents[0])

# Verify original IDs
assert restaurants[0]["id"] == "R001"
assert dishes[0]["id"] == "D0001"

print("\nDataset loaded and validated!")
