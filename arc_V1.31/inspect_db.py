import sqlite3
import os
import sys

print("Starting inspect_db.py")
db_path = "brain.db"
print(f"Checking for database at: {os.path.abspath(db_path)}")
if not os.path.exists(db_path):
    print(f"Error: {db_path} not found")
    sys.exit(1)

print("Opening connection...")
conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row

print("--- Knowledge Count by Source ---")
cursor = conn.execute("SELECT source, COUNT(*) as cnt FROM knowledge GROUP BY source")
for row in cursor:
    print(f"Source: {row['source']}, Count: {row['cnt']}")

print("\n--- Recent 10 Entries ---")
cursor = conn.execute("SELECT id, title, source, created_at FROM knowledge ORDER BY created_at DESC LIMIT 10")
for row in cursor:
    print(f"ID: {row['id']}, Source: {row['source']}, Date: {row['created_at']}, Title: {row['title']}")

conn.close()
