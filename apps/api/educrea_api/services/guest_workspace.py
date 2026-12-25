"""Anonymous sessions reuse the ordinary project APIs and ownership checks.

Cleaning up abandoned visitors (it only counts them unless --apply is given):
    python -m educrea_api.services.guest_workspace --grace-days 30 [--apply]
"""
import argparse
import secrets
from datetime import timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select, update

from ..config import get_settings
from ..models import User, SessionToken, Project, AiProposal, AiUsage, AiBudget, CapabilityCall
from ..models.entities import utcnow
from ..security import COOKIE_NAME, digest


def browser_guest(db, request: Request, *, csrf=False):
    token = request.cookies.get(COOKIE_NAME)
    session = db.get(SessionToken, digest(token)) if token else None
    if session is None:
        return None
    expires = session.expires_at.replace(tzinfo=timezone.utc) if session.expires_at.tzinfo is None else session.expires_at
    if expires <= utcnow() or not session.user.is_guest:
        return None
    if csrf:
        import hmac
        if not hmac.compare_digest(session.csrf_hash, digest(request.headers.get('X-CSRF-Token', ''))):
            raise HTTPException(403, 'CSRF no válido')
    return session.user


def create(db):
    identifier = uuid4()
    user = User(id=identifier, email=f'{identifier.hex}@guest.invalid', is_guest=True,
                password_hash='!guest-disabled-' + secrets.token_urlsafe(32))
    db.add(user)
    db.commit()
    return user


def adopt(db, guest_id, target):
    """Move the current browser's anonymous work, never credentials or institutional permissions.

    Caller gets guest_id only from a validated cookie or the bound SSO flow, not from client input.
    Caller owns the transaction; authenticating the destination account precedes adoption.
    """
    if guest_id is None or guest_id == target.id:
        return
    guest = db.get(User, guest_id)
    if guest is None or not guest.is_guest or target.is_guest:
        return
    from ..routers.projects import unique_slug
    for project in db.scalars(select(Project).where(Project.owner_id == guest.id).with_for_update()):
        project.slug = unique_slug(db, target.id, project.title)
        project.owner_id = target.id
        db.flush()
    for model in (AiProposal, AiUsage, CapabilityCall):
        db.execute(update(model).where(model.user_id == guest.id).values(user_id=target.id))
    # Preserve both histories; do not automatically increase the existing account's paid budget.
    guest_budget = db.get(AiBudget, guest.id)
    if guest_budget and db.get(AiBudget, target.id) is None:
        db.add(AiBudget(user_id=target.id, monthly_limit_microusd=guest_budget.monthly_limit_microusd))
    db.execute(delete(SessionToken).where(SessionToken.user_id == guest.id))


def check_project_limit(db, user):
    limit = get_settings().guest_max_projects
    if not user.is_guest or not limit:
        return
    if db.scalar(select(func.count(Project.id)).where(Project.owner_id == user.id)) >= limit:
        raise HTTPException(409, f"Sin cuenta puedes tener hasta {limit} proyectos. "
                                 "Entra con tu cuenta o elimina alguno para crear más.")


def abandoned(grace_days):
    """Visitors nobody can open again: the session cookie is their only key, and it expired more than grace_days ago.

    A visitor without any session (closed by hand) counts from the last change in their projects."""
    limit = utcnow() - timedelta(days=grace_days)
    alive = select(SessionToken.user_id).where(SessionToken.expires_at >= limit)
    working = select(Project.owner_id).where(Project.updated_at >= limit)
    return select(User.id).where(User.is_guest.is_(True), User.created_at < limit,
                                 User.id.not_in(alive), User.id.not_in(working))


def clean(db, grace_days, *, apply=False):
    """Counts what is abandoned and, only with apply, deletes it (projects, files and media go in cascade)."""
    if grace_days < 1:
        raise ValueError("grace_days must be at least 1")
    guests = abandoned(grace_days)
    result = {"guests": db.scalar(select(func.count()).select_from(guests.subquery())),
              "projects": db.scalar(select(func.count(Project.id)).where(Project.owner_id.in_(guests))),
              "expired_sessions": db.scalar(select(func.count()).select_from(SessionToken).where(
                  SessionToken.expires_at < utcnow() - timedelta(days=grace_days))),
              "applied": apply}
    if apply:
        db.execute(delete(User).where(User.id.in_(guests)).execution_options(synchronize_session=False))
        db.execute(delete(SessionToken).where(SessionToken.expires_at < utcnow() - timedelta(days=grace_days))
                   .execution_options(synchronize_session=False))
        db.commit()
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Delete visitors whose session expired long ago")
    parser.add_argument("--grace-days", type=int, required=True, help="days since the session expired")
    parser.add_argument("--apply", action="store_true", help="delete; without it, only count")
    options = parser.parse_args(argv)
    if options.grace_days < 1:
        parser.error("--grace-days must be at least 1")
    from ..db import SessionLocal
    with SessionLocal() as db:
        print(clean(db, options.grace_days, apply=options.apply))


if __name__ == "__main__":
    main()
