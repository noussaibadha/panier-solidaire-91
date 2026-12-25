# Vérifications outillées

Résultats reproductibles, avec la commande pour les relancer. Dates réelles.

## Accessibilité : audit automatique du 17 décembre 2026

Outil : axe-core 4.14.1, règles WCAG 2.0, 2.1 et 2.2 niveaux A et AA (le RGAA 4 s'appuie sur les WCAG 2.1 AA), lancé dans Chromium par `scripts/audit_accessibilite.py`.

| Profil | Pages contrôlées | Violations |
|---|---|---|
| Non connecté | connexion, choix du profil, inscription Commerce, inscription Association | 0 |
| Commerce (390 px) | mes lots, déclarer un lot (étape 1), mon compte | 0 |
| Association (390 px) | lots disponibles, mes réservations | 0 |
| Coordination (1 280 px) | tableau de bord, inscriptions, suivi des lots, attestations | 0 |

Résultat détaillé : `docs/audit-accessibilite-2026-12-17.json`.

Limite : un audit automatique ne couvre qu'une partie du RGAA. Restent à faire à la main : navigation complète au clavier, lecture avec un lecteur d'écran, zoom à 200 %.

## Performance : test de charge du 17 décembre 2026

Commande : `python manage.py test_de_charge --base-url http://127.0.0.1:8001 --force`, contre Gunicorn à 2 processus (comme le Dockerfile), en mode production, base PostgreSQL 16, sur une machine de test à 2 processeurs.

Scénario : 10 associations connectées en même temps réservent les mêmes 105 lots (trois fois le pic de 35 lots par heure prévu en 2028), dans le même ordre, chacune consultant la liste avant chaque réservation.

| Mesure | Résultat |
|---|---|
| Requêtes | 2 100 en 32,6 s |
| Temps de réponse | médiane 146 ms, 95e centile 256 ms, maximum 361 ms |
| Réservations | 105 acceptées, 945 refusées (lot déjà pris), 0 erreur |
| Doublons | 0 lot avec deux réservations actives |

Les 105 lots du pic triplé, prévus sur une heure, ont été réservés en 33 secondes sous concurrence maximale, sans aucun doublon.

## Tests automatisés et couverture

`coverage run manage.py test apps` puis `coverage report` : 85 tests, couverture de 96 % du code de l'application (migrations, tests et outil de charge exclus). L'intégration continue échoue sous 90 %.

Le 25 décembre 2026, après la correction des bogues B-01 à B-08 (chacun avec son test) : 99 tests, couverture de 96 %.
