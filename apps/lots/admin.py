from django.contrib import admin

from .models import Handover, Lot, Reservation


@admin.register(Lot)
class LotAdmin(admin.ModelAdmin):
    list_display = ("pk", "merchant", "nature", "storage", "status", "pickup_slot_start")
    list_filter = ("status", "storage", "nature")


admin.site.register(Reservation)
admin.site.register(Handover)
