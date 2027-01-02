"""Test de concurrence de F-07 : deux réservations simultanées du même lot (figure 4).

Il exige PostgreSQL : SQLite n'a qu'un seul écrivain et ne teste pas le verrou de ligne.
"""

import threading

from django.db import IntegrityError, connections, transaction
from django.test import TransactionTestCase, skipUnlessDBFeature

from apps.accounts.testing import make_association, make_merchant
from apps.lots import services
from apps.lots.models import LotStatus, Reservation
from apps.lots.testing import make_lot


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentReservationTests(TransactionTestCase):
    def test_only_one_of_simultaneous_reservations_succeeds(self):
        lot = make_lot(make_merchant())
        associations = [make_association() for _ in range(5)]
        barrier = threading.Barrier(len(associations))
        results = []

        def attempt(association):
            try:
                barrier.wait()
                services.reserve_lot(association, lot.pk)
                results.append("ok")
            except services.LotAlreadyTaken:
                results.append("conflict")
            finally:
                connections.close_all()

        threads = [threading.Thread(target=attempt, args=(a,)) for a in associations]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(results.count("ok"), 1, results)
        self.assertEqual(results.count("conflict"), len(associations) - 1, results)
        self.assertEqual(Reservation.objects.filter(lot=lot).count(), 1)
        lot.refresh_from_db()
        self.assertEqual(lot.status, LotStatus.RESERVED)

    def test_database_refuses_two_active_reservations(self):
        """RG-01 : la contrainte d'unicité partielle tient même si le code applicatif était contourné."""
        lot = make_lot(make_merchant())
        Reservation.objects.create(lot=lot, association=make_association())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Reservation.objects.create(lot=lot, association=make_association())
