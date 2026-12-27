from audit.services import record


def record_access_change(actor, event, delegate, action, *, grant_count=0):
    return record(actor, action, event, event=event, data={
        "delegate_id": getattr(delegate, "pk", None),
        "grant_count": int(grant_count),
    })

