"""Données initiales : parents, réglages, catalogues (d'après la fiche « Boutique des privilèges »)."""
import secrets

DEFAULT_SETTINGS = {
    "paye_hebdo": "2",            # étoiles versées chaque semaine (0 = désactivé)
    "penalite_pct": "20",         # compensation versée à l'enfant en cas d'annulation par un parent
    "verrou_essais": "3",         # essais de PIN/code avant verrouillage
    "verrou_minutes": "5",        # durée du verrouillage
    "timeout_parametres_s": "120",  # reverrouillage de l'onglet Paramètres
}

PRIVILEGES = [  # (emoji, nom, prix)
    ("🎬", "Choisir le dessin animé du weekend", 10),
    ("🎲", "Choisir le jeu de société en famille", 10),
    ("📖", "Choisir une grande ou 2ème histoire", 15),
    ("✂️", "Choisir un atelier avec papa ou maman", 20),
    ("🍪", "Choisir le goûter", 20),
    ("🧑‍🍳", "Choisir le repas", 30),
    ("🎨", "Fourniture créative (colle à paillettes, scotch à motif, yeux mobiles…)", 40),
    ("📒", "Papeterie (feuilles colorées, autocollants, carnets…)", 40),
    ("🎁", "Activité / sortie en famille", 60),
]

BONUS = [  # (emoji, nom, étoiles, fréquence)
    ("🌅", "Je me lève directement le matin", 1, "jour"),
    ("👕", "Je m'habille directement", 1, "jour"),
    ("🪥", "Je me brosse correctement les dents", 1, "jour"),
    ("🥣", "Je prends mon petit-déjeuner dans les temps", 1, "jour"),
    ("🧹", "Participation aux tâches de la maison", 1, "weekend"),
    ("😇", "Comportement au top", 1, "weekend"),
]


def seed_if_empty(conn) -> None:
    if conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0:
        conn.executemany("INSERT INTO settings(cle, valeur) VALUES (?, ?)", DEFAULT_SETTINGS.items())
        conn.execute("INSERT INTO settings(cle, valeur) VALUES ('secret_cookie', ?)", (secrets.token_hex(32),))
    if conn.execute("SELECT COUNT(*) FROM parents").fetchone()[0] == 0:
        conn.executemany("INSERT INTO parents(nom) VALUES (?)", [("Papa",), ("Maman",)])
    if conn.execute("SELECT COUNT(*) FROM catalog_items").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO catalog_items(emoji, nom, prix, ordre) VALUES (?, ?, ?, ?)",
            [(e, n, p, i) for i, (e, n, p) in enumerate(PRIVILEGES)],
        )
    if conn.execute("SELECT COUNT(*) FROM bonus_items").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO bonus_items(emoji, nom, etoiles, frequence, ordre) VALUES (?, ?, ?, ?, ?)",
            [(e, n, s, f, i) for i, (e, n, s, f) in enumerate(BONUS)],
        )
