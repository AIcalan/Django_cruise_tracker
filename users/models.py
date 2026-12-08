from django.db import models

# Create your models here.
# users/models.py
from django.contrib.auth.models import AbstractUser
from django.db import models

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
    stripe_customer_id = models.CharField(max_length=255, blank=True, null=True)
    stripe_subscription_id = models.CharField(max_length=255, blank=True, null=True)

    # Helper property for checking access in views/templates
    @property
    def is_pro(self):
        return self.plan == self.Plan.PRO
