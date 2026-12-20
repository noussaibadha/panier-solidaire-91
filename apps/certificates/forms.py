from django import forms

from apps.accounts.models import Merchant, Registration


class CertificateForm(forms.Form):
    merchant = forms.ModelChoiceField(
        label="Commerce",
        queryset=Merchant.objects.filter(user__registration__status=Registration.Status.APPROVED),
        empty_label="Choisir un commerce",
    )
    period_start = forms.DateField(label="Du", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    period_end = forms.DateField(label="Au", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("period_start"), cleaned.get("period_end")
        if start and end and start > end:
            self.add_error("period_end", "La date de fin doit être après la date de début.")
        return cleaned
