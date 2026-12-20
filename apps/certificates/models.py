"""Attestations de don (F-10). Les totaux et les lignes sont figés à l'émission (RG-08)."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.accounts.models import Merchant


class DonationCertificate(models.Model):
    merchant = models.ForeignKey(Merchant, on_delete=models.PROTECT, related_name="certificates")
    period_start = models.DateField("du")
    period_end = models.DateField("au")
    lot_count = models.PositiveIntegerField()
    total_weight_kg = models.DecimalField(max_digits=10, decimal_places=1)
    total_value = models.DecimalField(max_digits=12, decimal_places=2)
    lots_without_handover = models.PositiveIntegerField(default=0)
    lines = models.JSONField(default=list, help_text="Lots retenus, copiés à l'émission.")
    issued_at = models.DateTimeField(default=timezone.now)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = "donation_certificates"
        ordering = ["-issued_at"]
        verbose_name = "attestation de don"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")), name="certificate_period_ordered"
            ),
        ]

    def __str__(self):
        return f"Attestation {self.merchant.name}, du {self.period_start:%d/%m/%Y} au {self.period_end:%d/%m/%Y}"
