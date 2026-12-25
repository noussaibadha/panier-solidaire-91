from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.testing import make_association, make_merchant
from apps.lots.models import Lot, LotStatus, Reservation
from apps.lots.testing import make_lot


class AvailableLotsTests(TestCase):
    """F-06 Consulter les lots disponibles."""

    def setUp(self):
        self.merchant = make_merchant(name="Supermarché Les Arcades")
        self.association = make_association(fridge=False)
        self.client.force_login(self.association.user)

    def test_lists_declared_lots_only(self):
        make_lot(self.merchant, nature="bread")
        make_lot(self.merchant, nature="grocery", status="reserved")
        response = self.client.get(reverse("lots:available"))
        self.assertContains(response, "Pain et viennoiserie")
        self.assertNotContains(response, "Épicerie")

    def test_cold_lots_hidden_and_counted_without_fridge(self):
        """RG-02."""
        make_lot(self.merchant, nature="dairy", storage="fresh")
        response = self.client.get(reverse("lots:available"))
        self.assertNotContains(response, "Produits laitiers")
        self.assertContains(response, "1 lot frais ou surgelé masqué")

    def test_cold_lots_visible_with_fridge(self):
        make_lot(self.merchant, nature="dairy", storage="frozen")
        self.client.force_login(make_association(fridge=True).user)
        self.assertContains(self.client.get(reverse("lots:available")), "Produits laitiers")

    def test_past_slot_lot_is_not_listed(self):
        make_lot(self.merchant, nature="prepared", start_in_hours=-3, duration_hours=1)
        self.assertNotContains(self.client.get(reverse("lots:available")), "Plats préparés")

    def test_sort_is_announced(self):
        self.assertContains(self.client.get(reverse("lots:available") + "?tri=poids"), "Tri actif : Poids")

    def test_merchant_cannot_open(self):
        self.client.force_login(self.merchant.user)
        self.assertEqual(self.client.get(reverse("lots:available")).status_code, 403)


class ReserveTests(TestCase):
    """F-07 Réserver un lot."""

    def setUp(self):
        self.merchant = make_merchant()
        self.association = make_association(name="Épicerie solidaire du Champtier")
        self.client.force_login(self.association.user)

    def test_reserve_moves_lot_to_reserved(self):
        lot = make_lot(self.merchant)
        response = self.client.post(reverse("lots:reserve", args=[lot.pk]))
        self.assertRedirects(response, reverse("lots:association_detail", args=[lot.pk]))
        lot.refresh_from_db()
        self.assertEqual(lot.status, LotStatus.RESERVED)
        self.assertEqual(lot.active_reservation.association, self.association)

    def test_second_association_gets_conflict_screen(self):
        lot = make_lot(self.merchant)
        self.client.post(reverse("lots:reserve", args=[lot.pk]))
        self.client.force_login(make_association().user)
        response = self.client.post(reverse("lots:reserve", args=[lot.pk]))
        self.assertEqual(response.status_code, 409)
        self.assertContains(response, "Ce lot vient d'être réservé par une autre association.", status_code=409)
        self.assertEqual(Reservation.objects.count(), 1)

    def test_forged_request_for_cold_lot_is_refused(self):
        """RG-02 vérifiée côté serveur."""
        lot = make_lot(self.merchant, storage="fresh")
        self.client.post(reverse("lots:reserve", args=[lot.pk]))
        lot.refresh_from_db()
        self.assertEqual(lot.status, LotStatus.DECLARED)
        self.assertFalse(Reservation.objects.exists())

    def test_past_slot_cannot_be_reserved(self):
        lot = make_lot(self.merchant, start_in_hours=-3, duration_hours=1)
        self.client.post(reverse("lots:reserve", args=[lot.pk]))
        self.assertFalse(Reservation.objects.exists())

    def test_reserve_is_post_only(self):
        lot = make_lot(self.merchant)
        self.assertEqual(self.client.get(reverse("lots:reserve", args=[lot.pk])).status_code, 405)

    def test_merchant_sees_association_name(self):
        lot = make_lot(self.merchant)
        self.client.post(reverse("lots:reserve", args=[lot.pk]))
        self.client.force_login(self.merchant.user)
        self.assertContains(self.client.get(reverse("lots:my_lots")), "Réservé par Épicerie solidaire du Champtier")


