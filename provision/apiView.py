from django.http.response import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from .fileHelper import get_presignedurl
from django.views.decorators.csrf import csrf_protect, csrf_exempt
import json
from identity.models import CustomUser
from django.db.models.functions import StrIndex
from django.db.models import Value
from django.core import serializers
from .models import EvaluationTemplate, EvaluationCriteria, Event
@csrf_protect
def presigned_url(request):
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)
    response = {}
    type = request.POST.get("type")
    
    for i in json.loads(request.POST.get("filenameArray")):
        response[i] = get_presignedurl(i, type)

    return JsonResponse(response)

@csrf_exempt
def user_autofill(request):
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)
    query = json.loads(request.body).get("query")
    related_results = CustomUser.objects.filter(email__icontains = query).values("email", "first_name","last_name", "id").annotate(si=StrIndex('email', Value(query))).filter(si__gt=0).order_by('si')[:10]
    
    print(related_results)
    return JsonResponse(list(related_results), safe=False)

@csrf_protect
def create_evaluation_template_api(request):
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)
    
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Unauthorized"}, status=401)

    try:
        data = json.loads(request.body)
        template_name = data.get("template_name")
        event_id = data.get("event_id")
        criteria_data = data.get("criteria_data", [])
        print(event_id, criteria_data, template_name)
        if not template_name or not event_id:
            return JsonResponse({"error": "Missing required fields"}, status=400)

        event = Event.objects.get(id=event_id)

        # Create the template
        template = EvaluationTemplate.objects.create(
            event=event,
            template_name=template_name,
            creator=request.user
        )

        # Bulk create evaluation criteria
        if criteria_data:
            new_criteria = [
                EvaluationCriteria(
                    criteria_title=c.get("title", ""),
                    max_score=int(c.get("max_score", 10)),
                    weightage=float(c.get("weightage", 1.0)),
                    creator=request.user
                )
                for c in criteria_data
            ]
            created_criteria = EvaluationCriteria.objects.bulk_create(new_criteria)
            template.criteria.set(created_criteria)

        return JsonResponse({
            "status": "success",
            "id": template.id,
            "name": template.template_name,
            "criteria_count": template.criteria.count()
        })

    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)