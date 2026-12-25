from datetime import datetime
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.testing import make_association, make_coordination, make_merchant
from apps.lots.models import Handover, Lot, Reservation
from apps.lots.testing import make_lot
from apps.summaries.services import quarter_of, quarterly_summary


def collect_on(lot, year, month, day):
    Lot.objects.filter(pk=lot.pk).update(status="collected")
    when = timezone.make_aware(datetime(year, month, day, 12))
    Reservation.objects.create(lot=lot, association=make_association(), collected_at=when)


class QuarterlySummaryTests(TestCase):
    """F-13 Consulter le bilan du trimestre."""

    def setUp(self):
        self.merchant = make_merchant()

    def test_total_equals_sum_of_months(self):
        collect_on(make_lot(self.merchant, estimated_weight_kg="300.0"), 2026, 7, 3)
        collect_on(make_lot(self.merchant, estimated_weight_kg="58.0"), 2026, 8, 12)
        collect_on(make_lot(self.merchant, estimated_weight_kg="100.0"), 2026, 9, 30)
        collect_on(make_lot(self.merchant, estimated_weight_kg="999.0"), 2026, 10, 1)  # trimestre suivant
        summary = quarterly_summary(2026, 3)
        self.assertEqual(summary.avoided_waste_kg, Decimal("458.0"))
        self.assertEqual(sum(m.weight_kg for m in summary.months), summary.avoided_waste_kg)
        self.assertEqual(summary.tonnes, Decimal("0.46"))
        self.assertEqual(summary.lot_count, 3)

    def test_real_weight_used_when_handover_exists(self):
        lot = make_lot(self.merchant, estimated_weight_kg="10.0")
        collect_on(lot, 2026, 8, 1)
        Handover.objects.create(lot=lot, actual_weight_kg=Decimal("12.0"), confirmed_value=Decimal("1"))
        self.assertEqual(quarterly_summary(2026, 3).avoided_waste_kg, Decimal("12.0"))

    def test_not_collected_lots_are_ignored_and_empty_is_zero(self):
        make_lot(self.merchant, status="not_collected")
        summary = quarterly_summary(2026, 1)
        self.assertEqual(summary.avoided_waste_kg, 0)
        self.assertEqual(summary.lot_count, 0)

    def test_quarter_of(self):
        self.assertEqual(quarter_of(datetime(2026, 11, 26).date()), (2026, 4))


class DashboardTests(TestCase):
    def test_small_month_is_not_shown_as_zero_tonnes(self):
        """B-04 : 46 kg collectés dans le mois s'affichent 0,05 t, pas 0,0 t."""
        collect_on(make_lot(make_merchant(), estimated_weight_kg="46.0"), 2026, 12, 4)
        self.client.force_login(make_coordination())
        response = self.client.get(reverse("summaries:dashboard") + "?annee=2026&trimestre=4")
        self.assertContains(response, "0,05 t")
        self.assertNotContains(response, "0,0 t")

    def test_dashboard_has_table_alternative_and_counters(self):
        self.client.force_login(make_coordination())
        make_lot(make_merchant(), start_in_hours=0.5)
        response = self.client.get(reverse("summaries:dashboard") + "?annee=2026&trimestre=3")
        self.assertContains(response, "Bilan du trimestre : T3 2026")
        self.assertContains(response, "<caption>Tonnes collectées par mois, T3 2026</caption>", html=False)
        self.assertContains(response, "Lots du jour")

    def test_invalid_quarter_falls_back_to_current(self):
        self.client.force_login(make_coordination())
        response = self.client.get(reverse("summaries:dashboard") + "?trimestre=9")
        year, quarter = quarter_of(timezone.localdate())
        self.assertContains(response, f"T{quarter} {year}")

    def test_future_quarter_is_not_reachable(self):
        """B-05 : pas de bilan pour un trimestre qui n'a pas commencé, pas de lien « Trimestre suivant »."""
        self.client.force_login(make_coordination())
        year, quarter = quarter_of(timezone.localdate())
        future = (year + 1, 1) if quarter == 4 else (year, quarter + 1)
        response = self.client.get(reverse("summaries:dashboard") + f"?annee={future[0]}&trimestre={future[1]}")
        self.assertContains(response, f"Bilan du trimestre : T{quarter} {year}")
        self.assertNotContains(response, "Trimestre suivant")

    def test_past_quarter_has_next_link(self):
        self.client.force_login(make_coordination())
        self.assertContains(
            self.client.get(reverse("summaries:dashboard") + "?annee=2026&trimestre=1"), "Trimestre suivant"
        )

    def test_coordination_home_is_dashboard(self):
        self.client.force_login(make_coordination())
        self.assertRedirects(self.client.get(reverse("home")), reverse("summaries:dashboard"))
