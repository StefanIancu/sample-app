"""Rehearsal app for add-on -> database conversion (orkestr dev only).

Holds one Postgres connection and one Redis/Valkey connection open, pinging
both every 10 s, so the conversion's "does the app connect" check sees it.
/ reports what it can reach and a row count.
"""
import os
import threading
import time

import psycopg
import redis
from fastapi import FastAPI

app = FastAPI(title="db rehearsal")
state = {"pg": None, "kv": None, "pg_err": None, "kv_err": None}


def _loop():
    pg = kv = None
    while True:
        try:
            if os.getenv("DATABASE_URL"):
                if pg is None or pg.closed:
                    pg = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, connect_timeout=10)
                    pg.execute("CREATE TABLE IF NOT EXISTS visits (id serial PRIMARY KEY, at timestamptz DEFAULT now())")
                state["pg"] = pg.execute("SELECT count(*) FROM visits").fetchone()[0]
                state["pg_err"] = None
        except Exception as e:  # noqa: BLE001
            state["pg_err"], pg = str(e)[:200], None
        try:
            if os.getenv("REDIS_URL"):
                if kv is None:
                    kv = redis.Redis.from_url(os.environ["REDIS_URL"], socket_timeout=10)
                kv.ping()
                state["kv"] = kv.get("hits")
                state["kv_err"] = None
        except Exception as e:  # noqa: BLE001
            state["kv_err"], kv = str(e)[:200], None
        time.sleep(10)


threading.Thread(target=_loop, daemon=True).start()


@app.get("/")
def root():
    return {"message": "db rehearsal", **{k: (v.decode() if isinstance(v, bytes) else v) for k, v in state.items()}}


@app.get("/health")
def health():
    return {"status": "ok"}
