# pyrefly: ignore [missing-import]
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum, Boolean, Text
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func
import enum
import datetime

Base = declarative_base()

# ─── Enums ────────────────────────────────────────────────────

class PanelStatus(enum.Enum):
    HEALTHY     = "Healthy"
    DEGRADED    = "Degraded"
    FAULTY      = "Faulty"
    MAINTENANCE = "Maintenance"

class TicketStatus(enum.Enum):
    OPEN        = "Open"
    DISPATCHED  = "Dispatched"
    IN_PROGRESS = "In Progress"
    RESOLVED    = "Resolved"
    CLOSED      = "Closed"

class ServiceCategory(enum.Enum):
    """Smart Intake: Primary service types aligned to AI fault types."""
    CLEANING  = "Cleaning"
    THERMAL   = "Thermal"    # → ranked higher when AI detects Hotspot
    EPC       = "EPC"
    INVERTER  = "Inverter"
    DIGITAL   = "Digital"    # Drone pilots, remote diagnostics

class ServiceTier(enum.Enum):
    RESIDENTIAL = "Residential"  # < 10 kW
    COMMERCIAL  = "Commercial"   # 10–500 kW
    UTILITY     = "Utility"      # 500 kW+, large farms

class PricingModel(enum.Enum):
    PER_PANEL = "per-panel"   # Standardized ₹ rate per panel
    CONTRACT  = "contract"    # Bidding for maintenance contracts
    HYBRID    = "hybrid"


# ─── Core Models ──────────────────────────────────────────────

class Organization(Base):
    """Client or Investor owning the solar arrays."""
    __tablename__ = 'organizations'

    id         = Column(Integer, primary_key=True, index=True)
    name       = Column(String, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    sites = relationship("Site", back_populates="organization")


class Site(Base):
    """Specific Solar Farm / Digital Twin Map Location."""
    __tablename__ = 'sites'

    id              = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey('organizations.id'))
    name            = Column(String, index=True)
    location_lat    = Column(Float)
    location_lng    = Column(Float)
    capacity_kw     = Column(Float)

    organization = relationship("Organization", back_populates="sites")
    panels       = relationship("Panel", back_populates="site")


class Panel(Base):
    """Individual solar panel asset."""
    __tablename__ = 'panels'

    id            = Column(Integer, primary_key=True, index=True)
    site_id       = Column(Integer, ForeignKey('sites.id'))
    serial_number = Column(String, unique=True, index=True)
    status        = Column(Enum(PanelStatus), default=PanelStatus.HEALTHY)

    # Relative coordinates for 3D Digital Twin tracking
    grid_x = Column(Float)
    grid_y = Column(Float)

    site      = relationship("Site", back_populates="panels")
    telemetry = relationship("TelemetryLog", back_populates="panel")
    faults    = relationship("FaultAnalysis", back_populates="panel")


class TelemetryLog(Base):
    """Chronological efficiency/temp logs for Predictive Time-to-Failure Analytics."""
    __tablename__ = 'telemetry_logs'

    id             = Column(Integer, primary_key=True, index=True)
    panel_id       = Column(Integer, ForeignKey('panels.id'))
    timestamp      = Column(DateTime(timezone=True), server_default=func.now())
    efficiency_pct = Column(Float)
    temperature_c  = Column(Float)

    panel = relationship("Panel", back_populates="telemetry")


class FaultAnalysis(Base):
    """Computer Vision detection records."""
    __tablename__ = 'fault_analyses'

    id              = Column(Integer, primary_key=True, index=True)
    panel_id        = Column(Integer, ForeignKey('panels.id'))
    timestamp       = Column(DateTime(timezone=True), server_default=func.now())

    normal_image_url  = Column(String)
    thermal_image_url = Column(String)
    fault_type        = Column(String)   # e.g. 'Micro-crack', 'Soiling'
    confidence_score  = Column(Float)
    estimated_loss_kw = Column(Float)

    panel  = relationship("Panel", back_populates="faults")
    ticket = relationship("ServiceTicket", back_populates="fault")


# ─── Smart Intake Vendor Model ─────────────────────────────────

