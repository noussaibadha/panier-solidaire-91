"""Test de charge de la réservation (exigence de performance de la partie 1.2).

Lance un serveur (Gunicorn de préférence ; en HTTP local, avec DJANGO_SECURE_COOKIES=0), puis :

    python manage.py test_de_charge --base-url http://127.0.0.1:8000

La commande crée des associations et des lots de test, puis des associations
réservent en parallèle, par de vraies requêtes HTTP, les mêmes lots en même temps.
Elle mesure les temps de réponse et vérifie dans la base qu'aucun lot n'a deux
réservations actives. Refusée hors du mode DEBUG, sauf avec --force.
"""

import re
import statistics
import threading
import time
from datetime import timedelta
from decimal import Decimal
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count, Q
from django.utils import timezone

from apps.accounts.models import Association, Merchant, Profile, Registration, User
from apps.lots.models import Lot, LotStatus, Reservation

PASSWORD = "Charge-Panier-2026"  # noqa: S105 - comptes de test créés par la commande
CSRF_RE = re.compile(r'name="csrfmiddlewaretoken" value="([^"]+)"')


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _Client:
    def __init__(self, base):
        self.base = base
        self.jar = CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.jar), _NoRedirect)

    def request(self, path, data=None):
        body = urlencode(data).encode() if data is not None else None
        req = Request(self.base + path, data=body, headers={"Referer": self.base + path})  # noqa: S310
        start = time.perf_counter()
        try:
            with self.opener.open(req, timeout=30) as response:
                status, text = response.status, response.read().decode()
        except HTTPError as error:
            status, text = error.code, error.read().decode()
        return status, text, (time.perf_counter() - start) * 1000

    def csrf_token(self):
        return next(cookie.value for cookie in self.jar if cookie.name == "csrftoken")

    def login(self, email):
        _, page, _ = self.request("/connexion/")
        token = CSRF_RE.search(page).group(1)
        status, _, _ = self.request(
            "/connexion/", {"csrfmiddlewaretoken": token, "username": email, "password": PASSWORD}
        )
        if status != 302:
            raise CommandError(f"Connexion refusée pour {email} (code {status}).")


class Command(BaseCommand):
    help = "Test de charge des réservations concurrentes, par HTTP, sur un serveur lancé."

    def add_arguments(self, parser):
        parser.add_argument("--base-url", default="http://127.0.0.1:8000")
        parser.add_argument("--associations", type=int, default=10)
        parser.add_argument("--lots", type=int, default=105, help="105 = trois fois le pic horaire de 2028")
        parser.add_argument("--force", action="store_true")

    def handle(self, *args, **opts):
        if not settings.DEBUG and not opts["force"]:
            raise CommandError("Test de charge : utilisez --force hors du mode DEBUG.")
        associations, lot_ids = self._prepare(opts["associations"], opts["lots"])
        base = opts["base_url"].rstrip("/")
        timings, outcomes, lock = [], {"ok": 0, "conflit": 0, "autre": 0}, threading.Lock()
        barrier = threading.Barrier(len(associations))

        errors = []

        def worker(email):
            try:
                client = _Client(base)
                client.login(email)
            except Exception as error:  # noqa: BLE001 - remonté après la fin des fils
                errors.append(f"{email} : {error}")
                barrier.abort()
                return
            try:
                barrier.wait()
            except threading.BrokenBarrierError:
                return
            for lot_id in lot_ids:  # toutes les associations visent les mêmes lots, dans le même ordre
                _, _, ms_list = client.request("/association/lots/")
                token = client.csrf_token()
                status, _, ms = client.request(f"/association/lots/{lot_id}/reserver/", {"csrfmiddlewaretoken": token})
                key = "ok" if status == 302 else "conflit" if status == 409 else "autre"
                with lock:
                    timings.extend([ms_list, ms])
                    outcomes[key] += 1

        threads = [threading.Thread(target=worker, args=(email,)) for email in associations]
        start = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        duration = time.perf_counter() - start
        if errors or not timings:
            raise CommandError("Le test n'a pas pu démarrer : " + "; ".join(errors[:3]))

        doubles = (
            Lot.objects.filter(pk__in=lot_ids)
            .annotate(active=Count("reservations", filter=Q(reservations__cancelled_at__isnull=True)))
            .filter(active__gt=1)
            .count()
        )
        reserved = Lot.objects.filter(pk__in=lot_ids, status=LotStatus.RESERVED).count()
        ordered = sorted(timings)
        p95 = ordered[int(len(ordered) * 0.95) - 1]
        self.stdout.write(
            f"{len(timings)} requêtes en {duration:.1f} s par {len(associations)} associations simultanées\n"
            f"Temps de réponse : médiane {statistics.median(ordered):.0f} ms, 95e centile {p95:.0f} ms, "
            f"maximum {ordered[-1]:.0f} ms\n"
            f"Réservations : {outcomes['ok']} acceptées, {outcomes['conflit']} refusées (lot déjà pris), "
            f"{outcomes['autre']} autres réponses\n"
            f"Lots réservés : {reserved} sur {len(lot_ids)} ; lots avec deux réservations actives : {doubles}"
        )
        if doubles or outcomes["autre"] or outcomes["ok"] != len(lot_ids):
            raise CommandError("Échec : doublon, erreur ou lot non réservé.")
        self.stdout.write(self.style.SUCCESS("Réussi : chaque lot a exactement une réservation."))

    def _prepare(self, n_associations, n_lots):
        emails = []
        for i in range(1, n_associations + 1):
            email = f"charge{i}@test.fr"
            user, created = User.objects.get_or_create(email=email, defaults={"profile": Profile.ASSOCIATION})
            if created:
                user.set_password(PASSWORD)
                user.save()
                Registration.objects.create(user=user, status=Registration.Status.APPROVED)
                Association.objects.create(
                    user=user, name=f"Association de test {i}", commune="Évry-Courcouronnes", contact_name="Test"
                )
            emails.append(email)
        merchant_user, created = User.objects.get_or_create(
            email="charge-commerce@test.fr", defaults={"profile": Profile.MERCHANT}
        )
        if created:
            Registration.objects.create(user=merchant_user, status=Registration.Status.APPROVED)
            Merchant.objects.create(
                user=merchant_user, name="Commerce de test", address="1 rue du Test", commune="Évry-Courcouronnes",
                contact_name="Test",
            )  # fmt: skip
        start = timezone.now() + timedelta(hours=1)
        lots = [
            Lot(
                merchant=merchant_user.merchant,
                nature="bread",
                storage="ambient",
                quantity=10,
                estimated_weight_kg=Decimal("5.0"),
                declared_value=Decimal("10.00"),
                use_by_date=timezone.localdate() + timedelta(days=1),
                pickup_slot_start=start,
                pickup_slot_end=start + timedelta(hours=2),
            )  # fmt: skip
            for _ in range(n_lots)
        ]
        created_lots = Lot.objects.bulk_create(lots)
        Reservation.objects.filter(lot__in=created_lots).delete()
        return emails, [lot.pk for lot in created_lots]
