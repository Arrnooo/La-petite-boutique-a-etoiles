# ⭐ Banque à étoiles

Petite application web familiale pour gérer un système d'« étoiles » de récompense pour les enfants :
les parents créditent des étoiles (checklist de bons comportements, paye hebdomadaire), les enfants les
dépensent dans une boutique de privilèges. Elle tourne dans un conteneur LXC sur Proxmox et s'utilise
depuis les téléphones des parents (accès via WireGuard).

> **Statut : V1.1.** Le code applicatif est couvert par des tests automatisés (31 tests). Les scripts
> d'installation Proxmox et le projet Android ont été vérifiés syntaxiquement mais **pas exécutés sur un vrai
> Proxmox ni compilés/testés sur un vrai téléphone** par l'auteur : au premier essai, surveillez les sorties
> et signalez tout écart.

## Fonctionnalités (V1)

- **Plusieurs enfants**, chacun avec un compte courant (et un compte épargne déjà prévu dans la base pour la V2).
- **Boutique des privilèges** : l'enfant remplit son panier (plusieurs articles, quantités) et valide avec son **PIN à 4 chiffres**.
  Le catalogue est relu à chaque ouverture de la page : un prix modifié par un parent est toujours à jour.
- **Achats « à honorer »** : chaque exemplaire acheté est suivi (`à honorer` → `honoré`, `reporté` ou `annulé`).
  Annulation = remboursement, avec en option une **compensation** (20 % par défaut, arrondie au supérieur) versée à l'enfant.
- **Checklist du jour** : un tap par bon comportement, **une seule fois par enfant, par bonus et par jour** (anti-doublon).
  Bonus « weekend » disponibles samedi et dimanche. Rattrapage possible sur 7 jours ; une erreur se corrige par une écriture inverse.
- **Paye hebdomadaire automatique** (2 étoiles par défaut), une seule fois par enfant et par semaine ISO. Pas de paye rétroactive à la création d'un enfant.
- **Relevé de compte** : chaque mouvement porte un commentaire, le parent qui l'a fait, la date et le solde après opération.
  Ajout/retrait manuel possible (commentaire obligatoire).
