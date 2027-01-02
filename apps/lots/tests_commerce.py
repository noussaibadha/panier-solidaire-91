from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.testing import make_association, make_merchant
from apps.lots.models import Lot, LotStatus
from apps.lots.slots import available_slots
from apps.lots.testing import make_lot


class DeclareLotTests(TestCase):
    """F-04 Déclarer un lot."""

    def setUp(self):
        self.merchant = make_merchant(name="Boulangerie Ferrier")
        self.client.force_login(self.merchant.user)

    def step(self, n, data):
        return self.client.post(reverse("lots:declare", args=[n]), data)

    def fill_steps(self, date_type="use_by", date_limit=None):
        date_limit = date_limit or (timezone.localdate() + timedelta(days=1))
        self.step(1, {"nature": "bread", "storage": "ambient", "quantity": 20, "estimated_weight_kg": "8"})
        self.step(2, {"declared_value": "24", "date_type": date_type, "date_limit": date_limit.isoformat()})
        return self.step(3, {"pickup_slot": available_slots()[0][0]})

    def test_three_steps_create_a_declared_lot(self):
        response = self.fill_steps()
        lot = Lot.objects.get()
        self.assertRedirects(response, reverse("lots:merchant_detail", args=[lot.pk]))
        self.assertEqual(lot.status, LotStatus.DECLARED)
        self.assertEqual(lot.merchant, self.merchant)
        self.assertIsNotNone(lot.use_by_date)
        self.assertIsNone(lot.best_before_date)

    def test_steps_show_progress(self):
        self.assertContains(self.client.get(reverse("lots:declare", args=[1])), "Étape 1 sur 3")

    def test_going_back_keeps_previous_input(self):
        self.step(1, {"nature": "dairy", "storage": "fresh", "quantity": 12, "estimated_weight_kg": "22"})
        response = self.client.get(reverse("lots:declare", args=[1]))
        self.assertContains(response, 'value="22"')

    def test_missing_field_blocks_step_with_text_message(self):
        response = self.step(1, {"nature": "bread", "storage": "ambient", "quantity": 20})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ce champ est obligatoire.")

    def test_cannot_skip_to_step_three(self):
        self.assertRedirects(self.client.get(reverse("lots:declare", args=[3])), reverse("lots:declare", args=[1]))

    def test_past_use_by_date_is_refused(self):
        """RG-04."""
        self.step(1, {"nature": "dairy", "storage": "fresh", "quantity": 12, "estimated_weight_kg": "22"})
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        response = self.step(2, {"declared_value": "61", "date_type": "use_by", "date_limit": yesterday})
        self.assertContains(response, "La DLC est déjà passée")

    def test_past_best_before_date_is_accepted(self):
        """RG-04 : une DDM passée reste consommable."""
        self.fill_steps(date_type="best_before", date_limit=timezone.localdate() - timedelta(days=3))
        self.assertIsNotNone(Lot.objects.get().best_before_date)

    def test_slot_after_use_by_date_is_not_offered(self):
        """B-08 : une DLC du jour n'autorise pas un créneau de retrait le lendemain."""
        self.step(1, {"nature": "dairy", "storage": "fresh", "quantity": 12, "estimated_weight_kg": "22"})
        today = timezone.localdate().isoformat()
        self.step(2, {"declared_value": "61", "date_type": "use_by", "date_limit": today})
        self.assertNotContains(self.client.get(reverse("lots:declare", args=[3])), "Demain")
        tomorrow = next(key for key, _s, _e, label in available_slots() if label.startswith("Demain"))
        response = self.step(3, {"pickup_slot": tomorrow})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Lot.objects.exists())

    def test_best_before_date_does_not_limit_slots(self):
        """B-08 : une DDM du jour garde les créneaux du lendemain (la denrée reste consommable, RG-04)."""
        self.step(1, {"nature": "grocery", "storage": "ambient", "quantity": 5, "estimated_weight_kg": "3"})
        today = timezone.localdate().isoformat()
        self.step(2, {"declared_value": "10", "date_type": "best_before", "date_limit": today})
        self.assertContains(self.client.get(reverse("lots:declare", args=[3])), "Demain")

    def test_cold_lot_shows_fridge_warning(self):
        self.step(1, {"nature": "dairy", "storage": "fresh", "quantity": 12, "estimated_weight_kg": "22"})
        self.assertContains(self.client.get(reverse("lots:declare", args=[2])), "véhicule frigorifique")

    def test_association_cannot_declare(self):
        self.client.force_login(make_association().user)
        self.assertEqual(self.client.get(reverse("lots:declare", args=[1])).status_code, 403)


