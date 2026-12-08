from django.contrib import admin

# Register your models here.

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser

class CustomUserAdmin(UserAdmin):
    model = CustomUser
    # Add your custom fields to the admin detail view
    fieldsets = UserAdmin.fieldsets + (
        ('Billing & Subscription', {
            'fields': ('plan', 'stripe_customer_id', 'stripe_subscription_id'),
        }),
    )
    list_display = ['username', 'email', 'plan', 'is_staff']

admin.site.register(CustomUser, CustomUserAdmin)
