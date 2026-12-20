# Le Panier Solidaire 91

Plateforme de gestion des dons alimentaires entre les commerces et les associations d'aide alimentaire de l'Essonne. MVP réalisé pour le titre RNCP 36146 (Concepteur développeur de solutions digitales), sujet fictif.

Trois profils utilisent la même application web installable (PWA) :

- **Commerce** : déclare un lot en trois étapes, le redéclare, suit ce qu'il devient, confirme la remise.
- **Association** : consulte les lots disponibles compatibles avec son véhicule, réserve un lot sans conflit, confirme la collecte, annule une réservation.
- **Coordination** : valide les inscriptions, suit tous les lots, génère les attestations de don en PDF, consulte le bilan du trimestre.

## Pile technique

| Élément | Choix | Arbitrage |
|---|---|---|
| Framework | Django 6.1 (Python 3.13), pages rendues par le serveur | D-01 |
| Base de données | PostgreSQL 16 (SQLite possible en développement seulement) | D-02 |
| Réservation | Verrou de ligne `select_for_update` et contrainte d'unicité partielle | D-05 |
| Application mobile | PWA : manifeste, service worker, page hors ligne | D-04 |
| Attestations PDF | ReportLab (aucune dépendance système) | D-06 |
| Qualité et CI | Ruff (lint et formatage), tests Django, GitHub Actions avec PostgreSQL | D-07 |
| Hébergement | Conteneur Docker, Railway région EU West (Amsterdam) | D-03 |

## Installation locale

Prérequis : Python 3.12 ou plus récent, et PostgreSQL 16 (ou Docker).

```bash
git clone <url-du-depot> panier-solidaire-91
cd panier-solidaire-91
python -m venv .venv
source .venv/bin/activate            # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                 # puis adapter DATABASE_URL
```

Créer la base PostgreSQL (une seule fois) :

```bash
createdb panier
```

Les variables de `.env` doivent être chargées dans le terminal (`set -a; source .env; set +a` sous macOS et Linux). Sans `DATABASE_URL`, l'application utilise SQLite : c'est suffisant pour regarder les écrans, mais le test de concurrence des réservations est alors ignoré.

## Lancement

```bash
python manage.py migrate
python manage.py seed_demo           # comptes et lots de démonstration
python manage.py runserver
```

Puis ouvrir http://127.0.0.1:8000.

Avec Docker, tout est lancé d'un coup (application et PostgreSQL) :

```bash
docker compose up --build
docker compose exec web python manage.py seed_demo
```

## Comptes de démonstration

Créés par `python manage.py seed_demo` (commande du module `lots`). Mot de passe commun : **`Demo-Panier-2026`**

| Profil | E-mail | Particularité |
|---|---|---|
| Coordination | `coordination@demo.fr` | Accès au tableau de bord, aux inscriptions, au suivi et aux attestations |
| Commerce | `ferrier@demo.fr` | Boulangerie Ferrier : lots Déclaré, Réservé, Collecté et Non collecté |
| Commerce | `arcades@demo.fr` | Supermarché Les Arcades : un lot Frais disponible |
| Association | `champtier@demo.fr` | Épicerie solidaire du Champtier, **sans** véhicule frigorifique : le lot Frais est masqué |
| Association | `relais@demo.fr` | Le Relais Alimentaire de Grigny, **avec** véhicule frigorifique |
| Commerce en attente | `primeur@demo.fr` | Inscription En attente : à valider par la Coordination |
| Association en attente | `accueil@demo.fr` | Inscription En attente : à valider par la Coordination |

