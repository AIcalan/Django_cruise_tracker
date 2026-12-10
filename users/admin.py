from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Booking, CustomUser, PriceAlert, UserCruisePreference


class UserCruisePreferenceInline(admin.StackedInline):
    model = UserCruisePreference
    can_delete = False
    verbose_name_plural = "Cruise Preferences"


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "plan", "is_staff")
    list_filter = ("plan", "is_staff", "is_superuser")
    inlines = (UserCruisePreferenceInline,)
    fieldsets = UserAdmin.fieldsets + (
        ("Subscription & Billing", {"fields": ("plan", "stripe_customer_id", "stripe_subscription_id")}),
    )


@admin.register(UserCruisePreference)
class UserCruisePreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "cruise_line",
        "departure_month",
        "departure_port",
        "destination_port",
        "currency",
        "target_min",
        "target_max",
        "updated_at",
    )
    list_filter = ("currency", "cruise_line", "departure_month")
    search_fields = (
        "user__username",
        "user__email",
        "preferred_ships",
        "departure_port",
        "destination_port",
        "must_pass_ports",
    )
    readonly_fields = ("updated_at",)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("booking_reference", "user", "fare", "guests_count", "total_amount", "currency", "status", "created_at")
    list_filter = ("status", "currency", "created_at")
    search_fields = ("booking_reference", "user__username", "user__email", "fare__sailing__itinerary_name")
    readonly_fields = ("booking_reference", "created_at", "updated_at")


@admin.register(PriceAlert)
class PriceAlertAdmin(admin.ModelAdmin):
    list_display = ("user", "sailing", "fare", "target_price", "currency", "is_active", "last_notified_at")
    list_filter = ("is_active", "currency")
    search_fields = ("user__username", "user__email", "sailing__itinerary_name")
