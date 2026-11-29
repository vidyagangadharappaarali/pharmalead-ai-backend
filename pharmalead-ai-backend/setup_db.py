"""Create local development database tables. Run from backend/: python setup_db.py"""
from app.database.base import Base
from app.database.session import engine
# Import every model so SQLAlchemy registers all mapped tables.
from app.models import *  # noqa: F401,F403

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    print("PharmaLead database tables are ready.")
