from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import Association, Merchant, Profile, Registration

User = get_user_model()


class RegistrationTests(TestCase):
    def setUp(self):
        self.coordination = User.objects.create_superuser("coordination@demo.fr", "motdepasse-test")
        self.commerce = User.objects.create_user("champtier@demo.fr", "motdepasse-test", profile=Profile.MERCHANT)
        Merchant.objects.create(
            user=self.commerce,
            name="Boulangerie Champtier",
            address="1 rue de Paris",
            commune="Évry-Courcouronnes",
            contact_name="M. Champtier",
        )
        self.registration = Registration.objects.create(user=self.commerce)

    def test_inscription_en_attente_par_defaut(self):
        self.assertEqual(self.registration.status, Registration.Status.PENDING)
        self.assertFalse(self.commerce.is_approved)

    def test_validation(self):
        self.registration.approve(by=self.coordination)
        self.commerce.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.APPROVED)
        self.assertEqual(self.registration.decided_by, self.coordination)
        self.assertIsNotNone(self.registration.decided_at)
        self.assertTrue(self.commerce.is_approved)

    def test_refus_avec_motif(self):
        self.registration.reject(by=self.coordination, reason=Registration.RejectionReason.OUT_OF_AREA)
        self.commerce.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.REJECTED)
        self.assertEqual(self.registration.rejection_reason, "out_of_area")
        self.assertFalse(self.commerce.is_approved)

    def test_refus_sans_motif_interdit(self):
        with self.assertRaises(ValueError):
            self.registration.reject(by=self.coordination, reason="")

    def test_la_base_refuse_un_refus_sans_motif(self):
        self.registration.status = Registration.Status.REJECTED
        self.registration.rejection_reason = ""
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.registration.save()

    def test_coordination_toujours_validee(self):
        self.assertTrue(self.coordination.is_approved)

    def test_nom_organisation(self):
        self.assertEqual(self.registration.organisation_name, "Boulangerie Champtier")
        asso = User.objects.create_user("ferrier@demo.fr", "motdepasse-test", profile=Profile.ASSOCIATION)
        Association.objects.create(
            user=asso, name="Épicerie solidaire d'Évry", commune="Évry-Courcouronnes", contact_name="Mme Ferrier"
        )
        self.assertEqual(Registration.objects.create(user=asso).organisation_name, "Épicerie solidaire d'Évry")

    def test_nom_organisation_sans_fiche(self):
        sans_fiche = User.objects.create_user("x@demo.fr", "motdepasse-test", profile=Profile.MERCHANT)
        self.assertEqual(Registration.objects.create(user=sans_fiche).organisation_name, "x@demo.fr")
