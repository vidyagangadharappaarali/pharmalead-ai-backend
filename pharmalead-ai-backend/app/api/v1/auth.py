from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.models.user import User, UserRole
from app.repositories.audit_repo import record_audit_log
from app.schemas.auth import TokenResponse, UserLoginRequest, UserRegisterRequest, UserResponse
from app.security.jwt import create_access_token
from app.security.password import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    # Restrict self-registration of privileged Admin role unless zero users exist in database
    user_count = db.query(User).count()
    assigned_role = payload.role
    if user_count == 0:
        assigned_role = UserRole.ADMIN
    elif assigned_role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts must be provisioned by an existing administrator.",
        )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=assigned_role,
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db,
        actor_user_id=user.id,
        action="user_registered",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        details={"role": user.role.value},
    )
    db.commit()
    db.refresh(user)

    settings = get_settings()
    token = create_access_token(subject=user.email, role=user.role.value, user_id=user.id)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
def login_user(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        record_audit_log(
            db,
            actor_user_id=user.id if user else None,
            action="user_login_failed",
            resource_type="auth",
            ip_address=request.client.host if request.client else None,
            status="failure",
            details={"email": payload.email.lower()},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    record_audit_log(
        db,
        actor_user_id=user.id,
        action="user_login",
        resource_type="auth",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    settings = get_settings()
    token = create_access_token(subject=user.email, role=user.role.value, user_id=user.id)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
