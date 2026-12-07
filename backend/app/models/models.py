import json
from datetime import date, datetime
from typing import Any, Optional

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKTElement
from geoalchemy2.shape import to_shape
from shapely.geometry import mapping, shape
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.database import Base


class GeoBoundaryType(TypeDecorator):
    """Stores GeoJSON polygon/multipolygon boundaries in PostGIS on PostgreSQL and GeoJSON text on SQLite."""

    impl = Text
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Geometry(geometry_type="GEOMETRY", srid=4326))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Any, dialect):
        if value is None:
            return None
        geom_dict = json.loads(value) if isinstance(value, str) else value
        if dialect.name == "postgresql":
            geom = shape(geom_dict)
            return WKTElement(geom.wkt, srid=4326)
        return json.dumps(geom_dict)

    def process_result_value(self, value: Any, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return mapping(to_shape(value))
        if isinstance(value, str):
            return json.loads(value)
        return value


class City(Base):
    __tablename__ = "cities"

    city_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    state: Mapped[str] = mapped_column(String(120), nullable=False)
    country: Mapped[str] = mapped_column(String(120), nullable=False)
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    center_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    center_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    wards: Mapped[list["Ward"]] = relationship(
        "Ward", back_populates="city", cascade="all, delete-orphan"
    )
    reports: Mapped[list["Report"]] = relationship(
        "Report", back_populates="city", cascade="all, delete-orphan"
    )
    dataset_uploads: Mapped[list["DatasetUpload"]] = relationship(
        "DatasetUpload", back_populates="city", cascade="all, delete-orphan"
    )


class Ward(Base):
    __tablename__ = "wards"
    __table_args__ = (
        UniqueConstraint("city_id", "ward_name", name="uq_ward_city_name"),
    )

    ward_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cities.city_id", ondelete="CASCADE"), nullable=False, index=True
    )
    ward_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    ward_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    area_sq_km: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    population_density: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    land_use_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ward_boundary: Mapped[Optional[dict[str, Any]]] = mapped_column(GeoBoundaryType(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    city: Mapped["City"] = relationship("City", back_populates="wards")
    environmental_records: Mapped[list["EnvironmentalData"]] = relationship(
        "EnvironmentalData", back_populates="ward", cascade="all, delete-orphan"
    )
    heat_analyses: Mapped[list["HeatAnalysis"]] = relationship(
        "HeatAnalysis", back_populates="ward", cascade="all, delete-orphan"
    )


class EnvironmentalData(Base):
    __tablename__ = "environmental_data"
    __table_args__ = (
        Index("ix_env_ward_date", "ward_id", "observation_date"),
        UniqueConstraint("ward_id", "observation_date", "data_source", name="uq_env_ward_date_source"),
    )

    record_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ward_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("wards.ward_id", ondelete="CASCADE"), nullable=False, index=True
    )
    observation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    average_lst: Mapped[float] = mapped_column(Float, nullable=False)
    maximum_lst: Mapped[float] = mapped_column(Float, nullable=False)
    minimum_lst: Mapped[float] = mapped_column(Float, nullable=False)
    ndvi: Mapped[float] = mapped_column(Float, nullable=False)
    vegetation_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    data_source: Mapped[str] = mapped_column(String(120), nullable=False)
    satellite_sensor: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ward: Mapped["Ward"] = relationship("Ward", back_populates="environmental_records")


class HeatAnalysis(Base):
    __tablename__ = "heat_analysis"
    __table_args__ = (
        Index("ix_heat_ward_date", "ward_id", "analysis_date"),
    )

    analysis_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ward_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("wards.ward_id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    heat_category: Mapped[str] = mapped_column(String(50), nullable=False)
    hotspot_status: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    priority_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    supporting_metrics: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ward: Mapped["Ward"] = relationship("Ward", back_populates="heat_analyses")


class Report(Base):
    __tablename__ = "reports"

    report_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cities.city_id", ondelete="CASCADE"), nullable=False, index=True
    )
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    report_type: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    parameters: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    report_location: Mapped[str] = mapped_column(String(500), nullable=False)

    city: Mapped["City"] = relationship("City", back_populates="reports")


class AIConversation(Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (
        Index("ix_ai_session_created", "session_id", "created_at"),
    )

    conversation_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    city_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("cities.city_id", ondelete="SET NULL"), nullable=True
    )
    ward_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("wards.ward_id", ondelete="SET NULL"), nullable=True
    )
    user_question: Mapped[str] = mapped_column(Text, nullable=False)
    ai_response: Mapped[str] = mapped_column(Text, nullable=False)
    tools_used: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DatasetUpload(Base):
    __tablename__ = "dataset_uploads"

    upload_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("cities.city_id", ondelete="SET NULL"), nullable=True, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(40), nullable=False)
    data_source: Mapped[str] = mapped_column(String(120), nullable=False)
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False)
    validation_summary: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    city: Mapped[Optional["City"]] = relationship("City", back_populates="dataset_uploads")
