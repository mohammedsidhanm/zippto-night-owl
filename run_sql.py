"""Builds the cleaned database from data/*.csv and answers the 12 questions.
Run from the repo root:  python run_sql.py"""
import csv, re, sqlite3, pathlib
ROOT = pathlib.Path(__file__).parent
DATA = ROOT
db = sqlite3.connect(ROOT / "zippto.db")

def load(table, file, types=None):
    with open(DATA / file, newline="") as f:
        r = csv.reader(f); head = next(r)
        cols = ",".join(f"{h} {(types or {}).get(h,'TEXT')}" for h in head)
        db.execute(f"DROP TABLE IF EXISTS {table}")
        db.execute(f"CREATE TABLE {table} ({cols})")
        db.executemany(f"INSERT INTO {table} VALUES ({','.join('?'*len(head))})", r)

for t in ["std","dedup","clean","refunds","base","store_nights","orders_econ"]:
    db.execute(f"DROP TABLE IF EXISTS {t}")
load("raw_orders","orders.csv",{"gmv":"REAL","discount":"REAL","delivery_fee":"REAL","promised_minutes":"INTEGER"})
load("stores","stores.csv"); load("customers","customers.csv")
load("experiment","experiment_assignment.csv")
load("rider_cost","cost_rider_by_hour.csv",{"hour":"INTEGER","rider_cost_per_order":"REAL"})
db.executescript((ROOT/"01_clean.sql").read_text()); db.commit()

blocks = re.split(r"^-- (Q\d+)\s*$", (ROOT/"02_questions.sql").read_text(), flags=re.M)[1:]
lines = ["# Answer table"]
for name, sql in zip(blocks[::2], blocks[1::2]):
    cur = db.execute(sql.strip()); head=[d[0] for d in cur.description]
    rows = cur.fetchall()
    lines += [f"\n## {name}", "| " + " | ".join(head) + " |", "|" + "---|"*len(head)]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in rows]
    lines += ["\n```sql", sql.strip(), "```"]
    print(name, head, rows)
(ROOT/"answers.md").write_text("\n".join(lines)+"\n")