Pour créer un compte Coordination réel (RG-13, pas d'inscription pour ce profil) : `python manage.py createsuperuser`.

## Tests

```bash
python manage.py test apps           # 85 tests
coverage run manage.py test apps && coverage report   # 96 %
ruff check . && ruff format --check .
```

Le test de charge HTTP (`python manage.py test_de_charge`) et l'audit d'accessibilité (`scripts/audit_accessibilite.py`) sont décrits, avec leurs résultats, dans `docs/verifications.md`.

Le test `apps/lots/tests/test_concurrency.py` lance cinq réservations simultanées du même lot dans cinq fils d'exécution et vérifie qu'une seule réussit. Il exige PostgreSQL : il est ignoré sous SQLite.

## Organisation du code

```
config/                 réglages, URL racine, fichiers de la PWA
apps/accounts/          comptes, profils, inscriptions, contrôle d'accès (F-01 à F-03)
apps/lots/              lots, réservations, collecte, remise, fin des créneaux (F-04 à F-09, F-11, F-12, F-14)
apps/certificates/      attestations de don et PDF (F-10)
apps/summaries/         tableau de bord et bilan du trimestre (F-13)
templates/              gabarits HTML, un dossier par module
static/                 feuille de style, script d'enregistrement du service worker, icônes
```

Les règles métier sensibles sont dans `apps/lots/services.py` : les vues ne modifient jamais un statut elles-mêmes. Le contrôle d'accès par profil est dans `apps/accounts/permissions.py` et s'applique à chaque vue.

## Correspondance fonctionnalités, code et tests

| Id | Fonctionnalité | Code principal | Tests |
|---|---|---|---|
| F-01 | S'inscrire | `accounts/forms.py`, `accounts/views.py` | `accounts/tests/test_signup_and_access.py` (SignupTests) |
| F-02 | Se connecter, accès par profil | `accounts/permissions.py`, `accounts/views.py` | `accounts/tests/test_signup_and_access.py` (AccessTests) |
| F-03 | Valider ou refuser une inscription | `accounts/models.py`, `accounts/views.py` | `accounts/tests/test_signup_and_access.py` (RegistrationDecisionTests) |
| F-04 | Déclarer un lot | `lots/forms.py`, `lots/views_merchant.py`, `lots/slots.py` | `lots/tests/test_merchant.py` (DeclareLotTests) |
| F-05 | Suivre mes lots | `lots/views_merchant.py` | `lots/tests/test_merchant.py` (MyLotsTests) |
| F-06 | Consulter les lots disponibles | `lots/services.py`, `lots/views_association.py` | `lots/tests/test_association.py` (AvailableLotsTests) |
| F-07 | Réserver un lot | `lots/services.py` (`reserve_lot`), `lots/models.py` (contrainte) | `lots/tests/test_association.py` (ReserveTests), `lots/tests/test_concurrency.py` |
| F-08 | Confirmer la collecte | `lots/services.py` (`confirm_collection`) | `lots/tests/test_association.py` (CollectAndCancelTests) |
| F-09 | Suivre tous les lots | `lots/views_coordination.py` | `lots/tests/test_handover_and_tracking.py` (AllLotsTests) |
| F-10 | Générer une attestation de don | `certificates/services.py`, `certificates/pdf.py` | `certificates/tests/test_certificates.py` |
| F-11 | Confirmer la remise | `lots/services.py` (`confirm_handover`) | `lots/tests/test_handover_and_tracking.py` (HandoverTests) |
| F-12 | Redéclarer le dernier lot | `lots/views_merchant.py` (`redeclare`) | `lots/tests/test_merchant.py` (RedeclareTests) |
| F-10 | Contenu du PDF identique aux chiffres calculés | `certificates/pdf.py` | `certificates/tests/test_certificates.py` (CertificatePdfContentTests) |
| F-13 | Consulter le bilan du trimestre | `summaries/services.py`, `summaries/views.py` | `summaries/tests/test_summary.py` |
| F-14 | Annuler une réservation | `lots/services.py` (`cancel_reservation`) | `lots/tests/test_association.py` (CollectAndCancelTests) |
| RG-03 | Fin des créneaux de retrait | `lots/models.py` (`expire_past_slots`), script `close_expired_lots` | `lots/tests/test_expiry.py` |

## Déploiement (Railway)

1. Créer un projet Railway dans la région **EU West (Amsterdam)**, avec un service PostgreSQL dans la même région.
2. Créer un service depuis ce dépôt : Railway construit l'image à partir du `Dockerfile`. Les migrations sont appliquées à chaque démarrage.
3. Variables d'environnement du service :

| Variable | Valeur |
|---|---|
| `DATABASE_URL` | Référence à la variable du service PostgreSQL |
| `DJANGO_SECRET_KEY` | Une clé longue et aléatoire |
| `DJANGO_ALLOWED_HOSTS` | Le domaine Railway de l'application |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://` suivi du même domaine |
| `PANIER_TERRITORY`, `PANIER_SIGNATURE_CITY` | Facultatifs : territoire du réseau et ville de signature des attestations (par défaut l'Essonne et Évry-Courcouronnes) |

4. Fin des créneaux (RG-03) : ajouter une tâche planifiée qui exécute `python manage.py close_expired_lots` toutes les quinze minutes. Les écrans vérifient aussi l'heure du créneau à l'affichage : un lot expiré n'est jamais proposé, même sans la tâche.

## Conventions

- Vocabulaire du glossaire, identique dans le dossier, l'interface et le code (Commerce = `merchant`, Lot = `lot`, Remise = `handover`, etc.).
- Commits conventionnels `type(portée): message`, portées `auth`, `registration`, `lot`, `reservation`, `handover`, `certificate`, `summary`. Un correctif cite son identifiant de bogue : `fix(reservation): ... (B-03)`.
- Code Python formaté et vérifié par Ruff (PEP 8, règles de sécurité Bandit).

## Usage de l'IA

Ce code a été écrit avec l'aide d'un assistant d'IA (Claude). Les commits concernés portent la mention `Co-Authored-By`. L'usage est déclaré dans l'annexe du dossier, avec les prompts essentiels.
