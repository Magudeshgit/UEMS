from django import template
register = template.Library()

@register.filter
def array_contains(arr, prefix):
    """Return True if any string in arr starts with prefix."""
    if not arr: return False
    return any(isinstance(x, str) and x.startswith(prefix) for x in arr)

@register.filter
def dict_key(d, key):
    """Look up d[key]; works with integer keys (e.g. track.id, round.id)."""
    if not isinstance(d, dict): return None
    # Try direct key first, then integer coercion
    if key in d:
        return d[key]
    try:
        return d.get(int(key))
    except (TypeError, ValueError):
        return None

@register.filter
def has_code(code_list, code_name):
    """Return True if code_name is present in code_list."""
    if not code_list: return False
    return code_name in code_list