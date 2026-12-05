"""Company, branch, POS and branch-scope administration."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import (
    AuthorizationAudit, Branch, Company, PermissionGrant, PointOfSale, User, UserBranchAccess,
)
from backend.app.authorization import (
    PERMISSION_CODES, ROLE_BASE_PERMISSIONS, effective_permissions,
    grant_permission, require_permission, revoke_permission,
)
from backend.app.security import get_authenticated_user, get_current_user, issue_context_token

router = APIRouter(prefix="/api", tags=["organization"])


class BranchInput(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=160)


class PosInput(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)


class BranchAccessInput(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class PermissionGrantInput(BaseModel):
    permission_code: str = Field(min_length=3, max_length=100)
    reason: str = Field(min_length=3, max_length=500)


class PermissionRevokeInput(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


def _require_owner(user: User) -> None:
    if not user.active or user.role != "owner":
        raise HTTPException(status_code=403, detail="Operação restrita ao OWNER.")


def _audit(db: Session, actor: User, action: str, target_type: str, target_id: int, reason: str | None = None) -> None:
    db.add(AuthorizationAudit(
        company_id=actor.company_id,
        actor_user_id=actor.id,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        result="CHANGE",
        reason=reason,
        metadata_json=None,
        occurred_at=datetime.now(timezone.utc),
    ))


@router.get("/users")
def list_company_users(
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    require_permission(user, db, "user.read", target_type="users")
    users = db.scalars(select(User).where(
        User.company_id == user.company_id
    ).order_by(User.username))
    return [{
        "id": target.id,
        "username": target.username,
        "role": target.role,
        "active": target.active,
        "permissions_version": target.permissions_version,
    } for target in users]


@router.get("/permissions/catalog")
def permission_catalog(
    user: User = Depends(get_authenticated_user),
):
    _require_owner(user)
    return {
        "permissions": sorted(PERMISSION_CODES),
        "role_base_permissions": {
            role: sorted(codes) for role, codes in ROLE_BASE_PERMISSIONS.items()
        },
    }


@router.get("/users/{target_user_id}/permissions")
def get_user_permissions(
    target_user_id: int,
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    _require_owner(user)
    target = db.scalar(select(User).where(
        User.id == target_user_id,
        User.company_id == user.company_id,
    ))
    if target is None:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado nesta empresa.")
    grants = list(db.scalars(select(PermissionGrant).where(
        PermissionGrant.company_id == user.company_id,
        PermissionGrant.user_id == target.id,
        PermissionGrant.revoked_at.is_(None),
    ).order_by(PermissionGrant.permission_code)))
    return {
        "user_id": target.id,
        "username": target.username,
        "role": target.role,
        "permissions_version": target.permissions_version,
        "base_permissions": sorted(ROLE_BASE_PERMISSIONS.get(target.role, frozenset())),
        "grants": [{
            "permission_code": grant.permission_code,
            "reason": grant.reason,
            "granted_at": grant.created_at,
            "granted_by_user_id": grant.granted_by_user_id,
        } for grant in grants],
        "effective_permissions": sorted(effective_permissions(target, db)),
    }


@router.post("/users/{target_user_id}/permissions", status_code=201)
def create_user_permission_grant(
    target_user_id: int,
    payload: PermissionGrantInput,
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    _require_owner(user)
    target = db.scalar(select(User).where(
        User.id == target_user_id,
        User.company_id == user.company_id,
        User.active.is_(True),
    ))
    if target is None:
        raise HTTPException(status_code=404, detail="Funcionário ativo não encontrado nesta empresa.")
    grant = grant_permission(db, user, target, payload.permission_code, payload.reason)
    return {
        "id": grant.id,
        "user_id": target.id,
        "permission_code": grant.permission_code,
        "reason": grant.reason,
        "permissions_version": target.permissions_version,
    }


@router.delete("/users/{target_user_id}/permissions/{permission_code}")
def delete_user_permission_grant(
    target_user_id: int,
    permission_code: str,
    payload: PermissionRevokeInput,
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    _require_owner(user)
    target = db.scalar(select(User).where(
        User.id == target_user_id,
        User.company_id == user.company_id,
    ))
    if target is None:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado nesta empresa.")
    revoke_permission(db, user, target, permission_code, payload.reason)
    db.refresh(target)
    return {
        "status": "revoked",
        "user_id": target.id,
        "permission_code": permission_code,
        "permissions_version": target.permissions_version,
    }


@router.get("/branches")
def list_branches(user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    if user.role == "owner":
        branches = db.scalars(select(Branch).where(
            Branch.company_id == user.company_id, Branch.active.is_(True)
        ).order_by(Branch.code))
    else:
        branches = db.scalars(
            select(Branch).join(
                UserBranchAccess,
                (UserBranchAccess.company_id == Branch.company_id)
                & (UserBranchAccess.branch_id == Branch.id),
            ).where(
                Branch.company_id == user.company_id,
                Branch.active.is_(True),
                UserBranchAccess.user_id == user.id,
                UserBranchAccess.revoked_at.is_(None),
            ).order_by(Branch.code)
        )
    return [{"id": b.id, "code": b.code, "name": b.name, "active": b.active} for b in branches]


@router.post("/branches", status_code=201)
def create_branch(payload: BranchInput, user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    _require_owner(user)
    company = db.get(Company, user.company_id)
    if company is None:
        company = Company(id=user.company_id, display_name=user.company_id, active=True)
        db.add(company)
        db.flush()
    elif not company.active:
        raise HTTPException(status_code=409, detail="Empresa inativa.")
    branch = Branch(company_id=user.company_id, code=payload.code.strip(), name=payload.name.strip())
    if not branch.code or not branch.name:
        raise HTTPException(status_code=422, detail="Código e nome são obrigatórios.")
    db.add(branch)
    try:
        db.flush()
        _audit(db, user, "branch.create", "branch", branch.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Já existe uma filial com esse código.")
    db.refresh(branch)
    return {"id": branch.id, "code": branch.code, "name": branch.name, "active": branch.active}


@router.get("/branches/{branch_id}/pos")
def list_pos(branch_id: int, user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    branch = db.scalar(select(Branch).where(
        Branch.id == branch_id, Branch.company_id == user.company_id, Branch.active.is_(True)
    ))
    if branch is None:
        raise HTTPException(status_code=404, detail="Filial não encontrada.")
    if user.role != "owner":
        access = db.scalar(select(UserBranchAccess.id).where(
            UserBranchAccess.company_id == user.company_id,
            UserBranchAccess.user_id == user.id,
            UserBranchAccess.branch_id == branch.id,
            UserBranchAccess.revoked_at.is_(None),
        ))
        if access is None:
            raise HTTPException(status_code=403, detail="Filial fora do escopo do usuário.")
    points = db.scalars(select(PointOfSale).where(
        PointOfSale.company_id == user.company_id,
        PointOfSale.branch_id == branch.id,
        PointOfSale.active.is_(True),
    ).order_by(PointOfSale.code))
    return [{"id": p.id, "branch_id": p.branch_id, "code": p.code, "name": p.name, "active": p.active} for p in points]


@router.post("/branches/{branch_id}/pos", status_code=201)
def create_pos(branch_id: int, payload: PosInput, user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    _require_owner(user)
    branch = db.scalar(select(Branch).where(
        Branch.id == branch_id, Branch.company_id == user.company_id, Branch.active.is_(True)
    ))
    if branch is None:
        raise HTTPException(status_code=404, detail="Filial não encontrada.")
    point = PointOfSale(
        company_id=user.company_id, branch_id=branch.id,
        code=payload.code.strip(), name=payload.name.strip(),
    )
    if not point.code or not point.name:
        raise HTTPException(status_code=422, detail="Código e nome são obrigatórios.")
    db.add(point)
    try:
        db.flush()
        _audit(db, user, "pos.create", "pos", point.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Já existe um PDV com esse código nesta filial.")
    db.refresh(point)
    return {"id": point.id, "branch_id": point.branch_id, "code": point.code, "name": point.name, "active": point.active}


@router.post("/branches/{branch_id}/users/{target_user_id}/access", status_code=201)
def grant_branch_access(
    branch_id: int,
    target_user_id: int,
    payload: BranchAccessInput,
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    _require_owner(user)
    target = db.scalar(select(User).where(
        User.id == target_user_id, User.company_id == user.company_id, User.active.is_(True)
    ))
    branch = db.scalar(select(Branch).where(
        Branch.id == branch_id, Branch.company_id == user.company_id, Branch.active.is_(True)
    ))
    if target is None or branch is None:
        raise HTTPException(status_code=404, detail="Usuário ou filial não encontrado nesta empresa.")
    if target.role == "owner":
        raise HTTPException(status_code=409, detail="OWNER já possui acesso a todas as filiais da empresa.")
    existing = db.scalar(select(UserBranchAccess).where(
        UserBranchAccess.company_id == user.company_id,
        UserBranchAccess.user_id == target.id,
        UserBranchAccess.branch_id == branch.id,
        UserBranchAccess.revoked_at.is_(None),
    ))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Usuário já possui acesso ativo a esta filial.")
    access = UserBranchAccess(
        company_id=user.company_id, user_id=target.id, branch_id=branch.id,
        granted_by_user_id=user.id, reason=payload.reason.strip(),
        created_at=datetime.now(timezone.utc),
    )
    db.add(access)
    target.permissions_version += 1
    try:
        db.flush()
        _audit(db, user, "branch.access.grant", "user", target.id, payload.reason.strip())
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao conceder acesso à filial.")
    db.refresh(access)
    return {"id": access.id, "user_id": target.id, "branch_id": branch.id, "created_at": access.created_at}


@router.delete("/branches/{branch_id}/users/{target_user_id}/access")
def revoke_branch_access(
    branch_id: int,
    target_user_id: int,
    payload: BranchAccessInput,
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    _require_owner(user)
    target = db.scalar(select(User).where(
        User.id == target_user_id, User.company_id == user.company_id
    ))
    if target is None or target.role == "owner":
        raise HTTPException(status_code=404, detail="Vínculo não encontrado.")
    access = db.scalar(select(UserBranchAccess).where(
        UserBranchAccess.company_id == user.company_id,
        UserBranchAccess.user_id == target.id,
        UserBranchAccess.branch_id == branch_id,
        UserBranchAccess.revoked_at.is_(None),
    ))
    if access is None:
        raise HTTPException(status_code=404, detail="Vínculo ativo não encontrado.")
    access.revoked_at = datetime.now(timezone.utc)
    access.revoked_by_user_id = user.id
    target.permissions_version += 1
    _audit(db, user, "branch.access.revoke", "user", target.id, payload.reason.strip())
    db.commit()
    return {"status": "revoked", "user_id": target.id, "branch_id": branch_id}


class ContextSelection(BaseModel):
    branch_id: int = Field(gt=0)
    pos_id: int = Field(gt=0)


def _branch_access(db: Session, user: User, branch_id: int) -> Branch:
    branch = db.scalar(select(Branch).where(
        Branch.id == branch_id,
        Branch.company_id == user.company_id,
        Branch.active.is_(True),
    ))
    if branch is None:
        raise HTTPException(status_code=404, detail="Filial não encontrada ou inativa.")
    if user.role != "owner":
        access = db.scalar(select(UserBranchAccess.id).where(
            UserBranchAccess.company_id == user.company_id,
            UserBranchAccess.user_id == user.id,
            UserBranchAccess.branch_id == branch.id,
            UserBranchAccess.revoked_at.is_(None),
        ))
        if access is None:
            raise HTTPException(status_code=403, detail="Filial fora do escopo do usuário.")
    return branch


@router.get("/auth/contexts")
def list_operational_contexts(
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    if user.role == "owner":
        branches = list(db.scalars(select(Branch).where(
            Branch.company_id == user.company_id,
            Branch.active.is_(True),
        ).order_by(Branch.code)))
    else:
        branches = list(db.scalars(
            select(Branch).join(
                UserBranchAccess,
                (UserBranchAccess.company_id == Branch.company_id)
                & (UserBranchAccess.branch_id == Branch.id),
            ).where(
                Branch.company_id == user.company_id,
                Branch.active.is_(True),
                UserBranchAccess.user_id == user.id,
                UserBranchAccess.revoked_at.is_(None),
            ).order_by(Branch.code)
        ))
    result = []
    for branch in branches:
        points = list(db.scalars(select(PointOfSale).where(
            PointOfSale.company_id == user.company_id,
            PointOfSale.branch_id == branch.id,
            PointOfSale.active.is_(True),
        ).order_by(PointOfSale.code)))
        result.append({
            "branch": {"id": branch.id, "code": branch.code, "name": branch.name},
            "points_of_sale": [
                {"id": point.id, "code": point.code, "name": point.name}
                for point in points
            ],
        })
    return {"company_id": user.company_id, "contexts": result}


def _select_operational_context(
    payload: ContextSelection, user: User, db: Session,
):
    trace_context = user.role == "owner"
    if trace_context:
        print("[AUTH-CONTEXT] selection:branch:start", flush=True)
    branch = _branch_access(db, user, payload.branch_id)
    if trace_context:
        print("[AUTH-CONTEXT] selection:branch:complete", flush=True)
    if trace_context:
        print("[AUTH-CONTEXT] selection:pos:start", flush=True)
    pos = db.scalar(select(PointOfSale).where(
        PointOfSale.id == payload.pos_id,
        PointOfSale.company_id == user.company_id,
        PointOfSale.branch_id == branch.id,
        PointOfSale.active.is_(True),
    ))
    if trace_context:
        print("[AUTH-CONTEXT] selection:pos:complete", flush=True)
    if pos is None:
        raise HTTPException(status_code=404, detail="PDV não encontrado nesta filial ou está inativo.")
    if trace_context:
        print("[AUTH-CONTEXT] selection:token:start", flush=True)
    token = issue_context_token(user, branch, pos, db)
    if trace_context:
        print("[AUTH-CONTEXT] selection:token:complete", flush=True)
        print("[AUTH-CONTEXT] selection:commit:start", flush=True)
    db.commit()
    if trace_context:
        print("[AUTH-CONTEXT] selection:commit:complete", flush=True)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": 900,
        "context": {
            "company_id": user.company_id,
            "branch_id": branch.id,
            "branch_name": branch.name,
            "pos_id": pos.id,
            "pos_name": pos.name,
        },
    }


@router.post("/auth/context")
def select_operational_context(
    payload: ContextSelection,
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    return _select_operational_context(payload, user, db)


@router.post("/auth/context/refresh")
def refresh_operational_context(
    payload: ContextSelection,
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    return _select_operational_context(payload, user, db)
