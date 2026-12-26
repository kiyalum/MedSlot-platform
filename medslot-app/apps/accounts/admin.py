from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = (
        "id",
        "username",
        "email",
        "role",
        "is_staff",
        "is_active",
        "date_joined",
    )
    list_filter = (
        "role",
        "is_staff",
        "is_active",
        "is_superuser",
        "date_joined",
    )
    search_fields = ("username", "email", "first_name", "last_name")
    ordering = ("-date_joined",)
    list_per_page = 50
    actions = (
        "set_role_patient",
        "set_role_doctor",
        "set_role_lab_admin",
    )

    fieldsets = BaseUserAdmin.fieldsets + (
        ("Platform role", {"fields": ("role",)}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Platform role", {"fields": ("role",)}),
    )

    @admin.action(description="Set selected users role to Patient")
    def set_role_patient(self, request, queryset):
        updated = queryset.update(role=User.Role.PATIENT)
        self.message_user(request, f"Users updated: {updated}")

    @admin.action(description="Set selected users role to Doctor")
    def set_role_doctor(self, request, queryset):
        updated = queryset.update(role=User.Role.DOCTOR)
        self.message_user(request, f"Users updated: {updated}")

    @admin.action(description="Set selected users role to Lab Admin")
    def set_role_lab_admin(self, request, queryset):
        updated = queryset.update(role=User.Role.LAB_ADMIN)
        self.message_user(request, f"Users updated: {updated}")
