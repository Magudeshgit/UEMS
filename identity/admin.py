from django.contrib import admin
from django.contrib.auth.models import Permission
from .models import *
from .modeladmins import *
from django.contrib.contenttypes.models import ContentType

admin.AdminSite.site_header = "Unified Event Management System (UEMS)"
admin.AdminSite.site_title = admin.AdminSite.index_title = "Developer Administration"

admin.site.register(CustomUser)
admin.site.register(Department)
admin.site.register(YearOfStudy)
admin.site.register(StudentProfile)
admin.site.register(FacultyProfile)
admin.site.register(ExternalStudentProfile)
admin.site.register(BaseConfiguration, BaseConfigurationAdmin)
admin.site.register(Permission)
admin.site.register(AccessControl, AccessControlAdmin)
admin.site.register(UserInvitation)

admin.site.register(ContentType)