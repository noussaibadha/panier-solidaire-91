from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.testing import make_association, make_coordination, make_merchant
from apps.certificates.models import DonationCertificate
from apps.certificates.services import build_preview
from apps.lots.models import Handover, Lot, Reservation
from apps.lots.testing import make_lot


def collect(lot, when=None):
    Lot.objects.filter(pk=lot.pk).update(status="collected")
    Reservation.objects.create(lot=lot, association=make_association(), collected_at=when or timezone.now())


class CertificateTests(TestCase):
    """F-10 Générer une attestation de don."""

    def setUp(self):
        self.coordination = make_coordination()
        self.client.force_login(self.coordination)
        self.merchant = make_merchant(name="Boulangerie Ferrier")
        self.today = timezone.localdate()

    def params(self, start=None, end=None):
        return {
            "merchant": self.merchant.pk,
            "period_start": (start or self.today - timedelta(days=30)).isoformat(),
            "period_end": (end or self.today).isoformat(),
        }

    def test_only_collected_lots_in_period_count(self):
        counted = make_lot(self.merchant, estimated_weight_kg="8.0", declared_value="24.00")
        collect(counted)
        old = make_lot(self.merchant)
        collect(old, when=timezone.now() - timedelta(days=90))
        make_lot(self.merchant, status="reserved")
        make_lot(self.merchant, status="not_collected")
        preview = build_preview(self.merchant, self.today - timedelta(days=30), self.today)
        self.assertEqual(preview.lot_count, 1)
        self.assertEqual(preview.total_weight_kg, Decimal("8.0"))

    def test_confirmed_value_is_used_when_handover_exists(self):
        """RG-07."""
        with_handover = make_lot(self.merchant, declared_value="30.00", estimated_weight_kg="10.0")
        collect(with_handover)
        Handover.objects.create(lot=with_handover, actual_weight_kg=Decimal("9.0"), confirmed_value=Decimal("25.00"))
        without = make_lot(self.merchant, declared_value="12.00", estimated_weight_kg="4.0")
        collect(without)
        preview = build_preview(self.merchant, self.today - timedelta(days=1), self.today)
        self.assertEqual(preview.total_value, Decimal("37.00"))
        self.assertEqual(preview.total_weight_kg, Decimal("13.0"))
        self.assertEqual(preview.lots_without_handover, 1)

    def test_preview_page_shows_totals_and_warning(self):
        collect(make_lot(self.merchant))
        response = self.client.get(reverse("certificates:form"), self.params())
        self.assertContains(response, "Attestation de don")
        self.assertContains(response, "1 lot sans remise confirmée")
        self.assertFalse(DonationCertificate.objects.exists())  # l'aperçu ne crée rien

    def test_inverted_dates_are_refused(self):
        response = self.client.get(
            reverse("certificates:form"), self.params(start=self.today, end=self.today - timedelta(days=3))
        )
        self.assertContains(response, "La date de fin doit être après la date de début.")

    def test_no_lot_no_pdf(self):
        response = self.client.get(reverse("certificates:form"), self.params())
        self.assertContains(response, "Aucune attestation ne peut être générée.")
        self.assertNotContains(response, "Télécharger en PDF")
        self.client.post(reverse("certificates:issue"), self.params())
        self.assertFalse(DonationCertificate.objects.exists())

    def test_issue_freezes_totals_and_returns_pdf(self):
        """RG-08 : une correction ultérieure ne change pas l'attestation émise."""
        lot = make_lot(self.merchant, declared_value="24.00")
        collect(lot)
        response = self.client.post(reverse("certificates:issue"), self.params(), follow=True)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        certificate = DonationCertificate.objects.get()
        self.assertEqual(certificate.total_value, Decimal("24.00"))
        Lot.objects.filter(pk=lot.pk).update(declared_value=Decimal("999.00"))
        certificate.refresh_from_db()
        self.assertEqual(certificate.total_value, Decimal("24.00"))
        self.assertEqual(certificate.lines[0]["value"], "24.00")

    def test_merchant_cannot_generate(self):
        self.client.force_login(self.merchant.user)
        self.assertEqual(self.client.get(reverse("certificates:form")).status_code, 403)


