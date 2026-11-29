import enum
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, utcnow


class LeadStatus(str, enum.Enum):
    NEW = "new"
    ENRICHED = "enriched"
    QUALIFIED = "qualified"
    ASSIGNED = "assigned"
    CONTACTED = "contacted"
    OPPORTUNITY = "opportunity"
    CONVERTED = "converted"
    LOST = "lost"


class LeadChannel(str, enum.Enum):
    MANUAL = "manual"
    CSV_IMPORT = "csv_import"
    WEBSITE_FORM = "website_form"
    EVENT_REGISTRATION = "event_registration"
    DISTRIBUTOR_REGISTRATION = "distributor_registration"
    BUSINESS_CARD = "business_card"
    DOCUMENT_UPLOAD = "document_upload"


class LeadSource(TimestampMixin, Base):
    __tablename__ = "lead_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    channel: Mapped[LeadChannel] = mapped_column(
        Enum(LeadChannel, name="lead_channel_enum"), nullable=False, index=True
    )
    campaign_code: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    reliability_weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    leads: Mapped[list["Lead"]] = relationship("Lead", back_populates="lead_source")


class Lead(TimestampMixin, Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_source_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("lead_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    territory_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("territories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Contact & Normalized Fields
    contact_name: Mapped[str] = mapped_column(String(180), nullable=False)
    contact_role: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    normalized_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)

    # Snapshot Organization & Location Metadata
    organization_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    organization_type: Mapped[str] = mapped_column(String(80), default="other", nullable=False)
    city: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    country: Mapped[str] = mapped_column(String(80), default="India", nullable=False)

    # Clinical & Commercial Attributes
    specialty: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    therapeutic_area: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    product_interest: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    purchase_intent: Mapped[str] = mapped_column(String(40), default="unknown", nullable=False)
    estimated_annual_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    engagement_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Raw & Enriched Context
    raw_inquiry_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    enrichment_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    enrichment_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    data_completeness: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Lifecycle & Deduplication
    status: Mapped[LeadStatus] = mapped_column(
        Enum(LeadStatus, name="lead_status_enum"),
        default=LeadStatus.NEW,
        nullable=False,
        index=True,
    )
    is_duplicate_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    duplicate_of_lead_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="SET NULL"), nullable=True
    )
    duplicate_review_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    last_contacted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    converted_label: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, index=True)

    organization: Mapped[Optional["Organization"]] = relationship(
        "Organization", back_populates="leads"
    )
    lead_source: Mapped[Optional["LeadSource"]] = relationship(
        "LeadSource", back_populates="leads"
    )
    territory: Mapped[Optional["Territory"]] = relationship(
        "Territory", back_populates="leads"
    )
    interactions: Mapped[list["LeadInteraction"]] = relationship(
        "LeadInteraction", back_populates="lead", cascade="all, delete-orphan"
    )
    scores: Mapped[list["LeadScore"]] = relationship(
        "LeadScore", back_populates="lead", cascade="all, delete-orphan"
    )
    assignments: Mapped[list["Assignment"]] = relationship(
        "Assignment", back_populates="lead", cascade="all, delete-orphan"
    )
    opportunities: Mapped[list["Opportunity"]] = relationship(
        "Opportunity", back_populates="lead", cascade="all, delete-orphan"
    )
    consent_records: Mapped[list["ConsentRecord"]] = relationship(
        "ConsentRecord", back_populates="lead", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_leads_status_territory", "status", "territory_id"),
        Index("ix_leads_therapeutic_city", "therapeutic_area", "city"),
    )


class LeadInteraction(TimestampMixin, Base):
    __tablename__ = "lead_interactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    interaction_type: Mapped[str] = mapped_column(String(60), nullable=False)
    channel: Mapped[str] = mapped_column(String(60), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    sentiment_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    lead: Mapped["Lead"] = relationship("Lead", back_populates="interactions")
