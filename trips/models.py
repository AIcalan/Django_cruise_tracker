from django.db import models
from tracker.models import Fare
# Create your models here.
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
        db_table = "trips_fare_observation"