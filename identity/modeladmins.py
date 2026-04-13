from django.contrib import admin

class BaseConfigurationAdmin(admin.ModelAdmin):
    list_display = ['configuration_name', 'timestamp', 'active']
    ordering = ['-timestamp', '-active']

class AccessControlAdmin(admin.ModelAdmin):
    list_display = ['user', 'event', 'content_type__model', 'code_name', 'granted_by']