class Vendor(Base):
    """
    Verified Smart Intake Vendor — India Ecosystem.
    Supports Smart Search ranking by proximity + specialization + trust score.
    """
    __tablename__ = 'vendors'

    id   = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)

    # ── Business Identity & Compliance ──
    gst_number   = Column(String, nullable=True, unique=True, index=True)   # 15-char GSTIN
    udyam_number = Column(String, nullable=True)                            # MSME registration
    year_estd    = Column(Integer, nullable=True)                           # Year of Establishment

    # ── Contact ──
    whatsapp_number = Column(String, nullable=True)   # For Lead-to-Vendor fault reports
    email           = Column(String, nullable=True)

    # ── Service Profile ──
    service_category = Column(Enum(ServiceCategory), default=ServiceCategory.CLEANING)
    service_tier     = Column(Enum(ServiceTier),     default=ServiceTier.RESIDENTIAL)
    pricing_model    = Column(Enum(PricingModel),    default=PricingModel.PER_PANEL)
    service_radius_km = Column(Integer, default=25)
    team_size        = Column(String, nullable=True)   # e.g. '6-20'
    languages        = Column(String, nullable=True)   # Comma-separated: "English,Hindi,Marathi"
    headquarters_city = Column(String, default="Pune")
    pincodes_served  = Column(String, nullable=True)   # Comma-separated pincodes

    # ── Certifications (Smart Trust Score Input) ──
    has_mnre_cert   = Column(Boolean, default=False)
    has_nabcep_cert = Column(Boolean, default=False)
    has_iso_cert    = Column(Boolean, default=False)

    # ── Platform Status ──
    verified        = Column(Boolean, default=False)   # Set True after GST verification
    trust_score     = Column(Integer, default=30)      # 0–100 computed score
    description     = Column(Text, nullable=True)

    # ── Geolocation ──
    location_lat = Column(Float, nullable=True)
    location_lng = Column(Float, nullable=True)

    # ── Performance ──
    rating              = Column(Float, default=5.0)
    total_jobs_completed = Column(Integer, default=0)
    services_offered    = Column(String, nullable=True)  # Legacy comma-list (kept for compatibility)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    tickets = relationship("ServiceTicket", back_populates="vendor")


class ServiceTicket(Base):
    """Automated Service Ticketing & Workflow — Lead-to-Vendor Bridge."""
    __tablename__ = 'service_tickets'

    id        = Column(Integer, primary_key=True, index=True)
    user_id   = Column(Integer, ForeignKey('users.id'), nullable=True)
    fault_id  = Column(Integer, ForeignKey('fault_analyses.id'), nullable=True)
    vendor_id = Column(Integer, ForeignKey('vendors.id'), nullable=True)

    service_type = Column(String, default="GENERAL")
    user_name    = Column(String, nullable=True)
    technician_name = Column(String, nullable=True)


    status      = Column(Enum(TicketStatus), default=TicketStatus.OPEN)
    description = Column(String)

    # Lead-to-Vendor Bridge fields
    share_token        = Column(String, nullable=True, unique=True)  # Secure share link token
    normal_image_url   = Column(String, nullable=True)
    thermal_image_url  = Column(String, nullable=True)
    efficiency_loss_pct = Column(Float, nullable=True)
    estimated_cost_loss = Column(Float, nullable=True)  # In INR

    resolved_image_url = Column(String, nullable=True)  # Validation image

    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    fault  = relationship("FaultAnalysis", back_populates="ticket")
    vendor = relationship("Vendor", back_populates="tickets")
    user   = relationship("User", back_populates="tickets")


# ─── Auth Models ───────────────────────────────────────────────────

class User(Base):
    """Platform user account (admin / field technician / viewer)."""
    __tablename__ = 'users'

    id            = Column(Integer, primary_key=True, index=True)
    full_name     = Column(String, nullable=False)
    email         = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)   # PBKDF2-SHA256
    salt          = Column(String, nullable=False)
    role          = Column(String, default="admin")  # admin / technician / viewer
    created_at    = Column(DateTime, default=datetime.datetime.utcnow)

    tokens = relationship("AuthToken", back_populates="user", cascade="all, delete-orphan")
    tickets = relationship("ServiceTicket", back_populates="user")


class AuthToken(Base):
    """Session token issued on login. Expires after 7 days."""
    __tablename__ = 'auth_tokens'

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey('users.id'), nullable=False)
    token      = Column(String, unique=True, index=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    user = relationship("User", back_populates="tokens")
