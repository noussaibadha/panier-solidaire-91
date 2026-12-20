"""Lots (F-04, F-05, F-12) et leur cycle de vie (figure 2 du dossier)."""

from django.db import models
from django.utils import timezone

from apps.accounts.models import Association, Merchant


class Nature(models.TextChoices):
    BREAD = "bread", "Pain et viennoiserie"
    FRUIT_VEG = "fruit_veg", "Fruits et légumes"
    DAIRY = "dairy", "Produits laitiers"
    PREPARED = "prepared", "Plats préparés"
    GROCERY = "grocery", "Épicerie"
    OTHER = "other", "Autre"


class Storage(models.TextChoices):
    AMBIENT = "ambient", "Ambiant"
    FRESH = "fresh", "Frais"
    FROZEN = "frozen", "Surgelé"


COLD_STORAGES = (Storage.FRESH, Storage.FROZEN)


class LotStatus(models.TextChoices):
    DECLARED = "declared", "Déclaré"
    RESERVED = "reserved", "Réservé"
    COLLECTED = "collected", "Collecté"
    NOT_COLLECTED = "not_collected", "Non collecté"


class LotQuerySet(models.QuerySet):
    def expire_past_slots(self, now=None) -> int:
        """RG-03 : à la fin du créneau, un lot Déclaré ou Réservé passe en Non collecté.

        Appelée par le script `close_expired_lots` et avant chaque affichage de liste,
        si bien qu'un lot expiré n'est jamais proposé, même entre deux passages du script.
        """
        now = now or timezone.now()
        return self.filter(
            status__in=[LotStatus.DECLARED, LotStatus.RESERVED],
            pickup_slot_end__lte=now,
        ).update(status=LotStatus.NOT_COLLECTED)

    def with_active_reservation(self):
        return self.prefetch_related(
            models.Prefetch(
                "reservations",
                queryset=Reservation.objects.filter(cancelled_at__isnull=True).select_related("association"),
                to_attr="active_reservations",
            )
        )


class Lot(models.Model):
    merchant = models.ForeignKey(Merchant, on_delete=models.PROTECT, related_name="lots")
    nature = models.CharField("nature", max_length=20, choices=Nature.choices)
    storage = models.CharField("conservation", max_length=10, choices=Storage.choices)
    quantity = models.PositiveIntegerField("quantité")
    estimated_weight_kg = models.DecimalField("poids estimé (kg)", max_digits=7, decimal_places=1)
    description = models.CharField("contenu du lot", max_length=200, blank=True)
    declared_value = models.DecimalField("valeur déclarée (€)", max_digits=9, decimal_places=2)
    use_by_date = models.DateField("DLC", null=True, blank=True)
    best_before_date = models.DateField("DDM", null=True, blank=True)
    pickup_slot_start = models.DateTimeField("début du créneau de retrait")
    pickup_slot_end = models.DateTimeField("fin du créneau de retrait")
    status = models.CharField(max_length=15, choices=LotStatus.choices, default=LotStatus.DECLARED)
    created_at = models.DateTimeField(default=timezone.now)

    objects = LotQuerySet.as_manager()

    class Meta:
        db_table = "lots"
        ordering = ["-created_at"]
        verbose_name = "lot"
        indexes = [
            models.Index(fields=["status", "pickup_slot_end"]),
            models.Index(fields=["merchant", "-created_at"]),
        ]
        constraints = [
            # Exactement une date limite : DLC ou DDM (glossaire).
            models.CheckConstraint(
                condition=(models.Q(use_by_date__isnull=False, best_before_date__isnull=True))
                | (models.Q(use_by_date__isnull=True, best_before_date__isnull=False)),
                name="lot_exactly_one_date_limit",
            ),
            models.CheckConstraint(
                condition=models.Q(pickup_slot_end__gt=models.F("pickup_slot_start")),
                name="lot_pickup_slot_ordered",
            ),
            models.CheckConstraint(condition=models.Q(estimated_weight_kg__gt=0), name="lot_weight_positive"),
            models.CheckConstraint(condition=models.Q(declared_value__gte=0), name="lot_value_not_negative"),
        ]

    def __str__(self):
        return f"{self.get_nature_display()}, {self.estimated_weight_kg} kg ({self.merchant.name})"

    @property
    def needs_cold(self) -> bool:
        return self.storage in COLD_STORAGES

    @property
    def date_limit(self):
        return self.use_by_date or self.best_before_date

    @property
    def date_limit_label(self) -> str:
        return "DLC" if self.use_by_date else "DDM"

    @property
    def is_urgent(self) -> bool:
        """RG-09 : badge « Urgent » quand la date limite est le jour même."""
        return self.date_limit == timezone.localdate()

    @property
    def slot_is_over(self) -> bool:
        return self.pickup_slot_end <= timezone.now()

    @property
    def retained_weight_kg(self):
        """Poids retenu pour l'attestation et le bilan : réel si la Remise existe, sinon estimé."""
        handover = getattr(self, "handover", None)
        return handover.actual_weight_kg if handover else self.estimated_weight_kg

    @property
    def retained_value(self):
        """RG-07 : valeur confirmée si la Remise existe, sinon valeur déclarée."""
        handover = getattr(self, "handover", None)
        return handover.confirmed_value if handover else self.declared_value

    @property
    def active_reservation(self):
        """Réservation non annulée, ou None. Utilise le préchargement `with_active_reservation` s'il existe."""
        if hasattr(self, "active_reservations"):
            return self.active_reservations[0] if self.active_reservations else None
        return self.reservations.filter(cancelled_at__isnull=True).select_related("association").first()


class Reservation(models.Model):
    """Réservation d'un lot par une association (F-07). Les réservations annulées restent en historique."""

    lot = models.ForeignKey(Lot, on_delete=models.PROTECT, related_name="reservations")
    association = models.ForeignKey(Association, on_delete=models.PROTECT, related_name="reservations")
    reserved_at = models.DateTimeField(default=timezone.now)
    collected_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "reservations"
        ordering = ["-reserved_at"]
        verbose_name = "réservation"
        constraints = [
            # RG-01 : au plus une réservation active par lot, garanti par la base.
            models.UniqueConstraint(
                fields=["lot"],
                condition=models.Q(cancelled_at__isnull=True),
                name="reservation_one_active_per_lot",
            ),
            models.CheckConstraint(
                condition=models.Q(collected_at__isnull=True) | models.Q(cancelled_at__isnull=True),
                name="reservation_not_both_collected_and_cancelled",
            ),
        ]

    def __str__(self):
        return f"{self.lot} réservé par {self.association}"


class Handover(models.Model):
    """Remise (F-11) : le commerce confirme le poids réel et la valeur, à la place du bon papier."""

    lot = models.OneToOneField(Lot, on_delete=models.PROTECT, related_name="handover")
    actual_weight_kg = models.DecimalField("poids réel (kg)", max_digits=7, decimal_places=1)
    confirmed_value = models.DecimalField("valeur confirmée (€)", max_digits=9, decimal_places=2)
    confirmed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "handovers"
        verbose_name = "remise"
        constraints = [
            models.CheckConstraint(condition=models.Q(actual_weight_kg__gt=0), name="handover_weight_positive"),
            models.CheckConstraint(condition=models.Q(confirmed_value__gte=0), name="handover_value_not_negative"),
        ]

    def __str__(self):
        return f"Remise de {self.lot}"
