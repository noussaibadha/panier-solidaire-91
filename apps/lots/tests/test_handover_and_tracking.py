from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.testing import make_association, make_coordination, make_merchant
from apps.lots.models import Handover, Reservation
from apps.lots.testing import make_lot


def collected_lot(merchant, association=None, **fields):
    lot = make_lot(merchant, status="collected", **fields)
    from django.utils import timezone

    Reservation.objects.create(lot=lot, association=association or make_association(), collected_at=timezone.now())
    return lot


class HandoverTests(TestCase):
    """F-11 Confirmer la remise."""

    def setUp(self):
        self.merchant = make_merchant()
        self.client.force_login(self.merchant.user)

    def test_form_is_prefilled_with_declared_values(self):
        lot = collected_lot(self.merchant)
        response = self.client.get(reverse("lots:handover", args=[lot.pk]))
        self.assertContains(response, 'value="8.0"')
        self.assertContains(response, "remplace le bon de collecte papier")

    def test_confirm_records_real_values_and_keeps_status(self):
        lot = collected_lot(self.merchant)
        self.client.post(reverse("lots:handover", args=[lot.pk]), {"actual_weight_kg": "7.5", "confirmed_value": "20"})
        handover = Handover.objects.get(lot=lot)
        self.assertEqual(handover.actual_weight_kg, Decimal("7.5"))
        lot.refresh_from_db()
        self.assertEqual(lot.status, "collected")
        self.assertEqual(lot.retained_value, Decimal("20.00"))

    def test_second_confirmation_is_refused(self):
        lot = collected_lot(self.merchant)
        url = reverse("lots:handover", args=[lot.pk])
        self.client.post(url, {"actual_weight_kg": "7.5", "confirmed_value": "20"})
        self.client.post(url, {"actual_weight_kg": "9", "confirmed_value": "99"})
        self.assertEqual(Handover.objects.get(lot=lot).confirmed_value, Decimal("20.00"))

    def test_not_available_on_declared_lot(self):
        lot = make_lot(self.merchant)
        self.client.post(reverse("lots:handover", args=[lot.pk]), {"actual_weight_kg": "7.5", "confirmed_value": "20"})
        self.assertFalse(Handover.objects.exists())
        self.assertNotContains(self.client.get(reverse("lots:merchant_detail", args=[lot.pk])), "Confirmer la remise")

    def test_other_merchant_gets_404(self):
        lot = collected_lot(make_merchant())
        self.assertEqual(self.client.get(reverse("lots:handover", args=[lot.pk])).status_code, 404)


class AllLotsTests(TestCase):
    """F-09 Suivre tous les lots."""

    def setUp(self):
        self.client.force_login(make_coordination())
        self.ferrier = make_merchant(name="Boulangerie Ferrier", commune="Corbeil-Essonnes")
        self.arcades = make_merchant(name="Supermarché Les Arcades", commune="Évry-Courcouronnes")

    def test_shows_all_lots_with_association(self):
        association = make_association(name="Le Relais Alimentaire de Grigny")
        lot = make_lot(self.ferrier, status="reserved")
        Reservation.objects.create(lot=lot, association=association)
        make_lot(self.arcades)
        response = self.client.get(reverse("lots:all"))
        self.assertContains(response, "Boulangerie Ferrier")
        self.assertContains(response, "Supermarché Les Arcades")
        self.assertContains(response, "Le Relais Alimentaire de Grigny")

    def test_filters_are_applied_and_announced(self):
        collected_lot(self.ferrier)
        make_lot(self.arcades)
        response = self.client.get(reverse("lots:all") + "?statut=collected")
        self.assertContains(response, "Filtres actifs : statut Collecté")
        self.assertContains(response, "1 lot.")
        response = self.client.get(reverse("lots:all") + "?commune=Évry-Courcouronnes&q=arcades")
        self.assertContains(response, "1 lot.")

    def test_association_cannot_open(self):
        self.client.force_login(make_association().user)
        self.assertEqual(self.client.get(reverse("lots:all")).status_code, 403)


class HandoverReminderTests(TestCase):
    """Écran 11 : rappel tant que la remise n'est pas confirmée."""

    def test_reminder_shown_until_handover(self):
        merchant = make_merchant()
        self.client.force_login(merchant.user)
        lot = collected_lot(merchant)
        url = reverse("lots:merchant_detail", args=[lot.pk])
        self.assertContains(self.client.get(url), "La remise n'est pas encore confirmée")
        self.client.post(reverse("lots:handover", args=[lot.pk]), {"actual_weight_kg": "6", "confirmed_value": "19"})
        self.assertNotContains(self.client.get(url), "La remise n'est pas encore confirmée")
