"""Comptes, profils et inscriptions (F-01, F-02, F-03).

Vocabulaire du glossaire : Commerce = merchant, Association = association,
Coordination = coordination, Inscription = registration.
"""

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class Profile(models.TextChoices):
    MERCHANT = "merchant", "Commerce"
    ASSOCIATION = "association", "Association"
    COORDINATION = "coordination", "Coordination"


class UserManager(BaseUserManager):
    """Gestionnaire d'utilisateurs identifiés par leur adresse e-mail."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("L'adresse e-mail est obligatoire.")
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("profile", Profile.COORDINATION)
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    email = models.EmailField("adresse e-mail", unique=True)
    profile = models.CharField("profil", max_length=20, choices=Profile.choices)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        db_table = "users"
        verbose_name = "utilisateur"

    def __str__(self):
        return self.email

    @property
    def is_merchant(self) -> bool:
        return self.profile == Profile.MERCHANT

    @property
    def is_association(self) -> bool:
        return self.profile == Profile.ASSOCIATION

    @property
    def is_coordination(self) -> bool:
        return self.profile == Profile.COORDINATION

    @property
    def is_approved(self) -> bool:
        """Un compte Coordination n'a pas d'inscription (RG-13) ; les autres doivent être Validés."""
        if self.is_coordination:
            return True
        registration = getattr(self, "registration", None)
        return registration is not None and registration.status == Registration.Status.APPROVED


class Merchant(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="merchant")
    name = models.CharField("nom du commerce", max_length=120)
    address = models.CharField("adresse", max_length=200)
    commune = models.CharField("commune", max_length=80)
    contact_name = models.CharField("nom du contact", max_length=120)

    class Meta:
        db_table = "merchants"
        ordering = ["name"]
        verbose_name = "commerce"

    def __str__(self):
        return f"{self.name} ({self.commune})"


class Association(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="association")
    name = models.CharField("nom de l'association", max_length=120)
    commune = models.CharField("commune", max_length=80)
    contact_name = models.CharField("nom du contact", max_length=120)
    has_refrigerated_vehicle = models.BooleanField("véhicule frigorifique", default=False)

    class Meta:
        db_table = "associations"
        ordering = ["name"]
        verbose_name = "association"

    def __str__(self):
        return self.name


class Registration(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        APPROVED = "approved", "Validée"
        REJECTED = "rejected", "Refusée"

    class RejectionReason(models.TextChoices):
        INCOMPLETE = "incomplete", "Dossier incomplet"
        OUT_OF_AREA = "out_of_area", "Zone non couverte"
        DUPLICATE = "duplicate", "Doublon de compte"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="registration")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    rejection_reason = models.CharField(max_length=20, choices=RejectionReason.choices, blank=True)
    requested_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decided_registrations",
    )

    class Meta:
        db_table = "registrations"
        ordering = ["requested_at"]
        verbose_name = "inscription"
        constraints = [
            # Un refus a toujours un motif (F-03, critère 3).
            models.CheckConstraint(
                condition=~models.Q(status="rejected") | ~models.Q(rejection_reason=""),
                name="registration_rejected_has_reason",
            )
        ]

    def __str__(self):
        return f"{self.user} : {self.get_status_display()}"

    @property
    def organisation_name(self) -> str:
        org = getattr(self.user, "merchant", None) or getattr(self.user, "association", None)
        return org.name if org else self.user.email

    def approve(self, by):
        self.status = self.Status.APPROVED
        self.rejection_reason = ""
        self.decided_at = timezone.now()
        self.decided_by = by
        self.save()

    def reject(self, by, reason):
        if reason not in self.RejectionReason.values:
            raise ValueError("Un refus exige un motif de la liste.")
        self.status = self.Status.REJECTED
        self.rejection_reason = reason
        self.decided_at = timezone.now()
        self.decided_by = by
        self.save()
