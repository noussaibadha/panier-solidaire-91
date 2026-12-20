# Registre des traitements de données personnelles (projet, à valider)

Brouillon établi d'après l'application livrée. Les durées de conservation et le responsable de traitement sont à valider avec le Panier Solidaire 91 avant la mise en service.

| Traitement | Données personnelles | Personnes concernées | Finalité | Base légale (proposée) | Conservation (proposée) | Hébergement |
|---|---|---|---|---|---|---|
| Comptes et inscriptions | Adresse e-mail, nom du contact, mot de passe haché | Contacts des commerces et des associations, équipe de coordination | Accès au service, validation des inscriptions | Exécution de la convention de partenariat | Durée du partenariat, puis suppression du compte | Base PostgreSQL, région de l'Union européenne |
| Lots, réservations, remises | Aucune donnée personnelle directe : rattachés à une structure | Structures | Suivi des dons, attestations, bilan du trimestre | Intérêt légitime du réseau | À fixer avec le commanditaire (obligations comptables et fiscales) | Idem |
| Attestations de don | Nom et adresse du commerce | Commerces | Réduction d'impôt du mécénat | Obligation liée au reçu fiscal | À fixer (pièce justificative fiscale) | Idem |

Mesures en place dans l'application : mots de passe hachés, accès limité au profil sur chaque écran, cookies réservés à HTTPS en production. Point à traiter au déploiement : les journaux d'accès de Gunicorn contiennent l'adresse IP et l'adresse de chaque page demandée ; leur durée de conservation se règle chez l'hébergeur.
