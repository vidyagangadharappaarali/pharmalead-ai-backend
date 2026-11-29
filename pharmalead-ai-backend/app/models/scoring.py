from typing import Any, Dict, Optional

from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class ScoringConfig(TimestampMixin, Base):
    __tablename__ = "scoring_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    weights: Mapped[Dict[str, float]] = mapped_column(JSON, nullable=False)
    priority_thresholds: Mapped[Dict[str, float]] = mapped_column(JSON, nullable=False)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class LeadScore(TimestampMixin, Base):
    __tablename__ = "lead_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_score: Mapped[float] = mapped_column(Float, nullable=False)
    ml_probability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    final_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    priority_category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    qualification_status: Mapped[str] = mapped_column(String(40), nullable=False)
    scoring_method: Mapped[str] = mapped_column(String(60), nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    data_completeness: Mapped[float] = mapped_column(Float, nullable=False)
    recommended_next_action: Mapped[str] = mapped_column(Text, nullable=False)
    explanation_summary: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="scores")
    factors: Mapped[list["ScoringFactor"]] = relationship(
        "ScoringFactor", back_populates="lead_score", cascade="all, delete-orphan"
    )


class ScoringFactor(TimestampMixin, Base):
    __tablename__ = "scoring_factors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_score_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("lead_scores.id", ondelete="CASCADE"), nullable=False, index=True
    )
    factor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_layer: Mapped[str] = mapped_column(String(40), nullable=False)
    raw_value: Mapped[str] = mapped_column(String(255), nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False)
    contribution_points: Mapped[float] = mapped_column(Float, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)

    lead_score: Mapped["LeadScore"] = relationship("LeadScore", back_populates="factors")