class CollectAndCancelTests(TestCase):
    """F-08 Confirmer la collecte, F-14 Annuler une réservation."""

    def setUp(self):
        self.merchant = make_merchant()
        self.association = make_association()
        self.client.force_login(self.association.user)
        self.lot = make_lot(self.merchant)
        self.client.post(reverse("lots:reserve", args=[self.lot.pk]))

    def test_collect_moves_lot_to_collected_and_read_only(self):
        self.client.post(reverse("lots:collect", args=[self.lot.pk]))
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.status, LotStatus.COLLECTED)
        self.assertIsNotNone(self.lot.active_reservation.collected_at)
        response = self.client.get(reverse("lots:association_detail", args=[self.lot.pk]))
        self.assertContains(response, "Lecture seule")
        self.assertNotContains(response, "Annuler la réservation")

    def test_other_association_cannot_collect(self):
        self.client.force_login(make_association().user)
        self.client.post(reverse("lots:collect", args=[self.lot.pk]))
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.status, LotStatus.RESERVED)

    def test_second_collect_has_no_effect(self):
        self.client.post(reverse("lots:collect", args=[self.lot.pk]))
        first = Reservation.objects.get().collected_at
        self.client.post(reverse("lots:collect", args=[self.lot.pk]))
        self.assertEqual(Reservation.objects.get().collected_at, first)

    def test_collect_after_slot_is_refused(self):
        Lot.objects.filter(pk=self.lot.pk).update(
            pickup_slot_start=self.lot.pickup_slot_start.replace(year=2020),
            pickup_slot_end=self.lot.pickup_slot_end.replace(year=2020),
        )
        self.client.post(reverse("lots:collect", args=[self.lot.pk]))
        self.lot.refresh_from_db()
        self.assertNotEqual(self.lot.status, LotStatus.COLLECTED)

    def test_cancel_asks_confirmation_then_frees_lot(self):
        url = reverse("lots:cancel", args=[self.lot.pk])
        self.assertContains(self.client.get(url), "Annuler cette réservation ?")
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.status, LotStatus.RESERVED)
        self.client.post(url)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.status, LotStatus.DECLARED)
        self.assertIsNotNone(Reservation.objects.get().cancelled_at)  # historique conservé
        self.assertContains(self.client.get(reverse("lots:available")), "Pain et viennoiserie")

    def test_can_reserve_again_after_cancel(self):
        self.client.post(reverse("lots:cancel", args=[self.lot.pk]))
        self.client.post(reverse("lots:reserve", args=[self.lot.pk]))
        self.assertEqual(Reservation.objects.filter(cancelled_at__isnull=True).count(), 1)
        self.assertEqual(self.client.get(reverse("lots:association_detail", args=[self.lot.pk])).status_code, 200)

    def test_collected_lot_cannot_be_cancelled(self):
        self.client.post(reverse("lots:collect", args=[self.lot.pk]))
        self.client.post(reverse("lots:cancel", args=[self.lot.pk]))
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.status, LotStatus.COLLECTED)

    def test_my_reservations_lists_lot_to_collect(self):
        response = self.client.get(reverse("lots:my_reservations"))
        self.assertContains(response, "À collecter (1)")

    def test_empty_reservations(self):
        self.client.force_login(make_association().user)
        self.assertContains(self.client.get(reverse("lots:my_reservations")), "aucune réservation en cours")


class ReservationHistoryOrderTests(TestCase):
    """B-01 : l'historique de Mes réservations commence par le lot le plus récent."""

    def test_history_is_most_recent_first(self):
        merchant = make_merchant()
        association = make_association()
        now = timezone.now()
        for days_ago in (90, 10, 40):
            lot = make_lot(merchant, status=LotStatus.COLLECTED, start_in_hours=-24 * days_ago)
            Reservation.objects.create(lot=lot, association=association, collected_at=now - timedelta(days=days_ago))
        self.client.force_login(association.user)
        history = self.client.get(reverse("lots:my_reservations")).context["history"]
        collected = [r.collected_at for r in history]
        self.assertEqual(collected, sorted(collected, reverse=True))
        self.assertEqual(len(collected), 3)
