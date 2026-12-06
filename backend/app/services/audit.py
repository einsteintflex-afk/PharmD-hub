from fastapi import Request
from sqlalchemy.orm import Session
from ..models import AuditLog


def client_ip(request: Request | None) -> str | None:
    from ..config import get_settings
    if request is None:
        return None
    if get_settings().trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
    return request.client.host if request.client else None


def audit(db: Session, actor_id, action, entity=None, entity_id=None, meta=None, request: Request | None = None):
    db.add(AuditLog(actor_id=actor_id, action=action, entity=entity,
                    entity_id=str(entity_id) if entity_id else None, meta=meta, ip=client_ip(request)))
