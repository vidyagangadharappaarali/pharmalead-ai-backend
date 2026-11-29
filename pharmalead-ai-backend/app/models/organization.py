import enum
from typing import Optional

from sqlalchemy import Boolean, Enum, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class OrganizationType(str, enum.Enum):
    HOSPITAL = "hospital"
    ONCOLOGY_CENTER = "oncology_center"
    CLINIC = "clinic"
    DISTRIBUTOR = "distributor"
    PHARMACY_CHAIN = "pharmacy_chain"
    DIAGNOSTIC_LAB = "diagnostic_lab"
    RESEARCH_INSTITUTE = "research_institute"
    OTHER = "other"


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    organization_type: Mapped[OrganizationType] = mapped_column(
        Enum(OrganizationType, name="org_type_enum"),
        default=OrganizationType.OTHER,
        nullable=False,
        index=True,
    )
    city: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    country: Mapped[str] = mapped_column(String(80), default="India", nullable=False)
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    bed_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_existing_customer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    license_number: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    leads: Mapped[list["Lead"]] = relationship("Lead", back_populates="organization")

    __table_args__ = (Index("ix_orgs_norm_city", "normalized_name", "city"),)
