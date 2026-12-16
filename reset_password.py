import secrets
import sys
from getpass import getpass

from database import get_cursor, hash_password


def reset_password(username, new_password):
    salt = secrets.token_hex(16)
    with get_cursor() as cursor:
        cursor.execute(
            "UPDATE users SET password_hash = %s, salt = %s WHERE LOWER(username) = LOWER(%s) RETURNING id",
            (hash_password(new_password, salt), salt, username.strip()),
        )
        user = cursor.fetchone()
        if user is None:
            return False
        cursor.execute("DELETE FROM sessions WHERE user_id = %s", (user["id"],))
    return True


def list_usernames():
    with get_cursor() as cursor:
        cursor.execute("SELECT username FROM users ORDER BY id")
        return [row["username"] for row in cursor.fetchall()]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python3 reset_password.py <usuario>")
        print("Usuarios que existen:", ", ".join(list_usernames()) or "ninguno")
        sys.exit(1)

    new_password = getpass("Nueva contraseña (no se ve mientras escribís): ")
    if len(new_password) < 6:
        print("La contraseña tiene que tener al menos 6 caracteres.")
        sys.exit(1)
    if getpass("Repetila: ") != new_password:
        print("No coinciden. Probá de nuevo.")
        sys.exit(1)

    if reset_password(sys.argv[1], new_password):
        print("Listo, contraseña cambiada. Iniciá sesión con la nueva.")
    else:
        print("Ese usuario no existe. Usuarios que existen:", ", ".join(list_usernames()) or "ninguno")
