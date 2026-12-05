
# Create your models here.
from django.db import models
from django.db.models import Min


class CruiseLine(models.Model):
    slug = models.SlugField(primary_key=True, max_length=50)  # e.g., 'celebrity', 'royal', 'ncl', 'msc'
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class Ship(models.Model):
    slug = models.SlugField(primary_key=True, max_length=100)
    cruise_line = models.ForeignKey(CruiseLine, on_delete=models.CASCADE, related_name="ships")
    name = models.CharField(max_length=100)
    official_name = models.CharField(max_length=100, blank=True)
    imo = models.CharField(max_length=7, blank=True)
    ship_class = models.CharField(max_length=50, blank=True)
    entered_service = models.CharField(max_length=20, blank=True)  # Supports YYYY, YYYY-MM, or YYYY-MM-DD
    gross_tonnage = models.PositiveIntegerField(null=True, blank=True)
    passengers_double = models.PositiveIntegerField(null=True, blank=True)
    passengers_max = models.PositiveIntegerField(null=True, blank=True)
    crew = models.PositiveIntegerField(null=True, blank=True)
    cabins = models.PositiveIntegerField(null=True, blank=True)
    length_metres = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    beam_metres = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    space_ratio = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    last_refurbished = models.CharField(max_length=20, blank=True, null=True)
    researched_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} ({self.cruise_line.name})"


class Port(models.Model):
    name = models.CharField(max_length=150, unique=True)
    region = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return self.name


class Sailing(models.Model):
    external_id = models.PositiveIntegerField(unique=True, null=True, blank=True)
    cruise_line = models.ForeignKey(CruiseLine, on_delete=models.CASCADE, related_name="sailings")
    ship = models.ForeignKey(Ship, on_delete=models.CASCADE, related_name="sailings")
    itinerary_name = models.CharField(max_length=255)
    nights = models.PositiveSmallIntegerField()
    departure_date = models.DateField(db_index=True)
    return_date = models.DateField()
    departure_port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="departing_sailings")
    end_port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="ending_sailings", null=True, blank=True)
    ports = models.ManyToManyField(Port, related_name="sailings", blank=True)  # Matches API's flat "ports" array
    round_trip = models.BooleanField(default=True)
    destination_raw = models.CharField(max_length=100)
    regions = models.JSONField(default=list)
    sea_days = models.PositiveSmallIntegerField(default=0)
    port_days = models.PositiveSmallIntegerField(null=True, blank=True)
    sea_day_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    max_consecutive_sea_days = models.PositiveSmallIntegerField(null=True, blank=True)
    taxes_included = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=["ship", "itinerary_name", "nights"]),
            models.Index(fields=["departure_date", "nights"]),
        ]

    def __str__(self):
        return f"{self.ship.name} - {self.itinerary_name} ({self.departure_date})"


class ItineraryDay(models.Model):
    sailing = models.ForeignKey(Sailing, on_delete=models.CASCADE, related_name="days")
    day_number = models.PositiveSmallIntegerField()
    ports = models.ManyToManyField(Port, blank=True)  # Empty = At Sea

    class Meta:
        unique_together = ("sailing", "day_number")
        ordering = ["day_number"]


class Fare(models.Model):
    """Represents a distinct cabin grade on a specific sailing."""
    CABIN_CHOICES = [
        ("inside", "Inside"),
        ("outside", "Ocean View"),
        ("balcony", "Balcony"),
        ("suite", "Suite"),
    ]

    sailing = models.ForeignKey(Sailing, on_delete=models.CASCADE, related_name="fares")
    cabin_category = models.CharField(max_length=20, choices=CABIN_CHOICES, db_index=True)
    grade_name = models.CharField(max_length=100)  # e.g., "Veranda", "AquaClass"
    currency = models.CharField(max_length=3, default="GBP")

    # Denormalized current state & cached historical summary for fast search filtering
    current_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    current_price_per_night = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, db_index=True)
    historical_low = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    historical_median = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    observation_count = models.PositiveIntegerField(default=0)
    first_recorded_at = models.DateTimeField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_price_changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("sailing", "cabin_category", "grade_name", "currency")

    def __str__(self):
        return f"{self.sailing} | {self.grade_name} ({self.current_price} {self.currency})"


class FareObservation(models.Model):
    """Time-series table storing every historical price check for trend analysis."""
    fare = models.ForeignKey(Fare, on_delete=models.CASCADE, related_name="observations")
    recorded_at = models.DateTimeField(db_index=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    price_per_night = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["recorded_at"]
        indexes = [
            models.Index(fields=["fare", "recorded_at"]),
        ]
