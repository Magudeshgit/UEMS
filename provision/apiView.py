from django.http.response import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from .fileHelper import get_presignedurl
from django.views.decorators.csrf import csrf_protect, csrf_exempt
import json
from identity.models import CustomUser
from django.db.models.functions import StrIndex
from django.db.models import Value
from django.core import serializers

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