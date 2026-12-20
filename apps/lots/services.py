"""Règles métier des réservations (F-07, F-08, F-14).

Toute modification d'un lot réservable passe par ces fonctions : les vues ne
changent jamais un statut elles-mêmes. Chaque fonction verrouille la ligne du lot
(`select_for_update`) dans une transaction, ce qui rend la règle « un lot, une
seule association » vraie quel que soit le nombre de requêtes simultanées.
"""

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import COLD_STORAGES, Handover, Lot, LotStatus, Reservation


class ReservationError(Exception):
    """Action refusée par une règle métier. Le message est affiché tel quel."""


class LotAlreadyTaken(ReservationError):
    """Le lot vient d'être réservé par une autre association (écran 14)."""


def visible_lots_for(association):
    """F-06 : lots Déclarés, créneau non passé, compatibles avec l'équipement (RG-02)."""
    lots = Lot.objects.filter(status=LotStatus.DECLARED, pickup_slot_end__gt=timezone.now())
    if not association.has_refrigerated_vehicle:
        lots = lots.exclude(storage__in=COLD_STORAGES)
    return lots.select_related("merchant")


def hidden_cold_lots_count(association) -> int:
    if association.has_refrigerated_vehicle:
        return 0
    return Lot.objects.filter(
        status=LotStatus.DECLARED, pickup_slot_end__gt=timezone.now(), storage__in=COLD_STORAGES
    ).count()


def reserve_lot(association, lot_id) -> Reservation:
    """F-07 : réservation atomique d'un lot (figure 4 du dossier)."""
    try:
        with transaction.atomic():
            # La seconde requête attend ici que la première ait terminé sa transaction.
            lot = Lot.objects.select_for_update().get(pk=lot_id)
            if lot.status != LotStatus.DECLARED:
                raise LotAlreadyTaken("Ce lot vient d'être réservé par une autre association.")
            if lot.slot_is_over:
                raise ReservationError("Le créneau de retrait de ce lot est terminé.")
            if lot.needs_cold and not association.has_refrigerated_vehicle:
                # RG-02 : refusé côté serveur, même si la requête est forgée.
                raise ReservationError(
                    "Ce lot doit rester au froid : il faut un véhicule frigorifique pour le réserver."
                )
            reservation = Reservation.objects.create(lot=lot, association=association)
            lot.status = LotStatus.RESERVED
            lot.save(update_fields=["status"])
            return reservation
    except IntegrityError as error:
        # Filet de sécurité : la contrainte d'unicité partielle (RG-01) a refusé un doublon.
        raise LotAlreadyTaken("Ce lot vient d'être réservé par une autre association.") from error


def _active_reservation_for_update(association, lot_id):
    lot = Lot.objects.select_for_update().get(pk=lot_id)
    reservation = (
        Reservation.objects.select_for_update()
        .filter(lot=lot, association=association, cancelled_at__isnull=True)
        .first()
    )
    if reservation is None:
        raise ReservationError("Ce lot n'est pas réservé par votre association.")
    return lot, reservation


def confirm_collection(association, lot_id) -> Reservation:
    """F-08 : seule l'association réservante confirme la collecte, jusqu'à la fin du créneau."""
    with transaction.atomic():
        lot, reservation = _active_reservation_for_update(association, lot_id)
        if lot.status == LotStatus.COLLECTED:
            return reservation  # seconde confirmation sans effet
        if lot.status != LotStatus.RESERVED or lot.slot_is_over:
            raise ReservationError("Le créneau de retrait est terminé : la collecte ne peut plus être confirmée.")
        reservation.collected_at = timezone.now()
        reservation.save(update_fields=["collected_at"])
        lot.status = LotStatus.COLLECTED
        lot.save(update_fields=["status"])
        return reservation


def cancel_reservation(association, lot_id) -> Reservation:
    """F-14 : annulation avant la fin du créneau ; le lot redevient Déclaré et visible."""
    with transaction.atomic():
        lot, reservation = _active_reservation_for_update(association, lot_id)
        if lot.status != LotStatus.RESERVED or lot.slot_is_over:
            raise ReservationError("Ce lot ne peut plus être annulé.")
        reservation.cancelled_at = timezone.now()
        reservation.save(update_fields=["cancelled_at"])
        lot.status = LotStatus.DECLARED
        lot.save(update_fields=["status"])
        return reservation


def confirm_handover(merchant, lot_id, actual_weight_kg, confirmed_value) -> Handover:
    """F-11 : une seule Remise par lot, sur un lot Collecté du commerce, non modifiable ensuite."""
    with transaction.atomic():
        lot = Lot.objects.select_for_update().get(pk=lot_id, merchant=merchant)
        if lot.status != LotStatus.COLLECTED:
            raise ReservationError("La remise ne peut être confirmée que sur un lot Collecté.")
        if Handover.objects.filter(lot=lot).exists():
            raise ReservationError("La remise de ce lot a déjà été confirmée.")
        return Handover.objects.create(lot=lot, actual_weight_kg=actual_weight_kg, confirmed_value=confirmed_value)
