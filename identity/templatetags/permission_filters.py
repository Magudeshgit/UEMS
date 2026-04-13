from django import template
register = template.Library()

@register.filter
def is_event_creator(request, event_id):
    return request.permission_service._is_event_creator(event_id)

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