"""Create (or update) the Metabase connection to the warehouse and a viewer test account.

The connection logs in as metabase_reader, which can only read the marts schema. The viewer account is a plain
user used to take screenshots; its password is generated into .env and never printed.

    python -I metabase/connect.py
"""

import os
import pathlib
import secrets
import string
import sys

import requests
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parent.parent
NAME = "Kenya money market funds warehouse"
VIEWER = {"first_name": "Money market funds", "last_name": "Viewer", "email": "viewer@moneymarketfunds.test"}


def main():
    env = ROOT / ".env"
    load_dotenv(env)
    if "MB_VIEWER_PASSWORD" not in os.environ:
        pw = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(20)) + "7"
        env.write_text(env.read_text() + f"MB_VIEWER_PASSWORD={pw}\n")
        load_dotenv(env, override=True)
    s = requests.Session()
    s.headers["x-api-key"] = os.environ["MB_API_KEY"]
    url = os.environ.get("MB_URL", "http://localhost:3000") + "/api"

    def call(method, path, body=None):
        r = s.request(method, url + path, json=body, timeout=120)
        if r.status_code >= 400:
            sys.exit(f"{method} {path} failed ({r.status_code}): {r.text[:400]}")
        return r.json() if r.content else None

    details = {"host": "host.docker.internal", "port": int(os.environ["WAREHOUSE_PORT"]),
               "dbname": os.environ["WAREHOUSE_DB"], "user": "metabase_reader",
               "password": os.environ["METABASE_READER_PASSWORD"], "ssl": False,
               "schema-filters-type": "inclusion", "schema-filters-patterns": "marts"}
    db = next((d for d in call("GET", "/database")["data"] if d["name"] == NAME), None)
    if db:
        call("PUT", f"/database/{db['id']}", {"details": details})
    else:
        db = call("POST", "/database", {"engine": "postgres", "name": NAME, "details": details})
    call("POST", f"/database/{db['id']}/sync_schema")

    users = call("GET", f"/user?query={VIEWER['email']}")["data"]
    user = next((u for u in users if u["email"] == VIEWER["email"]), None)
    if user:
        call("PUT", f"/user/{user['id']}/password", {"password": os.environ["MB_VIEWER_PASSWORD"]})
    else:
        call("POST", "/user", {**VIEWER, "password": os.environ["MB_VIEWER_PASSWORD"]})
    print(f"connection {db['id']} ({NAME}) synced, viewer account ready")


if __name__ == "__main__":
    main()
