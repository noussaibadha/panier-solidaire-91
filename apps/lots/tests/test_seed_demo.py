from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.lots.models import Lot


@override_settings(DEBUG=True)
class SeedDemoTests(TestCase):
    def test_creates_accounts_and_is_idempotent(self):
        call_command("seed_demo", stdout=StringIO())
        users, lots = User.objects.count(), Lot.objects.count()
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual((User.objects.count(), Lot.objects.count()), (users, lots))
        self.assertTrue(User.objects.get(email="coordination@demo.fr").is_coordination)
        self.assertTrue(Lot.objects.filter(status="collected").exists())
