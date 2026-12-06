import json, sqlite3

SCHEMA = """
create table if not exists calls(id text primary key, day int, outcome text, score int, tier text);
create table if not exists findings(call_id text, invariant text, severity text, status text, source text, turn int, evidence text, explanation text);
create index if not exists f_call on findings(call_id);
create index if not exists f_inv on findings(invariant, severity, status);
create table if not exists transcripts(id text primary key, json text);
create table if not exists errors(line int, reason text, raw text);
"""


def open_db(path):
    con = sqlite3.connect(path, timeout=30)  # waits on a locked db instead of failing
    con.execute("pragma journal_mode=wal")
    con.execute("pragma synchronous=normal")
    con.executescript(SCHEMA)
    return con


def save(con, batch):
    """batch: [(call, findings, outcome, score, tier)]. One transaction; safe to rerun (replaces by call id)."""
    ids = [(c["id"],) for c, *_ in batch]
    with con:
        con.executemany("delete from findings where call_id=?", ids)
        con.executemany("delete from transcripts where id=?", ids)
        con.executemany("insert or replace into calls values(?,?,?,?,?)", [(c["id"], c.get("day", 0), o, s, t) for c, _, o, s, t in batch])
        con.executemany("insert into findings values(?,?,?,?,?,?,?,?)",
                        [(c["id"], f["invariant"], f["severity"], f["status"], f["source"], f["turn"], f["evidence"], f["explanation"])
                         for c, fs, *_ in batch for f in fs])
        con.executemany("insert into transcripts values(?,?)", [(c["id"], json.dumps(c, ensure_ascii=False)) for c, fs, *_ in batch if fs])


def save_errors(con, rows):
    with con:
        con.executemany("insert into errors values(?,?,?)", rows)
