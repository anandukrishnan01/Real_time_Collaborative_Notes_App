from django.contrib import admin
from .models import Note, NoteVersion
from django.utils.translation import gettext_lazy as _


class NoteVersionInline(admin.TabularInline):
    model = NoteVersion
    extra = 0
    readonly_fields = ("version_number", "created_at", "updated_at")
    fields = ("version_number", "title", "content", "created_at", "updated_at")
    ordering = ("-version_number",)


@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "owner", "current_version", "updated_at", "created_at")
    list_filter = ("owner", "updated_at", "created_at")
    search_fields = ("title", "content", "owner__username", "collaborators__username")
    readonly_fields = ("current_version", "created_at", "updated_at")
    inlines = [NoteVersionInline]
    filter_horizontal = ("collaborators",)
    date_hierarchy = "updated_at"
    ordering = ("-updated_at", "title")

    fieldsets = (
        (None, {"fields": ("title", "content")}),
        (_("Ownership"), {"fields": ("owner", "collaborators")}),
        (_("Version Info"), {"fields": ("current_version",)}),
        (_("Timestamps"), {"fields": ("created_at", "updated_at")}),
    )


@admin.register(NoteVersion)
class NoteVersionAdmin(admin.ModelAdmin):
    list_display = ("note", "version_number", "title", "created_at")
    list_filter = ("note", "created_at")
    search_fields = ("note__title", "title", "content")
    ordering = ("-version_number",)
    readonly_fields = ("note", "version_number", "created_at", "updated_at")

    fieldsets = (
        (None, {"fields": ("note", "version_number", "title", "content")}),
        (_("Timestamps"), {"fields": ("created_at", "updated_at")}),
    )
