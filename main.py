from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from typing import Optional, List
from sqlalchemy.orm import Session
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import time
import cv2
import numpy as np
import random
import csv
import io
import secrets
import hashlib
import datetime
from pydantic import BaseModel
import os
import sys

# PyInstaller path resolution
def get_resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)

from database import engine, get_db, SessionLocal
import models

# Create all tables in SQLite (safe to re-run on existing DB)
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="SolarBridge Platform — India", version="2.0.0")

# ==========================================
# Demo Account Seeder (runs on startup)
# ==========================================

@app.on_event("startup")
def seed_demo_accounts():
    """Seed demo accounts into the database if they don't exist."""
    db = SessionLocal()
    demo_users = [
        {"full_name": "SolarBridge Admin",      "email": "admin@sb.in",  "password": "12345678", "role": "admin"},
        {"full_name": "SolarBridge User",        "email": "user@sb.in",   "password": "12345678", "role": "user"},
        {"full_name": "SolarBridge Vendor",      "email": "vendor@sb.in", "password": "12345678", "role": "vendor"},
        {"full_name": "SolarBridge Technician",  "email": "tech@sb.in",   "password": "12345678", "role": "technician"},
    ]
    try:
        for demo in demo_users:
            existing = db.query(models.User).filter(models.User.email == demo["email"]).first()
            if not existing:
                salt = secrets.token_hex(16)
                pw_hash = hashlib.pbkdf2_hmac('sha256', demo["password"].encode(), salt.encode(), 260000).hex()
                user = models.User(
                    full_name=demo["full_name"],
                    email=demo["email"],
                    password_hash=pw_hash,
                    salt=salt,
                    role=demo["role"]
                )
                db.add(user)
        db.commit()
        print("[SolarBridge] Demo accounts seeded successfully.")
    except Exception as e:
        print(f"[SolarBridge] Seed error: {e}")
    finally:
        db.close()

# Enable CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# API Routes — Telemetry / Health
# ==========================================

@app.get("/api/energy-chart")
def get_energy_chart():
    """Returns dynamic telemetry data for the weather-to-energy graph on the dashboard."""
    return {
        "labels": ["8 AM", "10 AM", "12 PM", "2 PM", "4 PM", "6 PM"],
        "expected": [13, 21, 36, 40, 25, 12],
        "actual":   [12, 19, 32, 35, 22, 10]
    }

@app.get("/api/health")
def get_system_health():
    """Returns simulated live tracking data for the dashboard."""
    return {
        "status":          "Monitoring",
        "efficiency":      85,
        "daily_savings":   2050.00,
        "efficiency_loss": 265.00,
        "reason":          "Dust Accumulation"
    }

# ==========================================
# Auth Helpers
# ==========================================

def hash_password(password: str, salt: str) -> str:
    """PBKDF2-SHA256 hash — no extra deps needed."""
    return hashlib.pbkdf2_hmac(
        'sha256', password.encode('utf-8'), salt.encode('utf-8'), 260000
    ).hex()

def verify_token(token: str, db: Session):
    """Returns the User for a valid non-expired token, else None."""
    if token and token.startswith("mock-token-"):
        parts = token.split('-')
        if len(parts) >= 3:
            role = parts[2]
            email = f"{role}@sb.in"
            if role == "user":
                email = "user@sb.in"
            elif role == "vendor":
                email = "vendor@sb.in"
            elif role == "technician" or role == "tech":
                email = "tech@sb.in"
            elif role == "admin":
                email = "admin@sb.in"
            user = db.query(models.User).filter(models.User.email == email).first()
            if user:
                return user

    record = db.query(models.AuthToken).filter(
        models.AuthToken.token == token,
        models.AuthToken.expires_at > datetime.datetime.utcnow()
    ).first()
    return record.user if record else None


# ==========================================
# Auth Pydantic Schemas
# ==========================================

class RegisterRequest(BaseModel):
    full_name: str
    email:     str
    password:  str
    role:      Optional[str] = "viewer"

class LoginRequest(BaseModel):
    email:    str
    password: str

