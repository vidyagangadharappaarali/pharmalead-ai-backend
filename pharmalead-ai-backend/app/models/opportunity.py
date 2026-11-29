import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class OpportunityStage(str, enum.Enum):
    DISCOVERY = "discovery"
    EVALUATION = "evaluation"
    PROPOSAL = "proposal"
    NEGOTIATION = "negotiation"
    CONVERTED = "converted"
    LOST = "lost"


class Opportunity(TimestampMixin, Base):
    __tablename__ = "opportunities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_rep_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("sales_representatives.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    stage: Mapped[OpportunityStage] = mapped_column(
        Enum(OpportunityStage, name="opportunity_stage_enum"),
        default=OpportunityStage.DISCOVERY,
        nullable=False,
        index=True,
    )
    estimated_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    conversion_probability: Mapped[float] = mapped_column(Float, default=0.35, nullable=False)
    prediction_method: Mapped[str] = mapped_column(String(40), default="heuristic_estimate", nullable=False)
    risk_classification: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    is_stalled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    expected_close_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    meeting_outcome: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    lost_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="opportunities")
    follow_ups: Mapped[list["FollowUp"]] = relationship(
        "FollowUp", back_populates="opportunity", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_opportunities_stage_stalled", "stage", "is_stalled"),)


class FollowUp(TimestampMixin, Base):
    __tablename__ = "follow_ups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    opportunity_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=True, index=True
    )
    assigned_rep_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("sales_representatives.id", ondelete="SET NULL"), nullable=True
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(40), nullable=False)
    action_note: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    requires_human_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approved_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    opportunity: Mapped[Optional["Opportunity"]] = relationship(
        "Opportunity", back_populates="follow_ups"
    )
