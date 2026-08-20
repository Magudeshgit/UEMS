from django.contrib import admin
from .models import *

admin.site.register(Event)
admin.site.register(EventTrack)
admin.site.register(EventRound)
admin.site.register(RegistrationConfiguration)
admin.site.register(JuryPanelConfiguration)
admin.site.register(EvaluationCriteria)
admin.site.register(EvaluationTemplate)
admin.site.register(FileSubmissionManager)
admin.site.register(FileSubmissionConfiguration)
admin.site.register(File)
admin.site.register(SupportFileEventConfiguration)
admin.site.register(SupportFile)
admin.site.register(Cohort)
admin.site.register(TeamConfiguration)
admin.site.register(RegistrationScopeMap)