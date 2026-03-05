from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User
# Register your models here.
@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("email", "username", "is_staff", "subscription_tier")

    fieldsets = UserAdmin.fieldsets + (
        ("MetaGo Info", {"fields": ("subscription_tier", "is_verified")}),
    )