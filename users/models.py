from django.db import models
from django.contrib.auth.models import AbstractUser
import uuid
# Create your models here.
# users/models.py

class CustomUser(AbstractUser):
    class Plan(models.TextChoices):
        FREE = 'FREE', 'Free Plan'
        PRO = 'PRO', 'Pro Plan'

    # Subscription & Billing fields
    plan = models.CharField(
        max_length=10,
        choices=Plan.choices,
        default=Plan.FREE,
    )
    email = models.EmailField(unique=True)
    stripe_customer_id = models.CharField(max_length=255, blank=True, null=True)
    stripe_subscription_id = models.CharField(max_length=255, blank=True, null=True)

    # Helper property for checking access in views/templates
    @property
    def is_pro(self):
        return self.plan == self.Plan.PRO

class UserCruisePreference(models.Model):
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="cruise_preference",
    )
    departure_month = models.CharField(max_length=7, blank=True, default="2027-03")
    cruise_line = models.CharField(max_length=100, blank=True, default="All Cruise Lines")
    preferred_ships = models.CharField(max_length=255, blank=True)
    departure_port = models.CharField(max_length=150, blank=True)
    destination_port = models.CharField(max_length=150, blank=True)
    must_pass_ports = models.CharField(max_length=255, blank=True)
    currency = models.CharField(max_length=3, default="GBP")
    target_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    target_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user} Preferences ({self.currency})"



class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Payment"
        CONFIRMED = "CONFIRMED", "Confirmed"
        CANCELLED = "CANCELLED", "Cancelled"
        COMPLETED = "COMPLETED", "Completed"

    booking_reference = models.CharField(max_length=12, unique=True, editable=False)
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    fare = models.ForeignKey(
        "tracker.Fare",
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    guests_count = models.PositiveSmallIntegerField(default=2)
    price_per_person = models.DecimalField(max_digits=10, decimal_places=2)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="GBP")

    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    stripe_checkout_session_id = models.CharField(max_length=255, blank=True, null=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.booking_reference:
            self.booking_reference = f"CRZ-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.booking_reference} | {self.user} | {self.fare.sailing}"


class PriceAlert(models.Model):
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="price_alerts",
    )
    sailing = models.ForeignKey(
        "tracker.Sailing",
        on_delete=models.CASCADE,
        related_name="price_alerts",
    )
    fare = models.ForeignKey(
        "tracker.Fare",
        on_delete=models.CASCADE,
        related_name="price_alerts",
        null=True,
        blank=True,
    )
    target_price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="GBP")
    is_active = models.BooleanField(default=True, db_index=True)
    last_notified_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    last_notified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("user", "sailing", "fare")

    def __str__(self):
        target = self.fare.grade_name if self.fare else "Any Cabin"
        return f"{self.user} -> {self.sailing} ({target} <= {self.target_price} {self.currency})"

class PreferenceAlertLog(models.Model):
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="preference_alert_logs",
    )
    sailing = models.ForeignKey(
        "tracker.Sailing",
        on_delete=models.CASCADE,
    )
    notified_price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="GBP")
    sent_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "sailing")


