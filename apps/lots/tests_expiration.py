from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.accounts.testing import make_merchant
from apps.lots.models import LotStatus
from apps.lots.slots import available_slots
from apps.lots.testing import make_lot


class CloseExpiredLotsTests(TestCase):
    """RG-03 : fin du créneau de retrait."""

    def test_la_commande_passe_les_lots_expires_en_non_collecte(self):
        merchant = make_merchant()
        declared = make_lot(merchant, start_in_hours=-3, duration_hours=1)
        reserved = make_lot(merchant, status="reserved", start_in_hours=-3, duration_hours=1)
        collected = make_lot(merchant, status="collected", start_in_hours=-3, duration_hours=1)
        future = make_lot(merchant)
        out = StringIO()
        call_command("close_expired_lots", stdout=out)
        self.assertIn("2 lots passés en Non collecté", out.getvalue())
        for lot, expected in [
            (declared, LotStatus.NOT_COLLECTED),
            (reserved, LotStatus.NOT_COLLECTED),
            (collected, LotStatus.COLLECTED),
            (future, LotStatus.DECLARED),
        ]:
            lot.refresh_from_db()
            self.assertEqual(lot.status, expected)

    def test_message_au_singulier(self):
        """B-03 : « 1 lot passé », pas « 1 lots passés »."""
        make_lot(make_merchant(), start_in_hours=-3, duration_hours=1)
        out = StringIO()
        call_command("close_expired_lots", stdout=out)
        self.assertIn("1 lot passé en Non collecté", out.getvalue())


class LotConstraintsTests(TestCase):
    """Règles garanties par la base de données."""

    def setUp(self):
        self.merchant = make_merchant()

    def test_une_seule_date_limite(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_lot(self.merchant, best_before_date=timezone.localdate())

    def test_creneau_dans_le_bon_ordre(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_lot(self.merchant, duration_hours=-1)

    def test_poids_positif(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_lot(self.merchant, estimated_weight_kg=0)

    def test_urgent_si_date_limite_aujourdhui(self):
        """RG-09."""
        self.assertTrue(make_lot(self.merchant, use_by_date=timezone.localdate()).is_urgent)
        self.assertFalse(make_lot(self.merchant).is_urgent)


class SlotsTests(TestCase):
    """RG-05 et B-08 : créneaux proposés."""

    def test_aucun_creneau_deja_termine(self):
        now = timezone.now()
        self.assertTrue(all(end > now for _k, _s, end, _l in available_slots()))

    def test_dlc_du_jour_pas_de_creneau_le_lendemain(self):
        slots = available_slots(last_day=timezone.localdate())
        self.assertFalse(any(label.startswith("Demain") for _k, _s, _e, label in slots))

    def test_sans_dlc_creneaux_du_lendemain(self):
        slots = available_slots(last_day=timezone.localdate() + timedelta(days=1))
        self.assertTrue(any(label.startswith("Demain") for _k, _s, _e, label in slots))