- **Paramètres protégés** par un **code parent à 6 chiffres** (verrouillage après 3 essais, reverrouillage automatique après 2 min d'inactivité) :
  enfants (ajout, prénom, PIN, activation), catalogues, réglages, noms des parents, code.
- **Deux parents** : chaque téléphone retient « je suis papa / maman » pour la traçabilité.
- **Synchronisation entre téléphones** : toutes les 5 s, les pages ouvertes vérifient si quelque chose a changé sur le serveur
  (autre parent, autre téléphone, prix modifié…) et se rechargent. Si vous êtes en train de saisir (panier, PIN, formulaire),
  un bandeau propose de recharger au lieu de vous faire perdre la saisie. Un bandeau rouge signale un serveur injoignable.
- **Sauvegarde quotidienne** de la base (14 jours conservés) en plus des sauvegardes Proxmox.

### Règles de fonctionnement

| Règle | Détail |
|---|---|
| Registre immuable | La table `ledger` est protégée par des triggers SQLite : aucune ligne ne peut être modifiée ni supprimée. Le solde est la somme du registre. |
| Pas de découvert | Un paiement ou retrait qui ferait passer le solde sous 0 est refusé. |
| Prix figés | Chaque achat mémorise le prix payé ; changer le catalogue n'affecte pas l'existant. |
| Atomicité | Paiement, annulation, remboursement et compensation s'écrivent dans une seule transaction. |
| PIN | Haché (scrypt), 3 essais puis blocage de 5 min (débloquable par un parent). |
| Connexion obligatoire | Tout passe par le serveur : un seul solde, pas de double dépense entre deux téléphones. |

### Valeurs initiales (modifiables dans l'onglet Paramètres)

Reprises de la fiche « Boutique des privilèges », avec des prix ×2 pour que l'épargne ait un intérêt
(gain typique estimé à ~25 ⭐/semaine, **hypothèse à ajuster**) :

| Privilège | ⭐ | | Bonus | ⭐ |
|---|---|---|---|---|
| Dessin animé du weekend | 10 | | Se lever directement | 1 / jour |
| Jeu de société en famille | 10 | | S'habiller directement | 1 / jour |
| Grande ou 2ème histoire | 15 | | Brossage de dents correct | 1 / jour |
| Atelier avec papa ou maman | 20 | | Petit-déjeuner dans les temps | 1 / jour |
| Choisir le goûter | 20 | | Participation aux tâches (weekend) | 1 / jour |
| Choisir le repas | 30 | | Comportement au top (weekend) | 1 / jour |
| Fourniture créative | 40 | | Paye hebdomadaire | 2 / semaine |
| Papeterie | 40 | | | |
| Activité / sortie en famille | 60 | | | |

## Installation sur Proxmox

Prérequis : Proxmox VE 7/8 avec accès Internet depuis l'hôte (téléchargement du modèle Debian) et depuis le conteneur (paquets Debian et pip).

**Depuis une copie du projet** (par exemple après avoir dézippé l'archive sur l'hôte) :

```bash
cd etoiles   # ou le dossier où vous avez dézippé le projet
bash install/proxmox-install.sh
```

**Depuis GitHub** (le projet est cloné dans le conteneur) :

```bash
REPO_URL=https://github.com/Arrnooo/La-petite-boutique-a-etoiles.git bash -c "$(wget -qLO - https://raw.githubusercontent.com/Arrnooo/La-petite-boutique-a-etoiles/main/install/proxmox-install.sh)"
```

Le script crée un conteneur Debian 12 non privilégié (512 Mo de RAM, 4 Go de disque), installe Python, l'application
et un service `systemd`, puis affiche l'adresse (`http://<ip>:8000`).

Réglages possibles par variables d'environnement :

```bash
CTID=120 CT_NAME=etoiles STORAGE=local-lvm TEMPLATE_STORAGE=local BRIDGE=vmbr0 \
DISK_GB=4 RAM_MB=512 CORES=1 IP=192.168.1.50/24 GATEWAY=192.168.1.1 PORT=8000 \
bash install/proxmox-install.sh
```

Conseils : réservez l'IP du conteneur dans votre routeur ; vos téléphones y accèdent via WireGuard hors de la maison.

### Premier lancement

1. Ouvrez `http://<ip>:8000` sur un téléphone, choisissez **« Je suis Papa / Maman »** (une seule fois par téléphone).
2. Allez dans **⚙️ Paramètres** : choisissez votre **code parent à 6 chiffres**.
3. **Ajoutez les enfants** (prénom + PIN à 4 chiffres).
4. Ajustez catalogues et réglages si besoin. Pour le plein écran, utilisez l'appli Android (section ci-dessous) ; sinon, ajoutez un raccourci depuis le menu du navigateur.

### Mise à jour du serveur

Après avoir poussé la nouvelle version sur GitHub, sur l'hôte Proxmox :

```bash
pct exec <CTID> -- bash -c "cd /opt/etoiles && git pull --ff-only && bash install/setup.sh"
```

(ou, depuis une copie locale du projet : `bash install/proxmox-update.sh <CTID>`, qui fait aussi une copie de la base avant la mise à jour).

Une copie de la base est faite avant chaque mise à jour. Les données ne sont jamais écrasées.

### Données et sauvegardes

- Base : `/var/lib/etoiles/etoiles.db` (dans le conteneur) ; copies quotidiennes dans `/var/lib/etoiles/backups/`.
- Sauvegardez aussi le conteneur avec **vzdump** (Datacenter → Sauvegarde) : tout y est inclus.
- Restauration : arrêter le service (`systemctl stop etoiles`), remplacer `etoiles.db` par une copie, redémarrer.
- Logs : `journalctl -u etoiles -f`.

## Application Android (plein écran)

Une petite appli Android affiche le site en plein écran, sans barre de navigateur (le HTTP est accepté, pas besoin de certificat).
Elle ne contient aucune donnée : tout vit sur le serveur, donc **l'APK n'a jamais besoin d'être mise à jour** quand le serveur évolue.

- Au premier lancement, elle demande l'adresse du serveur (`http://<ip>:8000`), mémorisée ensuite.
- À chaque démarrage et à chaque retour au premier plan, la page est rechargée (aucun cache) ; pendant l'utilisation, elle se synchronise toutes les 5 s.
- Rien n'est stocké sur le téléphone : chaque action est enregistrée sur le serveur au moment où elle est faite, il n'y a donc rien à « envoyer » avant de quitter l'appli.
- Serveur injoignable (WireGuard coupé…) : une page d'erreur réessaie toutes les 5 s et permet de changer l'adresse.

### Obtenir l'APK (compilation par GitHub)

1. Poussez le dépôt sur GitHub (le dossier `android/` et `.github/workflows/apk.yml` doivent y être).
2. Onglet **Actions** → « Compiler l'APK Android » → **Run workflow** (se lance aussi à chaque modification du dossier `android/`). Compter quelques minutes.
3. Récupérez `banque-a-etoiles.apk` :
   - dans **Releases** (« APK Android (dernière version) ») : téléchargement direct depuis le téléphone ;
   - ou dans l'onglet Actions → l'exécution → *Artifacts* (archive zip à décompresser).
4. Sur le téléphone, ouvrez le fichier et autorisez l'installation depuis cette source. L'APK est signée avec votre propre clé (voir ci-dessous) : les mises à jour futures s'installent par-dessus la version existante.

### Clé de signature (secrets GitHub)

La compilation exige 3 secrets dans le dépôt (**Settings → Secrets and variables → Actions → New repository secret**) :

| Secret | Contenu |
|---|---|
| `KEYSTORE_BASE64` | le fichier `.jks` encodé en base64 (une seule ligne) |
| `KEYSTORE_PASSWORD` | mot de passe du magasin de clés (le même protège la clé : format PKCS12) |
| `KEY_ALIAS` | alias de la clé |

Pour créer votre propre clé (recommandé : elle ne quitte alors jamais votre ordinateur) :

```bash
keytool -genkeypair -keystore etoiles-release.jks -storetype PKCS12 -alias etoiles \
  -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Banque a etoiles, O=Famille"
base64 -w0 etoiles-release.jks      # à coller dans KEYSTORE_BASE64 (sous macOS : base64 -i fichier)
```

**Conservez le `.jks` et son mot de passe en lieu sûr, hors du dépôt** : sans eux, impossible de publier une mise à jour qui s'installe par-dessus l'ancienne
(il faudrait désinstaller l'appli). Si vous passez d'une ancienne APK « debug » à une APK signée, désinstallez d'abord l'ancienne.

Si la compilation échoue, ouvrez l'exécution dans l'onglet Actions et copiez le message d'erreur.

## Sécurité : ce qu'il faut savoir

- Pas de HTTPS ni de compte par utilisateur : l'application est faite pour un **réseau privé** (LAN + WireGuard).
  **Ne l'exposez pas sur Internet.**
- Le PIN et le code parent protègent contre les enfants, pas contre un attaquant du réseau local.
- L'identité « papa/maman » est un simple réglage du téléphone (traçabilité, pas authentification).

## Développement local

```bash
python3 -m venv venv && . venv/bin/activate
pip install -r requirements-dev.txt
pytest                                  # tests
uvicorn app.main:app --reload --port 8000   # base dans ./data/etoiles.db
```

Variables : `ETOILES_DB` (chemin de la base), `ETOILES_BACKUP_DIR`, `ETOILES_TZ` (défaut `Europe/Paris`).

## Structure

```
app/
  main.py          application FastAPI, tâches périodiques (paye, sauvegarde)
  db.py            schéma SQLite, transactions
  seed.py          catalogues et réglages initiaux
  services/        logique métier (ledger, achats, checklist, paye, enfants, auth, catalogues, sauvegarde)
  routes/          pages et paramètres
  templates/ static/  (sync.js : synchronisation toutes les 5 s)
tests/             tests pytest
install/           setup.sh (dans le conteneur), proxmox-install.sh, proxmox-update.sh
android/           projet Android (WebView plein écran), compilé par .github/workflows/apk.yml
docs/              logo (SVG et PNG)
```

## Feuille de route

- **V2** : compte épargne avec intérêts (proposition : 1 ⭐ pour 10 épargnées par mois, calculé sur le solde minimum du mois,
  arrondi à l'inférieur, plafond d'épargne de 100 ⭐ — taux, période et plafond paramétrables). Les comptes épargne existent déjà dans la base.
- **Modules ESP8266 + OLED** : route de lecture seule renvoyant uniquement le solde, avec un jeton par module (HTTP sur le LAN).
- **Installation PWA / HTTPS (optionnelle)** : abandonnée au profit de l'APK ; nécessiterait un domaine avec DNS gérable (ex. DuckDNS) et un proxy HTTPS.
- **NFC (optionnel)** : un test de lecture avec Chrome Android (Web NFC) était prévu avant toute décision ; nécessite HTTPS.
- **V3 (hypothétique)** : investissement d'un enfant sur l'autre.