class RedeclareTests(TestCase):
    """F-12 Redéclarer le dernier lot."""

    def setUp(self):
        self.merchant = make_merchant()
        self.client.force_login(self.merchant.user)

    def test_prefills_everything_but_date_and_slot(self):
        make_lot(self.merchant, nature="fruit_veg", estimated_weight_kg="15.0", declared_value="30.00")
        self.assertRedirects(self.client.get(reverse("lots:redeclare")), reverse("lots:declare", args=[2]))
        draft = self.client.session["lot_draft"]
        self.assertEqual(draft["step1"]["nature"], "fruit_veg")
        self.assertEqual(draft["step1"]["estimated_weight_kg"], "15.0")
        self.assertNotIn("date_limit", draft["step2"])
        self.assertNotIn("step3", draft)

    def test_no_shortcut_without_previous_lot(self):
        response = self.client.get(reverse("lots:declare", args=[1]))
        self.assertNotContains(response, "Identique à votre dernier lot")
        self.assertNotContains(self.client.get(reverse("lots:my_lots")), "Redéclarer")


class MyLotsTests(TestCase):
    """F-05 Suivre mes lots."""

    def setUp(self):
        self.merchant = make_merchant()
        self.client.force_login(self.merchant.user)

    def test_lists_only_own_lots_with_status_text(self):
        make_lot(self.merchant, nature="bread")
        make_lot(make_merchant(), nature="prepared")
        response = self.client.get(reverse("lots:my_lots"))
        self.assertContains(response, "Pain et viennoiserie")
        self.assertNotContains(response, "Plats préparés")
        self.assertContains(response, "Déclaré")

    def test_filter_by_status_is_announced(self):
        make_lot(self.merchant, status="collected", nature="dairy")
        make_lot(self.merchant, nature="bread")
        response = self.client.get(reverse("lots:my_lots") + "?statut=collected")
        self.assertContains(response, "Filtre actif : Collecté")
        self.assertContains(response, "Produits laitiers")
        self.assertNotContains(response, "Pain et viennoiserie")

    def test_empty_state(self):
        self.assertContains(self.client.get(reverse("lots:my_lots")), "Vous n'avez encore déclaré aucun lot.")

    def test_other_merchant_lot_detail_is_404(self):
        other = make_lot(make_merchant())
        self.assertEqual(self.client.get(reverse("lots:merchant_detail", args=[other.pk])).status_code, 404)

    def test_past_slot_becomes_not_collected(self):
        """RG-03, contrôle à l'affichage."""
        lot = make_lot(self.merchant, start_in_hours=-3, duration_hours=1)
        self.client.get(reverse("lots:my_lots"))
        lot.refresh_from_db()
        self.assertEqual(lot.status, LotStatus.NOT_COLLECTED)


class MyLotsPaginationTests(TestCase):
    """Partie 1.3 : listes paginées pour la montée en charge."""

    def test_my_lots_is_paginated(self):
        merchant = make_merchant()
        self.client.force_login(merchant.user)
        for _ in range(25):
            make_lot(merchant)
        first = self.client.get(reverse("lots:my_lots"))
        self.assertContains(first, "25 lots.")
        self.assertContains(first, "Page 1 sur 2")
        self.assertEqual(len(first.context["lots"]), 20)
        self.assertEqual(len(self.client.get(reverse("lots:my_lots") + "?page=2").context["lots"]), 5)