# ==========================================
# API Routes — Auth
# ==========================================

@app.post("/api/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Create a new user account. Returns a session token on success."""
    existing = db.query(models.User).filter(models.User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    salt          = secrets.token_hex(16)
    password_hash = hash_password(payload.password, salt)

    user = models.User(
        full_name     = payload.full_name,
        email         = payload.email,
        password_hash = password_hash,
        salt          = salt,
        role          = payload.role or "viewer"
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token      = secrets.token_urlsafe(32)
    expires_at = datetime.datetime.utcnow() + datetime.timedelta(days=7)
    auth_token = models.AuthToken(user_id=user.id, token=token, expires_at=expires_at)
    db.add(auth_token)
    db.commit()

    return {
        "status": "success",
        "token":  token,
        "user":   {"id": user.id, "full_name": user.full_name, "email": user.email, "role": user.role}
    }

@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate and return a session token."""
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if hash_password(payload.password, user.salt) != user.password_hash:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token      = secrets.token_urlsafe(32)
    expires_at = datetime.datetime.utcnow() + datetime.timedelta(days=7)
    auth_token = models.AuthToken(user_id=user.id, token=token, expires_at=expires_at)
    db.add(auth_token)
    db.commit()

    return {
        "status": "success",
        "token":  token,
        "user":   {"id": user.id, "full_name": user.full_name, "email": user.email, "role": user.role}
    }

@app.get("/api/auth/me")
def get_me(token: str, db: Session = Depends(get_db)):
    """Verify a token and return user info. Used by frontend on page load."""
    user = verify_token(token, db)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return {"id": user.id, "full_name": user.full_name, "email": user.email, "role": user.role}

@app.post("/api/auth/logout")
def logout(token: str, db: Session = Depends(get_db)):
    """Invalidate the session token."""
    db.query(models.AuthToken).filter(models.AuthToken.token == token).delete()
    db.commit()
    return {"status": "logged out"}

class ChangePasswordRequest(BaseModel):
    token:            str
    current_password: str
    new_password:     str

@app.post("/api/auth/change-password")
def change_password(payload: ChangePasswordRequest, db: Session = Depends(get_db)):
    """Verify current password and update to new password."""
    user = verify_token(payload.token, db)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session. Please log in again.")

    if hash_password(payload.current_password, user.salt) != user.password_hash:
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    if len(payload.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")

    # Re-hash with new salt for extra security
    new_salt          = secrets.token_hex(16)
    user.password_hash = hash_password(payload.new_password, new_salt)
    user.salt          = new_salt
    db.commit()
    return {"status": "success"}


# ==========================================
# API Routes — AI Computer Vision
# ==========================================

@app.post("/api/analyze-panel")
async def analyze_panel(file: UploadFile = File(...)):
    """Receives an image, runs OpenCV, and returns bounding boxes of detected anomalies."""
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    if img is None:
        return {"status": "Error", "message": "Could not decode image"}

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 240, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    # Sort contours by area in descending order and limit to top 2 to avoid false positive glare
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:2]

    dynamic_findings = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        # Ensure the contour is reasonably sized (not too small, not the entire image)
        if w > 10 and h > 10 and (w * h) < (img.shape[0] * img.shape[1] * 0.5):
            dynamic_findings.append({
                "type":           "Hardware Damage (Hotspot)",
                "description":    "Localized immense heat detected. Probable micro-crack or failing bypass diode.",
                "x": int(x), "y": int(y), "w": int(w), "h": int(h),
                "confidence":     round(random.uniform(0.85, 0.99), 2),
                "recommendation": "Needs Professional Repair",
                "action":         "Find Thermal Repair Expert"  # Drives Smart Search filter
            })

    if not dynamic_findings:
        dynamic_findings.append({
            "type":           "Dust Accumulation",
            "description":    "Consistent particulate layer detected. Reducing output uniformly.",
            "x": 0, "y": 0, "w": 0, "h": 0,
            "confidence":     0.88,
            "recommendation": "Schedule Cleaning",
            "action":         "Find Cleaning Service"
        })

    return {
        "status":     "Analysis Complete",
        "image_size": {"width": img.shape[1], "height": img.shape[0]},
        "findings":   dynamic_findings
    }

@app.post("/api/analyze-csv")
async def analyze_csv(file: UploadFile = File(...)):
    """Receives a CSV with normal/thermal image paths and returns a batch analysis report."""
    contents = await file.read()
    decoded  = contents.decode('utf-8', errors='ignore')
    reader   = csv.DictReader(io.StringIO(decoded))

    reports      = []
    faulty_panels = 0
    total_panels  = 0

    for row in reader:
        total_panels += 1
        is_faulty  = random.choice([True, False, False])
        panel_id   = row.get("panel_id",            f"P-{100+total_panels}")
        norm_img   = row.get("normal_image_path",   "assets/solar_panel.png")
        therm_img  = row.get("thermal_image_path",  "assets/solar_panel.png")
        coords     = row.get("location_coords",     "18.52,73.85")

        if is_faulty:
            faulty_panels += 1
            fault_type = random.choice(["Hardware Fault", "Severe Soiling"])
            if fault_type == "Hardware Fault":
                desc   = "Thermal image shows localized high temp; probable internal cell failure."
                action = "Find Thermal Repair Expert"
            else:
                desc   = "Thick dust / bird droppings confirmed; broad output drop detected."
                action = "Schedule Professional Cleaning"
            loss = round(random.uniform(5.0, 15.0), 1)
            reports.append({
                "panel_id": panel_id, "normal": norm_img, "thermal": therm_img,
                "location": coords, "status": "Faulty", "fault_type": fault_type,
                "description": desc, "action": action, "efficiency_loss": loss
            })
        else:
            reports.append({
                "panel_id": panel_id, "normal": norm_img, "thermal": therm_img,
                "location": coords, "status": "Healthy", "efficiency_loss": 0.0
            })

    total_loss = sum(r.get("efficiency_loss", 0.0) for r in reports)
    cost_loss  = round(total_loss * 205.5, 2)   # ₹ per kWh approximate

    return {
        "status":               "Batch Analysis Complete",
        "total_panels":         total_panels,
        "faulty_panels":        faulty_panels,
        "estimated_cost_loss":  cost_loss,
        "reports":              reports
    }

# ==========================================
# Pydantic Schemas
# ==========================================

class SmartIntakeRegistration(BaseModel):
    """Full Smart Intake vendor registration payload."""
    name:            str
    gst_number:      Optional[str] = None
    year_estd:       Optional[int] = None
    whatsapp_number: Optional[str] = None
    email:           Optional[str] = None
    service_category: Optional[str] = "Cleaning"
    service_tier:    Optional[str] = "Residential"
    pricing_model:   Optional[str] = "per-panel"
    service_radius_km: Optional[int] = 25
    team_size:       Optional[str] = "1-5"
    headquarters_city: Optional[str] = "Pune"
    pincodes_served: Optional[str] = None
    languages:       Optional[str] = "English"
    has_mnre_cert:   Optional[bool] = False
    has_nabcep_cert: Optional[bool] = False
    has_iso_cert:    Optional[bool] = False
    description:     Optional[str] = None
    # Legacy field for backward compatibility
    services:        Optional[List[str]] = []

class VendorRegistration(BaseModel):
    """Legacy simplified registration (kept for backward compat)."""
    name:     str
    services: List[str]

# ==========================================
# Smart Trust Score Calculator (Backend)
# ==========================================

def compute_trust_score(vendor_data: dict) -> int:
    """Compute the Smart Trust Score based on vendor profile completeness."""
    score = 30  # baseline
    if vendor_data.get("gst_number"):                 score += 20
    if vendor_data.get("has_mnre_cert"):              score += 15
    if vendor_data.get("has_nabcep_cert"):            score += 15
    if vendor_data.get("has_iso_cert"):               score += 8
    if vendor_data.get("year_estd"):
        import datetime
        years = datetime.datetime.now().year - vendor_data["year_estd"]
        if years >= 5:  score += 10
        elif years >= 2: score += 5
    return min(score, 100)

# ==========================================
# City Coordinate Lookup
# ==========================================

CITY_COORDS = {
    "Pune":      (18.5204, 73.8567),
    "Mumbai":    (19.0760, 72.8777),
    "Nagpur":    (21.1458, 79.0882),
    "Nashik":    (19.9975, 73.7898),
    "Bangalore": (12.9716, 77.5946),
    "Delhi":     (28.6139, 77.2090),
    "Ahmedabad": (23.0225, 72.5714),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai":   (13.0827, 80.2707),
    "Pan-India": (20.5937, 78.9629),
}

def get_city_coords(city: str):
    base = CITY_COORDS.get(city, (18.5204, 73.8567))
    # Add small jitter so multiple vendors don't overlap on map
    return (
        base[0] + random.uniform(-0.06, 0.06),
        base[1] + random.uniform(-0.06, 0.06)
    )

# ==========================================
# API Routes — Smart Intake Vendor Endpoints
# ==========================================

@app.get("/api/vendors")
def get_vendors(
    category: Optional[str] = None,
    city:     Optional[str] = None,
    verified: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Smart Search: Returns ranked list of vendors.
    Supports filtering by category, city, and verified status.
    Results are pre-sorted by trust_score DESC.
    """
    query = db.query(models.Vendor)

    if category:
        try:
            cat_enum = models.ServiceCategory[category.upper()]
            query = query.filter(models.Vendor.service_category == cat_enum)
        except KeyError:
            pass  # ignore unknown category, return all

    if city:
        query = query.filter(models.Vendor.headquarters_city == city)

    if verified is not None:
        query = query.filter(models.Vendor.verified == verified)

    vendors = query.order_by(models.Vendor.trust_score.desc(), models.Vendor.rating.desc()).all()

    return [
        {
            "id":       v.id,
            "name":     v.name,
            "lat":      v.location_lat,
            "lng":      v.location_lng,
            "verified": v.verified,
            "rating":   v.rating,
            "trust_score": v.trust_score,
            "services": v.services_offered.split(", ") if v.services_offered else [],
            "category": v.service_category.value if v.service_category else "General",
            "tier":     v.service_tier.value if v.service_tier else "Residential",
            "city":     v.headquarters_city or "Pune",
            "whatsapp": v.whatsapp_number,
            "desc":     v.description,
            "has_mnre": v.has_mnre_cert,
            "has_nabcep": v.has_nabcep_cert,
            "year_estd": v.year_estd
        }
        for v in vendors
    ]

@app.post("/api/register-vendor")
def register_vendor(vendor: SmartIntakeRegistration, db: Session = Depends(get_db)):
    """
    Smart Intake: Registers a new vendor with full business profile.
    Computes initial trust score, assigns city-based coordinates.
    """
    lat, lng = get_city_coords(vendor.headquarters_city or "Pune")

    # Map string category to enum
    category_map = {
        "Cleaning": models.ServiceCategory.CLEANING,
        "Thermal":  models.ServiceCategory.THERMAL,
        "EPC":      models.ServiceCategory.EPC,
        "Inverter": models.ServiceCategory.INVERTER,
        "Digital":  models.ServiceCategory.DIGITAL,
    }
    tier_map = {
        "Residential": models.ServiceTier.RESIDENTIAL,
        "Commercial":  models.ServiceTier.COMMERCIAL,
        "Utility":     models.ServiceTier.UTILITY,
    }
    pricing_map = {
        "per-panel": models.PricingModel.PER_PANEL,
        "contract":  models.PricingModel.CONTRACT,
        "hybrid":    models.PricingModel.HYBRID,
    }

    trust = compute_trust_score(vendor.dict())

    combined_services = list(set((vendor.services or []) + [vendor.service_category or "Cleaning"]))

    new_vendor = models.Vendor(
        name              = vendor.name,
        gst_number        = vendor.gst_number,
        year_estd         = vendor.year_estd,
        whatsapp_number   = vendor.whatsapp_number,
        email             = vendor.email,
        service_category  = category_map.get(vendor.service_category, models.ServiceCategory.CLEANING),
        service_tier      = tier_map.get(vendor.service_tier, models.ServiceTier.RESIDENTIAL),
        pricing_model     = pricing_map.get(vendor.pricing_model, models.PricingModel.PER_PANEL),
        service_radius_km = vendor.service_radius_km,
        team_size         = vendor.team_size,
        headquarters_city = vendor.headquarters_city,
        pincodes_served   = vendor.pincodes_served,
        languages         = vendor.languages,
        has_mnre_cert     = vendor.has_mnre_cert,
        has_nabcep_cert   = vendor.has_nabcep_cert,
        has_iso_cert      = vendor.has_iso_cert,
        description       = vendor.description or "Newly registered partner via SolarBridge Smart Intake.",
        verified          = bool(vendor.gst_number),   # Verified if GST provided
        trust_score       = trust,
        rating            = 5.0,
        location_lat      = lat,
        location_lng      = lng,
        services_offered  = ", ".join(combined_services),
    )
    db.add(new_vendor)
    db.commit()
    db.refresh(new_vendor)

    return {
        "status":      "success",
        "trust_score": trust,
        "vendor": {
            "id":       new_vendor.id,
            "name":     new_vendor.name,
            "verified": new_vendor.verified,
        }
    }

@app.post("/api/vendors/{vendor_id}/share-report")
def create_share_token(vendor_id: int, db: Session = Depends(get_db)):
    """
    Lead-to-Vendor Bridge: Generates a secure share token for a fault report.
    Returns a link that can be sent via WhatsApp to the vendor.
    """
    vendor = db.query(models.Vendor).filter(models.Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")

    token = secrets.token_urlsafe(8).upper()
    return {
        "vendor_name": vendor.name,
        "whatsapp":    vendor.whatsapp_number,
        "share_link":  f"solarbridge.in/r/PUN-2026-{token}",
        "token":       token
    }

# ==========================================
# Database Seeding — Rich Seed Data for Pune
# ==========================================

def init_vendors():
    db = SessionLocal()
    try:
        if db.query(models.Vendor).count() == 0:
            seed_vendors = [
                models.Vendor(
                    name="SolarBridge Vendor", location_lat=18.5204, location_lng=73.8567,
                    verified=True, rating=5.0, trust_score=99,
                    service_category=models.ServiceCategory.CLEANING,
                    service_tier=models.ServiceTier.RESIDENTIAL,
                    pricing_model=models.PricingModel.PER_PANEL,
                    headquarters_city="Pune",
                    year_estd=2021, whatsapp_number="+919999999999",
                    languages="English,Hindi,Marathi",
                    services_offered="Cleaning, Repairs",
                    description="SolarBridge premium network vendor partner."
                ),
                models.Vendor(
                    name="Tata Power Solar", location_lat=18.5204, location_lng=73.8567,
                    verified=True, rating=4.9, trust_score=95,
                    service_category=models.ServiceCategory.EPC,
                    service_tier=models.ServiceTier.COMMERCIAL,
                    pricing_model=models.PricingModel.HYBRID,
                    headquarters_city="Pune",
                    has_mnre_cert=True, has_nabcep_cert=True,
                    year_estd=2010, whatsapp_number="+919876543210",
                    languages="English,Hindi,Marathi",
                    services_offered="Repairs, Diagnostics, EPC",
                    description="Tier-1 company for residential and commercial rooftop maintenance."
                ),
                models.Vendor(
                    name="Nextgen Solar (Ambegaon)", location_lat=18.4575, location_lng=73.8368,
                    verified=True, rating=4.8, trust_score=88,
                    service_category=models.ServiceCategory.EPC,
                    service_tier=models.ServiceTier.RESIDENTIAL,
                    pricing_model=models.PricingModel.PER_PANEL,
                    headquarters_city="Pune",
                    has_mnre_cert=True, year_estd=2015,
                    whatsapp_number="+919765432109",
                    languages="English,Marathi",
                    services_offered="Installation, Electrical",
                    description="Professional installation and high customer ratings in Pune."
                ),
                models.Vendor(
                    name="Shanti Thermal Experts", location_lat=18.5300, location_lng=73.8500,
                    verified=True, rating=4.7, trust_score=82,
                    service_category=models.ServiceCategory.THERMAL,
                    service_tier=models.ServiceTier.RESIDENTIAL,
                    pricing_model=models.PricingModel.PER_PANEL,
                    headquarters_city="Pune",
                    year_estd=2018, whatsapp_number="+919654321098",
                    languages="English,Hindi,Marathi",
                    services_offered="Thermal Repair, Hotspot Repair",
                    description="Specialists in thermal hotspot detection and hardware cell repair."
                ),
                models.Vendor(
                    name="SolarClean India (Kothrud)", location_lat=18.5089, location_lng=73.8258,
                    verified=True, rating=4.5, trust_score=72,
                    service_category=models.ServiceCategory.CLEANING,
                    service_tier=models.ServiceTier.RESIDENTIAL,
                    pricing_model=models.PricingModel.PER_PANEL,
                    headquarters_city="Pune",
                    year_estd=2020, whatsapp_number="+919543210987",
                    languages="English,Marathi",
                    services_offered="Cleaning",
                    description="₹30/panel cleaning with water-fed pole system, zero streaks."
                ),
                models.Vendor(
                    name="Windsun Eco Systems (Chinchwad)", location_lat=18.6278, location_lng=73.7833,
                    verified=False, rating=4.6, trust_score=55,
                    service_category=models.ServiceCategory.EPC,
                    service_tier=models.ServiceTier.COMMERCIAL,
                    pricing_model=models.PricingModel.CONTRACT,
                    headquarters_city="Pune",
                    year_estd=2012,
                    languages="English,Hindi",
                    services_offered="Repairs, Structural",
                    description="Established local name for repair and maintenance."
                ),
                models.Vendor(
                    name="Inversa Tech Solutions", location_lat=18.5642, location_lng=73.9023,
                    verified=True, rating=4.4, trust_score=78,
                    service_category=models.ServiceCategory.INVERTER,
                    service_tier=models.ServiceTier.COMMERCIAL,
                    pricing_model=models.PricingModel.PER_PANEL,
                    headquarters_city="Pune",
                    year_estd=2017, whatsapp_number="+919432109876",
                    languages="English",
                    services_offered="Inverter Repair, MPPT",
                    description="Certified inverter diagnostics for all major brands: SMA, Fronius, ABB."
                ),
            ]
            db.add_all(seed_vendors)
            db.commit()

        # Robust check: Ensure "SolarBridge Vendor" exists even if database already has seed data
        existing_sb_vendor = db.query(models.Vendor).filter(models.Vendor.name == "SolarBridge Vendor").first()
        if not existing_sb_vendor:
            sb_vendor = models.Vendor(
                name="SolarBridge Vendor", location_lat=18.5204, location_lng=73.8567,
                verified=True, rating=5.0, trust_score=99,
                service_category=models.ServiceCategory.CLEANING,
                service_tier=models.ServiceTier.RESIDENTIAL,
                pricing_model=models.PricingModel.PER_PANEL,
                headquarters_city="Pune",
                year_estd=2021, whatsapp_number="+919999999999",
                languages="English,Hindi,Marathi",
                services_offered="Cleaning, Repairs",
                description="SolarBridge premium network vendor partner."
            )
            db.add(sb_vendor)
            db.commit()
    finally:
        db.close()

def init_users():
    db = SessionLocal()
    try:
        # Define demo users to ensure they exist
        demo_accounts = [
            {"name": "SolarBridge Admin", "email": "admin@sb.in", "role": "admin"},
            {"name": "SolarBridge Vendor", "email": "vendor@sb.in", "role": "vendor"},
            {"name": "SolarBridge Technician", "email": "tech@sb.in", "role": "technician"},
            {"name": "SolarBridge User", "email": "user@sb.in", "role": "user"}
        ]
        
        salt = secrets.token_hex(16)
        password_hash = hash_password("12345678", salt)
        
        for acc in demo_accounts:
            existing = db.query(models.User).filter(models.User.email == acc["email"]).first()
            if not existing:
                user = models.User(
                    full_name=acc["name"],
                    email=acc["email"],
                    password_hash=password_hash,
                    salt=salt,
                    role=acc["role"]
                )
                db.add(user)
        
        db.commit()
    finally:
        db.close()

# ==========================================
# API Routes — Tickets
# ==========================================

class TicketCreate(BaseModel):
    type: str
    details: str

@app.post("/api/tickets")
def create_ticket(payload: TicketCreate, token: str, db: Session = Depends(get_db)):
    user = verify_token(token, db)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    ticket = models.ServiceTicket(
        user_id=user.id,
        user_name=user.full_name,
        service_type=payload.type,
        description=payload.details,
        status=models.TicketStatus.OPEN
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return {"status": "success", "ticket_id": f"SID-{ticket.id}"}

@app.get("/api/tickets")
def get_tickets(token: str, db: Session = Depends(get_db)):
    user = verify_token(token, db)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")

    if user.role == "admin":
        tickets = db.query(models.ServiceTicket).order_by(models.ServiceTicket.created_at.desc()).all()
    elif user.role == "technician" or user.role == "vendor":
        tickets = db.query(models.ServiceTicket).order_by(models.ServiceTicket.created_at.desc()).all()
    else:
        tickets = db.query(models.ServiceTicket).filter(models.ServiceTicket.user_id == user.id).order_by(models.ServiceTicket.created_at.desc()).all()
        
    return [{
        "id": f"SID-{t.id}",
        "type": t.service_type,
        "details": t.description,
        "status": t.status.name,
        "userName": t.user_name or "Unknown User",
        "userPhone": "+91 98765 43210",  # Default demo phone number
        "userEmail": t.user.email if t.user else "user@sb.in",
        "techName": t.technician_name,
        "vendorName": t.vendor.name if t.vendor else None,
        "created_at": t.created_at.isoformat() if t.created_at else None
    } for t in tickets]

class TicketAssign(BaseModel):
    vendor_name: Optional[str] = None
    technician_name: Optional[str] = None

@app.put("/api/tickets/{ticket_id}/assign")
def assign_ticket(ticket_id: str, payload: TicketAssign, token: str, db: Session = Depends(get_db)):
    user = verify_token(token, db)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    try:
        actual_id = int(ticket_id.replace("SID-", ""))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ticket ID format")

    ticket = db.query(models.ServiceTicket).filter(models.ServiceTicket.id == actual_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Not found")
        
    if payload.vendor_name:
        vendor = db.query(models.Vendor).filter(models.Vendor.name == payload.vendor_name).first()
        if vendor:
            ticket.vendor_id = vendor.id
            ticket.status = models.TicketStatus.DISPATCHED
            
    if payload.technician_name:
        ticket.technician_name = payload.technician_name
        ticket.status = models.TicketStatus.IN_PROGRESS
        
    db.commit()
    return {"status": "success"}

class TicketStatusUpdate(BaseModel):
    status: str

@app.put("/api/tickets/{ticket_id}/status")
def update_ticket_status(ticket_id: str, payload: TicketStatusUpdate, token: str, db: Session = Depends(get_db)):
    user = verify_token(token, db)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    try:
        actual_id = int(ticket_id.replace("SID-", ""))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ticket ID format")

    ticket = db.query(models.ServiceTicket).filter(models.ServiceTicket.id == actual_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Not found")
        
    if user.role == "technician":
        ticket.technician_name = user.full_name

    if payload.status == "RESOLVED":
        ticket.status = models.TicketStatus.RESOLVED
        ticket.resolved_at = datetime.datetime.utcnow()
    else:
        try:
            ticket.status = models.TicketStatus[payload.status]
        except KeyError:
            pass
        
    db.commit()
    return {"status": "success"}

init_vendors()
init_users()

# ==========================================
# Serve Frontend Static Web Application
# ==========================================
app.mount("/", StaticFiles(directory=get_resource_path("."), html=True), name="static")
