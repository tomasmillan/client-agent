import json
import sqlite3
import sys

from database import create_user, get_user_id, init_db, save_prospect

SQLITE_PATH = "data/clients.db"


def read_sqlite():
    connection = sqlite3.connect(SQLITE_PATH)
    connection.row_factory = sqlite3.Row
    tables = [row["name"] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    users = connection.execute("SELECT * FROM users").fetchall() if "users" in tables else []

    prospects = []
    for table in ("prospects", "prospects_legacy"):
        if table in tables:
            prospects += [dict(row) for row in connection.execute(f"SELECT * FROM {table}").fetchall()]
    connection.close()
    return users, prospects


def migrate(owner_username):
    init_db()
    users, prospects = read_sqlite()

    user_ids = {}
    for user in users:
        new_id = create_user(user["username"], None, password_hash=user["password_hash"], salt=user["salt"])
        if new_id is None:
            new_id = get_user_id(user["username"])
            print(f"El usuario {user['username']} ya existía en Supabase.")
        else:
            print(f"Usuario copiado: {user['username']}")
        user_ids[user["id"]] = new_id

    owner_id = get_user_id(owner_username)
    if owner_id is None:
        print(f"No existe el usuario '{owner_username}' en Supabase. Creá la cuenta desde la página y volvé a correr esto.")
        return

    copied = 0
    for prospect in prospects:
        user_id = user_ids.get(prospect.get("user_id"), owner_id)
        prospect["signals"] = json.loads(prospect.get("signals") or "[]")
        if save_prospect(user_id, prospect) is not None:
            copied += 1
    print(f"Negocios copiados: {copied} de {len(prospects)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python3 migrate_to_supabase.py <tu_usuario>")
        sys.exit(1)
    migrate(sys.argv[1])
