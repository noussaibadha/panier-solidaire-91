from django.contrib import admin

from .models import Association, Merchant, Registration, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "profile", "is_active", "date_joined")
    list_filter = ("profile", "is_active")
    search_fields = ("email",)
    exclude = ("password",)


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "rejection_reason", "requested_at", "decided_at")
    list_filter = ("status",)


admin.site.register(Merchant)
admin.site.register(Association)
