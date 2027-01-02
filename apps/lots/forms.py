"""Formulaires de la déclaration d'un lot en trois étapes (F-04)."""

from decimal import Decimal

from django import forms
from django.utils import timezone

from .models import Nature, Storage
from .slots import available_slots


class StepWhatForm(forms.Form):
    """Étape 1 sur 3 : Quoi, et combien ?"""

    nature = forms.ChoiceField(label="Nature du lot", choices=Nature.choices, widget=forms.RadioSelect)
    storage = forms.ChoiceField(label="Conservation", choices=Storage.choices, widget=forms.RadioSelect)
    quantity = forms.IntegerField(label="Quantité (nombre d'unités)", min_value=1, max_value=10000)
    estimated_weight_kg = forms.DecimalField(
        label="Poids estimé (kg)", min_value=Decimal("0.1"), max_value=Decimal("5000"), decimal_places=1
    )
    description = forms.CharField(
        label="Contenu du lot", max_length=200, required=False, help_text="Par exemple : 20 baguettes, 6 croissants."
    )


class StepValueForm(forms.Form):
    """Étape 2 sur 3 : Valeur et date limite."""

    declared_value = forms.DecimalField(
        label="Valeur estimée (€)", min_value=Decimal("0"), max_value=Decimal("100000"), decimal_places=2
    )
    date_type = forms.ChoiceField(
        label="Type de date limite",
        choices=[("use_by", "DLC (date limite de consommation)"), ("best_before", "DDM (date de durabilité minimale)")],
        widget=forms.RadioSelect,
    )
    date_limit = forms.DateField(label="Date limite", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def clean(self):
        cleaned = super().clean()
        date_limit, date_type = cleaned.get("date_limit"), cleaned.get("date_type")
        # RG-04 : une DLC passée est refusée ; une DDM passée reste consommable et est acceptée.
        if date_limit and date_type == "use_by" and date_limit < timezone.localdate():
            self.add_error("date_limit", "La DLC est déjà passée : ce lot ne peut pas être donné.")
        return cleaned


class StepSlotForm(forms.Form):
    """Étape 3 sur 3 : Créneau de retrait (RG-05)."""

    pickup_slot = forms.ChoiceField(label="Créneau de retrait", widget=forms.RadioSelect)

    def __init__(self, *args, last_day=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pickup_slot"].choices = [(key, label) for key, _s, _e, label in available_slots(last_day=last_day)]
        if not self.fields["pickup_slot"].choices:
            self.fields["pickup_slot"].help_text = (
                "Aucun créneau disponible avant la DLC."
                if last_day
                else "Aucun créneau disponible aujourd'hui ni demain."
            )
        elif last_day:
            self.fields[
                "pickup_slot"
            ].help_text = "Seuls les créneaux qui se terminent avant la fin de la DLC sont proposés."


STEPS = [
    (1, "Quoi, et combien ?", StepWhatForm),
    (2, "Valeur et date limite", StepValueForm),
    (3, "Créneau de retrait", StepSlotForm),
]


class HandoverForm(forms.Form):
    """F-11 Confirmer la remise (écran 12)."""

    actual_weight_kg = forms.DecimalField(
        label="Poids réel (kg)",
        min_value=Decimal("0.1"),
        max_value=Decimal("5000"),
        decimal_places=1,
        help_text="Prérempli avec le poids estimé.",
    )
    confirmed_value = forms.DecimalField(
        label="Valeur confirmée (€)",
        min_value=Decimal("0"),
        max_value=Decimal("100000"),
        decimal_places=2,
        help_text="Utilisée pour votre attestation de don.",
    )
