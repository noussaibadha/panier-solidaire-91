from django.contrib import admin

from .models import DonationCertificate


@admin.register(DonationCertificate)
class DonationCertificateAdmin(admin.ModelAdmin):
    list_display = ("merchant", "period_start", "period_end", "lot_count", "total_value", "issued_at")
    readonly_fields = [f.name for f in DonationCertificate._meta.fields]
