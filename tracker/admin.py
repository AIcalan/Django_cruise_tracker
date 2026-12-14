from django import forms
from django.contrib import admin
from django.contrib.admin.widgets import FilteredSelectMultiple

from .models import CruiseLine, Fare, ItineraryDay, Port, Sailing, Ship

from trips.models import FareObservation


class FareObservationInline(admin.TabularInline):
    model = FareObservation
    extra = 0
    fields = ("recorded_at", "price", "price_per_night")
    readonly_fields = ("recorded_at", "price", "price_per_night")
    ordering = ("-recorded_at",)
    can_delete = False

# --- Forms ---
class SailingAdminForm(forms.ModelForm):
    ports = forms.ModelMultipleChoiceField(
        queryset=Port.objects.all(),
        widget=FilteredSelectMultiple(
            verbose_name="Ports of Call",
            is_stacked=False,
            attrs={"rows": "6"},
        ),
        required=False,
        label="Ports of Call",
    )

    class Meta:
        model = Sailing
        fields = "__all__"


class ItineraryDayAdminForm(forms.ModelForm):
    ports = forms.ModelMultipleChoiceField(
        queryset=Port.objects.all(),
        widget=FilteredSelectMultiple(
            verbose_name="Ports",
            is_stacked=False,
            attrs={"rows": "4"},
        ),
        required=False,
        label="Ports (leave empty for At Sea)",
    )

    class Meta:
        model = ItineraryDay
        fields = "__all__"


# --- Inlines ---
class FareInline(admin.TabularInline):
    model = Fare
    extra = 0
    fields = (
        "cabin_category",
        "grade_name",
        "currency",
        "current_price",
        "current_price_per_night",
        "historical_low",
        "historical_median",
        "last_checked_at",
    )
    readonly_fields = ("last_checked_at",)


class ItineraryDayInline(admin.TabularInline):
    model = ItineraryDay
    extra = 0
    filter_horizontal = ("ports",)


# --- ModelAdmins ---
class CruiseLineAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "booking_email")
    list_display_links = ("name", "slug")
    list_editable = ("booking_email",)
    search_fields = ("slug", "name")


class ShipAdmin(admin.ModelAdmin):
    list_display = ("slug", "name", "cruise_line", "ship_class", "entered_service", "imo")
    list_display_links = ("slug", "name")
    list_filter = ("cruise_line", "ship_class")
    search_fields = ("name", "official_name", "slug", "imo")
    list_per_page = 25
    show_facets = admin.ShowFacets.ALWAYS

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("cruise_line")


class PortAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "region")
    list_display_links = ("id", "name")
    list_filter = ("region",)
    list_editable = ("region",)
    search_fields = ("name", "region")
    list_per_page = 25
    show_facets = admin.ShowFacets.ALWAYS


class SailingAdmin(admin.ModelAdmin):
    form = SailingAdminForm
    inlines = [FareInline, ItineraryDayInline]
    list_display = (
        "id",
        "external_id",
        "itinerary_name",
        "cruise_line",
        "ship",
        "nights",
        "departure_date",
        "departure_port",
        "end_port",
        "round_trip",
        "display_ports",
    )
    list_display_links = ("id", "external_id", "itinerary_name")
    list_filter = ("cruise_line", "round_trip", "taxes_included", "departure_date")
    list_editable = ("round_trip",)
    search_fields = (
        "external_id",
        "itinerary_name",
        "ship__name",
        "departure_port__name",
        "end_port__name",
        "ports__name",
        "destination_raw",
    )
    autocomplete_fields = ("departure_port", "end_port", "ship")
    list_per_page = 25
    show_facets = admin.ShowFacets.ALWAYS

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("cruise_line", "ship", "departure_port", "end_port")
            .prefetch_related("ports")
        )

    def display_ports(self, obj):
        return ", ".join([port.name for port in obj.ports.all()]) or "None"

    display_ports.short_description = "Ports of Call"


class ItineraryDayAdmin(admin.ModelAdmin):
    form = ItineraryDayAdminForm
    list_display = ("id", "sailing", "day_number", "display_ports")
    list_display_links = ("id", "sailing")
    list_filter = ("sailing__cruise_line", "day_number")
    search_fields = ("sailing__itinerary_name", "sailing__external_id", "ports__name")
    autocomplete_fields = ("sailing",)
    list_per_page = 25
    show_facets = admin.ShowFacets.ALWAYS

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("sailing", "sailing__ship")
            .prefetch_related("ports")
        )

    def display_ports(self, obj):
        return ", ".join([port.name for port in obj.ports.all()]) or "At Sea"

    display_ports.short_description = "Ports"


class FareAdmin(admin.ModelAdmin):
    inlines = [FareObservationInline]
    list_display = (
        "id",
        "sailing",
        "cabin_category",
        "grade_name",
        "currency",
        "current_price",
        "current_price_per_night",
        "historical_low",
        "historical_median",
        "observation_count",
        "last_checked_at",
    )
    list_display_links = ("id", "sailing")
    list_filter = ("cabin_category", "currency", "sailing__cruise_line")
    search_fields = ("sailing__itinerary_name", "sailing__external_id", "grade_name")
    autocomplete_fields = ("sailing",)
    list_per_page = 25
    show_facets = admin.ShowFacets.ALWAYS

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("sailing", "sailing__ship")


admin.site.register(CruiseLine, CruiseLineAdmin)
admin.site.register(Ship, ShipAdmin)
admin.site.register(Port, PortAdmin)
admin.site.register(Sailing, SailingAdmin)
admin.site.register(ItineraryDay, ItineraryDayAdmin)
admin.site.register(Fare, FareAdmin)

