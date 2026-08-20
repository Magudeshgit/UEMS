from django import template
import json
register = template.Library()

@register.filter
def json_to_py(json_obj):
    """Convert a JSON object to a Python dictionary."""
    return json.loads(json_obj)
