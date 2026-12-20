"""Crée les comptes et les données de démonstration listés dans le README.

    python manage.py seed_demo            # refuse si DEBUG est désactivé
    python manage.py seed_demo --force    # pour une instance de démonstration

Les noms reprennent les acteurs fictifs du sujet. Relancer la commande ne crée pas de doublon.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Association, Merchant, Profile, Registration, User
from apps.lots.models import Handover, Lot, LotStatus, Reservation

DEMO_PASSWORD = "Demo-Panier-2026"  # noqa: S105 - compte de démonstration documenté


def _user(email, profile, approved=True, **extra):
    user, created = User.objects.get_or_create(email=email, defaults={"profile": profile, **extra})
    if created:
        user.set_password(DEMO_PASSWORD)
        user.save()
    if profile != Profile.COORDINATION:
        Registration.objects.get_or_create(
            user=user,
            defaults={"status": Registration.Status.APPROVED if approved else Registration.Status.PENDING},
        )
    return user


class Command(BaseCommand):
    help = "Crée les comptes et les lots de démonstration."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Autorise la commande hors du mode DEBUG.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError("Données de démonstration : utilisez --force hors du mode DEBUG.")

        _user(
            "coordination@demo.fr", Profile.COORDINATION, first_name="Hélène", last_name="Vasseur"
        )  # coordinatrice du sujet

        ferrier = Merchant.objects.get_or_create(
            user=_user("ferrier@demo.fr", Profile.MERCHANT),
            defaults={"name": "Boulangerie Ferrier", "address": "12 rue Feray", "commune": "Corbeil-Essonnes",
                      "contact_name": "Camille Rousseau"},
        )[0]  # fmt: skip
        arcades = Merchant.objects.get_or_create(
            user=_user("arcades@demo.fr", Profile.MERCHANT),
            defaults={"name": "Supermarché Les Arcades", "address": "2 place de l'Agora",
                      "commune": "Évry-Courcouronnes", "contact_name": "Nadia Benhamou"},
        )[0]  # fmt: skip
        Merchant.objects.get_or_create(
            user=_user("primeur@demo.fr", Profile.MERCHANT, approved=False),
            defaults={"name": "Primeur Bio d'Essonne", "address": "5 rue de Paris", "commune": "Massy",
                      "contact_name": "Julien Martin"},
        )  # fmt: skip

        champtier = Association.objects.get_or_create(
            user=_user("champtier@demo.fr", Profile.ASSOCIATION),
            defaults={"name": "Épicerie solidaire du Champtier", "commune": "Évry-Courcouronnes",
                      "contact_name": "Gérard Lemoine", "has_refrigerated_vehicle": False},
        )[0]  # fmt: skip
        relais = Association.objects.get_or_create(
            user=_user("relais@demo.fr", Profile.ASSOCIATION),
            defaults={"name": "Le Relais Alimentaire de Grigny", "commune": "Grigny",
                      "contact_name": "Sofia Diallo", "has_refrigerated_vehicle": True},
        )[0]  # fmt: skip
        Association.objects.get_or_create(
            user=_user("accueil@demo.fr", Profile.ASSOCIATION, approved=False),
            defaults={"name": "Accueil Fraternel de Corbeil", "commune": "Corbeil-Essonnes",
                      "contact_name": "Paul Girard", "has_refrigerated_vehicle": False},
        )  # fmt: skip

        if Lot.objects.exists():
            self.stdout.write("Lots déjà présents : seuls les comptes ont été vérifiés.")
            return
        self._lots(ferrier, arcades, champtier, relais)
        self.stdout.write(self.style.SUCCESS(f"Données de démonstration créées. Mot de passe : {DEMO_PASSWORD}"))

    def _lots(self, ferrier, arcades, champtier, relais):
        now = timezone.localtime()
        today = now.date()

        def slot(day, start_hour, end_hour):
            start = timezone.make_aware(datetime.combine(day, time(start_hour)))
            return start, timezone.make_aware(datetime.combine(day, time(end_hour)))

        def lot(merchant, nature, storage, kg, value, day, hours, status=LotStatus.DECLARED, **extra):
            start, end = slot(day, *hours)
            return Lot.objects.create(
                merchant=merchant, nature=nature, storage=storage, quantity=extra.pop("quantity", 10),
                estimated_weight_kg=Decimal(kg), declared_value=Decimal(value),
                use_by_date=extra.pop("use_by", today + timedelta(days=1)), pickup_slot_start=start,
                pickup_slot_end=end, status=status, created_at=start - timedelta(hours=3), **extra,
            )  # fmt: skip

        tomorrow = today + timedelta(days=1)
        lot(
            ferrier, "bread", "ambient", "6", "18", tomorrow, (18, 19), use_by=tomorrow, description="Pain de la veille"
        )
        lot(arcades, "fruit_veg", "ambient", "15", "30", tomorrow, (9, 11))
        lot(arcades, "dairy", "fresh", "22", "61", tomorrow, (11, 13), description="Yaourts, DLC demain")
        reserved = lot(ferrier, "bread", "ambient", "8", "24", tomorrow, (17, 18), status=LotStatus.RESERVED)
        Reservation.objects.create(lot=reserved, association=champtier)

        # Historique : lots collectés sur les 100 derniers jours (attestations et bilan du trimestre).
        for i, days_ago in enumerate(range(3, 100, 4)):
            day = today - timedelta(days=days_ago)
            merchant, association = (ferrier, champtier) if i % 2 else (arcades, relais)
            past = lot(merchant, "bread" if i % 2 else "grocery", "ambient", str(6 + i % 9), str(15 + 3 * (i % 7)),
                       day, (17, 18), status=LotStatus.COLLECTED, use_by=day + timedelta(days=1))  # fmt: skip
            collected_at = timezone.make_aware(datetime.combine(day, time(17, 30)))
            Reservation.objects.create(lot=past, association=association, reserved_at=collected_at - timedelta(hours=4),
                                       collected_at=collected_at)  # fmt: skip
            if i % 3:
                Handover.objects.create(lot=past, actual_weight_kg=past.estimated_weight_kg,
                                        confirmed_value=past.declared_value, confirmed_at=collected_at)  # fmt: skip
        lot(
            ferrier, "prepared", "fresh", "5", "30", today - timedelta(days=1), (18, 19), status=LotStatus.NOT_COLLECTED
        )
