"""Central permission catalogue and grant management for SERMAX AUTOGESTAO."""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import AuthorizationAudit, PermissionGrant, User


PERMISSION_CODES = frozenset({
    "branch.read", "branch.manage", "pos.read", "pos.manage",
    "user.read", "user.manage", "user.scope.manage", "role.assign",
    "discount.limit.manage",
    "product.read", "product.create", "product.update", "product.price.update", "product.import",
    "inventory.read", "inventory.adjust", "inventory.movement.read",
    "supplier.manage", "purchase.read", "purchase.create", "purchase.update",
    "purchase.receive", "purchase.receive.override", "purchase.receive.reverse",
    "sale.create", "sale.read", "sale.discount.within_limit", "sale.discount.override",
    "cash.open", "cash.movement.create", "cash.read.own_pos", "cash.close.own",
    "cash.close.others", "cash.adjust",
    "payable.read", "payable.create", "payable.pay", "payable.cancel",
    "payable.allocate", "payable.allocate.paid",
    "manual_sale.form.create", "manual_sale.enter", "manual_sale.reconcile",
    "branch_transfer.create", "branch_transfer.confirm", "branch_transfer.cancel",
    "report.branch.read", "report.company.read",
})

OWNER_PERMISSIONS = PERMISSION_CODES

ADMIN_BASE_PERMISSIONS = frozenset({
    "branch.read", "pos.read", "user.read",
    "product.read", "product.create", "product.update",
    "inventory.read", "inventory.movement.read",
    "supplier.manage", "purchase.read", "purchase.create", "purchase.update",
    "purchase.receive",
    "sale.create", "sale.read", "sale.discount.within_limit",
    "cash.open", "cash.movement.create", "cash.read.own_pos", "cash.close.own", "cash.close.others",
    "payable.read", "payable.create",
    "manual_sale.form.create",
    "branch_transfer.create",
    "report.branch.read",
})

OPERATOR_BASE_PERMISSIONS = frozenset({
    "product.read", "inventory.read", "inventory.movement.read",
    "sale.create", "sale.read", "sale.discount.within_limit",
    "cash.open", "cash.movement.create", "cash.read.own_pos", "cash.close.own",
})

ROLE_BASE_PERMISSIONS = {
    "owner": OWNER_PERMISSIONS,
    "admin": ADMIN_BASE_PERMISSIONS,
    "operator": OPERATOR_BASE_PERMISSIONS,
}


def permission_exists(permission_code: str) -> bool:
    return permission_code in PERMISSION_CODES


def effective_permissions(user: User, db: Session) -> frozenset[str]:
    """Return current permissions for one active user, without crossing tenants."""
    if not user.active or user.role not in ROLE_BASE_PERMISSIONS:
        return frozenset()
    base = set(ROLE_BASE_PERMISSIONS[user.role])
    if user.role == "owner":
        return frozenset(base)
    grants = db.scalars(
        select(PermissionGrant.permission_code).where(
            PermissionGrant.company_id == user.company_id,
            PermissionGrant.user_id == user.id,
            PermissionGrant.revoked_at.is_(None),
        )
    )
    base.update(code for code in grants if code in PERMISSION_CODES)
    return frozenset(base)


def has_permission(user: User, db: Session, permission_code: str) -> bool:
    if not permission_exists(permission_code):
        return False
    return permission_code in effective_permissions(user, db)


def _audit(
    db: Session,
    actor: User,
    action: str,
    target_type: str,
    target_id: str,
    result: str,
    reason: str | None = None,
    metadata: dict | None = None,
) -> None:
    db.add(AuthorizationAudit(
        company_id=actor.company_id,
        actor_user_id=actor.id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        result=result,
        reason=reason,
        metadata_json=metadata,
        occurred_at=datetime.now(timezone.utc),
    ))


def require_permission(
    user: User,
    db: Session,
    permission_code: str,
    *,
    target_type: str = "operation",
    target_id: str = "unspecified",
) -> None:
    if has_permission(user, db, permission_code):
        return
    _audit(
        db, user, "permission.check", target_type, target_id, "DENY",
        reason="Permissão ausente ou código desconhecido.",
        metadata={"permission_code": permission_code},
    )
    db.commit()
    raise HTTPException(status_code=403, detail="Permissão insuficiente.")


def grant_permission(
    db: Session,
    actor: User,
    target: User,
    permission_code: str,
    reason: str,
) -> PermissionGrant:
    if actor.company_id != target.company_id:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado nesta empresa.")
    if not actor.active or actor.role != "owner":
        raise HTTPException(status_code=403, detail="Somente OWNER pode conceder permissões nesta etapa.")
    if target.role == "owner":
        raise HTTPException(status_code=409, detail="Permissões adicionais não se aplicam ao OWNER.")
    if not permission_exists(permission_code):
        raise HTTPException(status_code=422, detail="Código de permissão desconhecido.")
    if not reason or not reason.strip():
        raise HTTPException(status_code=422, detail="Justificativa obrigatória.")
    if has_permission(target, db, permission_code):
        raise HTTPException(status_code=409, detail="Usuário já possui esta permissão.")
    grant = PermissionGrant(
        company_id=actor.company_id,
        user_id=target.id,
        permission_code=permission_code,
        granted_by_user_id=actor.id,
        reason=reason.strip(),
        created_at=datetime.now(timezone.utc),
    )
    db.add(grant)
    target.permissions_version += 1
    _audit(db, actor, "permission.grant", "user", str(target.id), "CHANGE",
           reason.strip(), {"permission_code": permission_code})
    db.commit()
    db.refresh(grant)
    return grant


def revoke_permission(
    db: Session,
    actor: User,
    target: User,
    permission_code: str,
    reason: str,
) -> None:
    if actor.company_id != target.company_id:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado nesta empresa.")
    if not actor.active or actor.role != "owner":
        raise HTTPException(status_code=403, detail="Somente OWNER pode revogar permissões nesta etapa.")
    if target.role == "owner":
        raise HTTPException(status_code=409, detail="O conjunto do OWNER não pode ser revogado por concessão.")
    if not reason or not reason.strip():
        raise HTTPException(status_code=422, detail="Justificativa obrigatória.")
    grant = db.scalar(select(PermissionGrant).where(
        PermissionGrant.company_id == actor.company_id,
        PermissionGrant.user_id == target.id,
        PermissionGrant.permission_code == permission_code,
        PermissionGrant.revoked_at.is_(None),
    ))
    if grant is None:
        raise HTTPException(status_code=404, detail="Concessão ativa não encontrada.")
    now = datetime.now(timezone.utc)
    grant.revoked_at = now
    grant.revoked_by_user_id = actor.id
    target.permissions_version += 1
    _audit(db, actor, "permission.revoke", "user", str(target.id), "CHANGE",
           reason.strip(), {"permission_code": permission_code})
    db.commit()
