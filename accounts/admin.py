from django.contrib import admin
from .models import User


class UserAdmin(admin.ModelAdmin):
    list_display = ('email', 'username', 'is_active', 'date_joined')
    search_fields = ['email', 'username']
    list_filter = ('is_active',)
    list_editable = ('is_active',)


admin.site.register(User, UserAdmin)
