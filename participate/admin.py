from django.contrib import admin
from .models import *

admin.site.register(MemberMap)
admin.site.register(Team)
admin.site.register(RoundFileSubmission)
admin.site.register(Registration)
admin.site.register(SupportFileAcknowledgement)
admin.site.register(AttendanceLog)