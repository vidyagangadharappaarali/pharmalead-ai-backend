import os
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("JWT_SECRET_KEY", "test-ephemeral-secret-key-for-pytest-only-32chars")

from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.territory import Territory
from app.models.user import User, UserRole
from app.security.password import hash_password


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_users_and_territories(db_session: Session) -> dict:
    blr = Territory(code="BLR-SOUTH", name="Bengaluru Metro", city="Bengaluru", state="Karnataka", region="South")
    bom = Territory(code="MUM-WEST", name="Mumbai West", city="Mumbai", state="Maharashtra", region="West")
    db_session.add_all([blr, bom])

    admin = User(email="admin@pharmalead.test", full_name="Platform Admin", hashed_password=hash_password("Pass1234!"), role=UserRole.ADMIN)
    manager = User(email="manager@pharmalead.test", full_name="Sales Manager", hashed_password=hash_password("Pass1234!"), role=UserRole.SALES_MANAGER)
    rep_user = User(email="rep.blr@pharmalead.test", full_name="Dr. Ananya Rao", hashed_password=hash_password("Pass1234!"), role=UserRole.SALES_REP)
    analyst = User(email="analyst@pharmalead.test", full_name="Commercial Analyst", hashed_password=hash_password("Pass1234!"), role=UserRole.ANALYST)
    db_session.add_all([admin, manager, rep_user, analyst])
    db_session.commit()

    return {"blr": blr, "bom": bom, "admin": admin, "manager": manager, "rep_user": rep_user, "analyst": analyst}
