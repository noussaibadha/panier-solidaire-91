from django.contrib import admin

from .models import Lot


@admin.register(Lot)
class LotAdmin(admin.ModelAdmin):
    list_display = ("pk", "merchant", "nature", "storage", "status", "pickup_slot_start")
    list_filter = ("status", "storage", "nature")