class CertificatePdfContentTests(TestCase):
    """Intégrité (partie 1.2) : le PDF reprend exactement les chiffres calculés par la requête."""

    def test_pdf_text_matches_preview(self):
        from io import BytesIO

        from pypdf import PdfReader

        from apps.certificates.pdf import render_certificate
        from apps.certificates.services import issue_certificate

        merchant = make_merchant(name="Boulangerie Ferrier")
        today = timezone.localdate()
        for value, kg in (("24.00", "8.0"), ("12.50", "4.5")):
            collect(make_lot(merchant, declared_value=value, estimated_weight_kg=kg))
        preview = build_preview(merchant, today - timedelta(days=7), today)
        certificate = issue_certificate(preview, issued_by=make_coordination())
        text = " ".join(page.extract_text() for page in PdfReader(BytesIO(render_certificate(certificate))).pages)
        text = text.replace("\u202f", " ").replace("\xa0", " ")
        self.assertEqual(preview.total_value, Decimal("36.50"))
        self.assertIn("36,50 €", text)
        self.assertIn("12,5 kg", text)
        self.assertIn("Boulangerie Ferrier", text)
        self.assertIn(str(preview.lot_count), text)


class TerritoryTests(TestCase):
    """Partie 1.3 : le territoire vient de la configuration, pas du code."""

    def test_territory_is_configurable(self):
        from django.test import override_settings

        with override_settings(NETWORK_TERRITORY="la Seine-et-Marne"):
            self.assertContains(self.client.get(reverse("accounts:login")), "associations de la Seine-et-Marne")


class LongDateTests(TestCase):
    """B-02 : le premier jour du mois s'écrit « 1er » dans l'aperçu et le PDF de l'attestation."""

    def test_first_day_of_month(self):
        from datetime import date

        from apps.certificates.templatetags.dates_fr import date_longue

        self.assertEqual(date_longue(date(2026, 9, 1)), "1er septembre 2026")
        self.assertEqual(date_longue(date(2026, 9, 2)), "2 septembre 2026")

    def test_pdf_writes_1er(self):
        from datetime import date, datetime
        from io import BytesIO

        from pypdf import PdfReader

        from apps.certificates.pdf import render_certificate
        from apps.certificates.services import issue_certificate

        merchant = make_merchant()
        collect(make_lot(merchant), when=timezone.make_aware(datetime(2026, 10, 1, 12)))
        preview = build_preview(merchant, date(2026, 9, 1), date(2026, 12, 20))
        certificate = issue_certificate(preview, issued_by=make_coordination())
        text = " ".join(page.extract_text() for page in PdfReader(BytesIO(render_certificate(certificate))).pages)
        self.assertIn("1er septembre 2026", text.replace("\xa0", " "))


class LotCountWordingTests(TestCase):
    """B-03 : le PDF accorde « lot » au singulier et au pluriel, sans « lot(s) »."""

    def pdf_text(self, lots_without_handover):
        from io import BytesIO

        from pypdf import PdfReader

        from apps.certificates.pdf import render_certificate
        from apps.certificates.services import issue_certificate

        merchant = make_merchant()
        for _ in range(lots_without_handover):
            collect(make_lot(merchant))
        today = timezone.localdate()
        certificate = issue_certificate(build_preview(merchant, today, today), issued_by=make_coordination())
        pages = PdfReader(BytesIO(render_certificate(certificate))).pages
        return " ".join(page.extract_text() for page in pages).replace("\n", " ")

    def test_plural(self):
        text = self.pdf_text(2)
        self.assertIn("2 lots sans remise confirmée", text)
        self.assertNotIn("lot(s)", text)

    def test_singular(self):
        self.assertIn("1 lot sans remise confirmée", self.pdf_text(1))
