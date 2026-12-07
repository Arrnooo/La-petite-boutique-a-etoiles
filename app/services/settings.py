def get(conn, cle: str, defaut: str | None = None) -> str | None:
    row = conn.execute("SELECT valeur FROM settings WHERE cle = ?", (cle,)).fetchone()
    return row["valeur"] if row else defaut


def get_int(conn, cle: str, defaut: int = 0) -> int:
    try:
        return int(get(conn, cle, str(defaut)))
    except (TypeError, ValueError):
        return defaut


def set_(conn, cle: str, valeur) -> None:
    conn.execute(
        "INSERT INTO settings(cle, valeur) VALUES (?, ?) "
        "ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur",
        (cle, str(valeur)),
    )
