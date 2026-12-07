from django.contrib import admin

from .models import FareObservation


class FareObservationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "display_sailing",
        "display_cabin",
        "recorded_at",
        "price",
        "price_per_night",
    )
    list_display_links = ("id", "display_sailing")
    list_filter = (
        "fare__cabin_category",
        "fare__sailing__cruise_line",
        "recorded_at",
    )
    search_fields = (
        "fare__sailing__itinerary_name",
        "fare__sailing__external_id",
        "fare__grade_name",
    )
    autocomplete_fields = ("fare",)
    date_hierarchy = "recorded_at"
    list_per_page = 25
    show_facets = admin.ShowFacets.ALWAYS

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("fare__sailing__ship", "fare__sailing__cruise_line")
        )

    def display_sailing(self, obj):
        sailing = obj.fare.sailing
        return f"{sailing.itinerary_name} ({sailing.departure_date})"

    display_sailing.short_description = "Sailing"
    display_sailing.admin_order_field = "fare__sailing__departure_date"

    def display_cabin(self, obj):
        return f"{obj.fare.cabin_category.title()} — {obj.fare.grade_name}"

    display_cabin.short_description = "Room Type"
    display_cabin.admin_order_field = "fare__cabin_category"


admin.site.register(FareObservation, FareObservationAdmin)
