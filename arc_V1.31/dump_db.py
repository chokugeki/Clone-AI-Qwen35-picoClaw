import sqlite3

conn = sqlite3.connect('brain.db')
conn.row_factory = sqlite3.Row
c = conn.cursor()
c.execute('SELECT id, source, title, created_at FROM knowledge ORDER BY id DESC LIMIT 50')
print("ID | Source | Date | Title")
print("-" * 50)
for r in c.fetchall():
    print(f"{r['id']} | {r['source']} | {r['created_at']} | {r['title']}")
conn.close()
