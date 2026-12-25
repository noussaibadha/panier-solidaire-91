from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.accounts.testing import make_association, make_merchant
from apps.lots.models import LotStatus, Reservation
from apps.lots.testing import make_lot


class CloseExpiredLotsTests(TestCase):
    """RG-03 : fin du créneau de retrait."""

    def test_command_expires_declared_and_reserved_lots(self):
        merchant = make_merchant()
        declared = make_lot(merchant, start_in_hours=-3, duration_hours=1)
        reserved = make_lot(merchant, status="reserved", start_in_hours=-3, duration_hours=1)
        Reservation.objects.create(lot=reserved, association=make_association())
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
