from django import template
register = template.Library()

@register.filter
def is_event_creator(request, event_id):
    return request.permission_service._is_event_creator(event_id)

@register.filter
def can_create_events(request):
    return request.permission_service.can_create_events()

@register.filter
def can_edit_event(request, event_id):
    return request.permission_service.can_update_event(event_id)

@register.filter
def can_delete_event(request, event_id):
    return request.permission_service.can_delete_event(event_id)

@register.filter
def can_create_track(request, event_id):
    return request.permission_service.can_create_track(event_id)

@register.filter
def can_update_track(request, track_id):
    return request.permission_service.can_update_track(track_id) 

@register.filter
def can_delete_track(request, track_id): 
    return request.permission_service.can_delete_track(track_id) 

@register.filter
def can_create_round(request, track_id):
    return request.permission_service.can_create_round(track_id)

@register.filter
def can_update_round(request, round_id):
    return request.permission_service.can_update_round(round_id)

@register.filter
def can_delete_round(request, round_id):
    return request.permission_service.can_delete_round(round_id)


# Module Permissions

@register.simple_tag
def can_create_module(request, module_name, event_id):
    return request.permission_service.can_create_module(module_name, event_id)

@register.filter
def can_read_module(request, module_name, event_id):  
    return request.permission_service.can_read_module(module_name, event_id)

@register.simple_tag
def can_read_module_access(request, module_name, round_id):
    return request.permission_service.can_read_module(module_name, round_id)

@register.simple_tag
def can_update_module(request, module_name, round_id):
    return request.permission_service.can_update_module(module_name, round_id)

@register.simple_tag
def can_delete_module(request, module_name, round_id): 
    return request.permission_service.can_delete_module(module_name, round_id)

# ES Module Permissions
@register.simple_tag
def can_create_es_module(request, module_name, event_id):
    return request.permission_service.can_create_es_module(module_name, event_id)

@register.filter
def can_read_es_module(request, module_name, event_id):  
    return request.permission_service.can_read_es_module(module_name, event_id)

@register.simple_tag
def can_update_es_module(request, module_name, round_id):
    return request.permission_service.can_update_es_module(module_name, round_id)

@register.simple_tag
def can_delete_es_module(request, module_name, round_id): 
    return request.permission_service.can_delete_es_module(module_name, round_id)
