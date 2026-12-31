from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction

from .models import Association, Merchant, Profile, Registration, User


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="Adresse e-mail",
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}),
    )
    password = forms.CharField(
        label="Mot de passe",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    error_messages = {
        "invalid_login": "Adresse e-mail ou mot de passe incorrect.",
        "inactive": "Ce compte est désactivé.",
    }

    def clean_username(self):
        # B-07 : les adresses sont enregistrées en minuscules à l'inscription ; la connexion fait de même,
        # sinon « Ferrier@demo.fr » est refusé alors que le compte existe.
        return self.cleaned_data["username"].lower()


class _SignupBaseForm(forms.Form):
    """Champs communs à l'inscription d'un Commerce et d'une Association (F-01)."""

    contact_name = forms.CharField(label="Nom du contact", max_length=120)
    email = forms.EmailField(label="Adresse e-mail", widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    password1 = forms.CharField(
        label="Mot de passe",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="12 caractères au minimum.",
    )
    password2 = forms.CharField(
        label="Confirmer le mot de passe",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    profile: str = ""

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Les deux mots de passe ne sont pas identiques.")
        if p1:
            try:
                password_validation.validate_password(p1, User(email=cleaned.get("email", "")))
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return cleaned

    def create_organisation(self, user):  # pragma: no cover - implémenté par les sous-classes
        raise NotImplementedError

    @transaction.atomic
    def save(self) -> User:
        user = User.objects.create_user(
            email=self.cleaned_data["email"],
            password=self.cleaned_data["password1"],
            profile=self.profile,
        )
        self.create_organisation(user)
        Registration.objects.create(user=user)
        return user


class MerchantSignupForm(_SignupBaseForm):
    profile = Profile.MERCHANT
    name = forms.CharField(label="Nom du commerce", max_length=120)
    address = forms.CharField(label="Adresse", max_length=200)
    commune = forms.CharField(label="Commune", max_length=80)

    field_order = ["name", "address", "commune", "contact_name", "email", "password1", "password2"]

    def create_organisation(self, user):
        Merchant.objects.create(
            user=user,
            name=self.cleaned_data["name"],
            address=self.cleaned_data["address"],
            commune=self.cleaned_data["commune"],
            contact_name=self.cleaned_data["contact_name"],
        )


class AssociationSignupForm(_SignupBaseForm):
    profile = Profile.ASSOCIATION
    name = forms.CharField(label="Nom de l'association", max_length=120)
    commune = forms.CharField(label="Commune", max_length=80)
    has_refrigerated_vehicle = forms.TypedChoiceField(
        label="Votre association dispose-t-elle d'un véhicule frigorifique ?",
        choices=[("yes", "Oui"), ("no", "Non")],
        coerce=lambda value: value == "yes",
        widget=forms.RadioSelect,
    )

    field_order = ["name", "commune", "has_refrigerated_vehicle", "contact_name", "email", "password1", "password2"]

    def create_organisation(self, user):
        Association.objects.create(
            user=user,
            name=self.cleaned_data["name"],
            commune=self.cleaned_data["commune"],
            contact_name=self.cleaned_data["contact_name"],
            has_refrigerated_vehicle=self.cleaned_data["has_refrigerated_vehicle"],
        )


class RejectRegistrationForm(forms.Form):
    reason = forms.ChoiceField(
        label="Motif du refus",
        choices=[("", "Choisir un motif")] + list(Registration.RejectionReason.choices),
    )
    confirm = forms.BooleanField(label="Je confirme le refus de cette inscription.")
