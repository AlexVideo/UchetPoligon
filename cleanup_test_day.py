import sqlite3, os

DB = os.path.join(os.path.dirname(__file__), "data", "uchet.db")
DATE = "2025-07-15"

con = sqlite3.connect(DB)
cur = con.cursor()

# Чистим данные на тестовую дату, чтобы суммарный VR был ровно 100 (30+70)
cur.execute("DELETE FROM acid_distribution WHERE date=?", (DATE,))
cur.execute("DELETE FROM daily_readings   WHERE date=?", (DATE,))
cur.execute("DELETE FROM acid_levels      WHERE date=?", (DATE,))

# Чистим все тестовые блоки и связанные данные
test_patterns = ['B_TEST_%', 'B_TMP%']
for pattern in test_patterns:
    cur.execute(f"DELETE FROM well_mode_history WHERE well_id IN (SELECT id FROM wells WHERE block_id IN (SELECT id FROM blocks WHERE block_no LIKE '{pattern}'))")
    cur.execute(f"DELETE FROM block_acidity_analyses WHERE block_id IN (SELECT id FROM blocks WHERE block_no LIKE '{pattern}')")
    cur.execute(f"DELETE FROM metal_analyses WHERE block_id IN (SELECT id FROM blocks WHERE block_no LIKE '{pattern}')")
    cur.execute(f"DELETE FROM wells WHERE block_id IN (SELECT id FROM blocks WHERE block_no LIKE '{pattern}')")
    cur.execute(f"DELETE FROM blocks WHERE block_no LIKE '{pattern}'")

# На всякий случай уберём тестовый бак, чтобы не было коллизий имён
cur.execute("DELETE FROM acid_tanks WHERE name='ССК-1'")

con.commit()
con.close()
print("OK: cleaned test day", DATE)
