import os
import tempfile
import time

import database
from app import app

# Use a throwaway database so your real matches are untouched.
fd, path = tempfile.mkstemp(suffix=".db")
os.close(fd)
database.DB_NAME = path
database.init_db()

for i in range(500):
    won = i % 2 == 0
    database.add_match(
        f"2026-01-{i % 28 + 1:02d}", "Ascent", "Jett",
        "Win" if won else "Loss", 10 if won else -10,
    )

client = app.test_client()
start = time.perf_counter()
response = client.get("/")
elapsed = time.perf_counter() - start

print(f"Status {response.status_code}, page built in {elapsed:.3f} seconds")
os.remove(path)