from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Association, Merchant, Profile, Registration, User
from apps.accounts.testing import PASSWORD, make_association, make_coordination, make_merchant


class SignupTests(TestCase):
    """F-01 S'inscrire."""

    def merchant_payload(self, **overrides):
        data = {
            "name": "Boulangerie Ferrier",
            "address": "3 rue Feray",
            "commune": "Corbeil-Essonnes",
            "contact_name": "Camille Rousseau",
            "email": "ferrier@exemple.fr",
            "password1": PASSWORD,
            "password2": PASSWORD,
        }
        data.update(overrides)
        return data

    def test_merchant_signup_creates_pending_registration(self):
        response = self.client.post(reverse("accounts:signup_form", args=["merchant"]), self.merchant_payload())
        self.assertRedirects(response, reverse("accounts:signup_done"))
        user = User.objects.get(email="ferrier@exemple.fr")
        self.assertEqual(user.profile, Profile.MERCHANT)
        self.assertEqual(user.registration.status, Registration.Status.PENDING)
        self.assertEqual(Merchant.objects.get(user=user).name, "Boulangerie Ferrier")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)  # mot de passe haché

    def test_association_signup_records_refrigerated_vehicle(self):
        data = {
            "name": "Épicerie solidaire du Champtier",
            "commune": "Évry-Courcouronnes",
            "has_refrigerated_vehicle": "no",
            "contact_name": "Gérard Lemoine",
            "email": "champtier@exemple.fr",
            "password1": PASSWORD,
            "password2": PASSWORD,
        }
        self.client.post(reverse("accounts:signup_form", args=["association"]), data)
        self.assertFalse(Association.objects.get(user__email="champtier@exemple.fr").has_refrigerated_vehicle)

    def test_duplicate_email_is_refused(self):
        make_merchant(email="ferrier@exemple.fr")
        response = self.client.post(
            reverse("accounts:signup_form", args=["merchant"]), self.merchant_payload(email="FERRIER@exemple.fr")
        )
        self.assertContains(response, "Cette adresse e-mail est déjà utilisée.")
        self.assertEqual(User.objects.filter(email__iexact="ferrier@exemple.fr").count(), 1)

    def test_missing_field_shows_text_error(self):
        response = self.client.post(reverse("accounts:signup_form", args=["merchant"]), self.merchant_payload(name=""))
        self.assertContains(response, "Ce champ est obligatoire.")
        self.assertFalse(User.objects.exists())

    def test_short_password_is_refused(self):
        response = self.client.post(
            reverse("accounts:signup_form", args=["merchant"]),
            self.merchant_payload(password1="court", password2="court"),
        )
        self.assertContains(response, "12 caractères")
        self.assertFalse(User.objects.exists())

    def test_unknown_profile_returns_404(self):
        response = self.client.get(reverse("accounts:signup_form", args=["coordination"]))
        self.assertEqual(response.status_code, 404)


class AccessTests(TestCase):
    """F-02 Se connecter, accès limité au profil."""

    def test_login_with_wrong_password_shows_message(self):
        make_merchant(email="m@exemple.fr")
        response = self.client.post(reverse("accounts:login"), {"username": "m@exemple.fr", "password": "faux"})
        self.assertContains(response, "Adresse e-mail ou mot de passe incorrect.")

    def test_pending_account_sees_status_only(self):
        merchant = make_merchant(approved=False)
        self.client.force_login(merchant.user)
        self.assertRedirects(self.client.get(reverse("home")), reverse("accounts:status"))
        self.assertContains(self.client.get(reverse("accounts:status")), "en attente de validation")
        self.assertRedirects(self.client.get(reverse("accounts:account")), reverse("accounts:status"))

    def test_rejected_account_sees_reason(self):
        merchant = make_merchant()
        merchant.user.registration.reject(by=make_coordination(), reason="out_of_area")
        self.client.force_login(merchant.user)
        self.assertContains(self.client.get(reverse("accounts:status")), "Zone non couverte")

    def test_merchant_cannot_open_coordination_screen(self):
        self.client.force_login(make_merchant().user)
        self.assertEqual(self.client.get(reverse("accounts:registrations")).status_code, 403)

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(reverse("accounts:registrations"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)

    def test_coordination_has_no_registration_and_is_approved(self):
        self.assertTrue(make_coordination().is_approved)


class RegistrationDecisionTests(TestCase):
    """F-03 Valider ou refuser une inscription."""

    def setUp(self):
        self.coordination = make_coordination()
        self.client.force_login(self.coordination)
        self.merchant = make_merchant(approved=False, name="Primeur Bio d'Essonne")
        self.association = make_association(approved=False, name="Accueil Fraternel")

    def test_pending_registrations_are_listed_by_profile(self):
        response = self.client.get(reverse("accounts:registrations"))
        self.assertContains(response, "Commerces en attente (1)")
        self.assertContains(response, "Associations en attente (1)")
        self.assertContains(response, "Primeur Bio")

    def test_approve_then_user_can_access(self):
        reg = self.merchant.user.registration
        self.client.post(reverse("accounts:registration_approve", args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.status, Registration.Status.APPROVED)
        self.assertEqual(reg.decided_by, self.coordination)
        self.client.force_login(self.merchant.user)
        self.assertEqual(self.client.get(reverse("accounts:account")).status_code, 200)

    def test_reject_requires_reason_and_confirmation(self):
        reg = self.association.user.registration
        url = reverse("accounts:registration_reject", args=[reg.pk])
        self.client.post(url, {"reason": "", "confirm": "on"})
        self.client.post(url, {"reason": "duplicate"})
        reg.refresh_from_db()
        self.assertEqual(reg.status, Registration.Status.PENDING)
        self.client.post(url, {"reason": "duplicate", "confirm": "on"})
        reg.refresh_from_db()
        self.assertEqual(reg.status, Registration.Status.REJECTED)
        self.assertEqual(reg.rejection_reason, "duplicate")

    def test_processed_registration_leaves_pending_list(self):
        reg = self.merchant.user.registration
        self.client.post(reverse("accounts:registration_approve", args=[reg.pk]))
        self.assertContains(self.client.get(reverse("accounts:registrations")), "Commerces en attente (0)")

    def test_approve_is_post_only(self):
        reg = self.merchant.user.registration
        self.assertEqual(self.client.get(reverse("accounts:registration_approve", args=[reg.pk])).status_code, 405)

    def test_association_cannot_decide(self):
        self.client.force_login(make_association().user)
        reg = self.merchant.user.registration
        self.assertEqual(self.client.post(reverse("accounts:registration_approve", args=[reg.pk])).status_code, 403)


class LoginCaseTests(TestCase):
    """B-07 : la connexion accepte l'adresse e-mail quelle que soit la casse saisie."""

    def test_login_with_capital_letters(self):
        user = make_merchant(email="ferrier@exemple.fr").user
        response = self.client.post(reverse("accounts:login"), {"username": "Ferrier@Exemple.FR", "password": PASSWORD})
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
