from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import Profile

User = get_user_model()


class UserManagerTests(TestCase):
    def test_email_mis_en_minuscules(self):
        user = User.objects.create_user("Ferrier@Demo.FR", "motdepasse-test", profile=Profile.ASSOCIATION)
        self.assertEqual(user.email, "ferrier@demo.fr")

    def test_email_obligatoire(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("", "motdepasse-test")

    def test_mot_de_passe_hache(self):
        user = User.objects.create_user("a@demo.fr", "motdepasse-test", profile=Profile.MERCHANT)
        self.assertNotEqual(user.password, "motdepasse-test")
        self.assertTrue(user.check_password("motdepasse-test"))

    def test_superuser_a_le_profil_coordination(self):
        admin = User.objects.create_superuser("admin@demo.fr", "motdepasse-test")
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_coordination)


class ProfileTests(TestCase):
    def test_raccourcis_de_profil(self):
        commerce = User.objects.create_user("c@demo.fr", "motdepasse-test", profile=Profile.MERCHANT)
        asso = User.objects.create_user("a@demo.fr", "motdepasse-test", profile=Profile.ASSOCIATION)
        self.assertTrue(commerce.is_merchant)
        self.assertFalse(commerce.is_association)
        self.assertTrue(asso.is_association)
        self.assertFalse(asso.is_coordination)
