from typing import Optional

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class SalesRepresentative(TimestampMixin, Base):
    __tablename__ = "sales_representatives"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    territory_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("territories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    employee_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    max_active_leads: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    current_active_leads: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    historical_conversion_rate: Mapped[float] = mapped_column(Float, default=0.25, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="sales_representative")
    territory: Mapped[Optional["Territory"]] = relationship(
        "Territory", back_populates="representatives"
    )
    expertise_areas: Mapped[list["RepresentativeExpertise"]] = relationship(
        "RepresentativeExpertise", back_populates="representative", cascade="all, delete-orphan"
    )
    assignments: Mapped[list["Assignment"]] = relationship(
        "Assignment", back_populates="representative"
    )

    __table_args__ = (
        Index("ix_sales_reps_territory_available", "territory_id", "is_available"),
    )


class RepresentativeExpertise(TimestampMixin, Base):
    __tablename__ = "representative_expertise"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    representative_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("sales_representatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    therapeutic_area: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    product_line: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    customer_segment: Mapped[str] = mapped_column(String(120), nullable=False)
    proficiency_score: Mapped[float] = mapped_column(Float, default=0.8, nullable=False)
    years_experience: Mapped[int] = mapped_column(Integer, default=2, nullable=False)

    representative: Mapped["SalesRepresentative"] = relationship(
        "SalesRepresentative", back_populates="expertise_areas"
    )
