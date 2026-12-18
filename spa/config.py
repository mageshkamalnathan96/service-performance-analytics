"""Paths and shared settings."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
CLEAN = DATA / "clean"
OUT = ROOT / "output"
POWERBI = ROOT / "powerbi" / "data"
DB_PATH = DATA / "warehouse.duckdb"

START = "2025-07-01"
END = "2026-11-30"

# Fictional digital services. service_standard_days is the published time-to-decision standard.
SERVICES = [
    {"service_code": "DLR", "service_name": "Driver Licence Renewal", "ministry": "Transportation",
     "service_standard_days": 3, "daily_volume": 260, "base_online_share": 0.62},
    {"service_code": "BRG", "service_name": "Business Name Registration", "ministry": "Service Delivery",
     "service_standard_days": 5, "daily_volume": 90, "base_online_share": 0.71},
    {"service_code": "SAA", "service_name": "Student Aid Application", "ministry": "Advanced Education",
     "service_standard_days": 15, "daily_volume": 120, "base_online_share": 0.83},
    {"service_code": "CRS", "service_name": "Campground Reservation", "ministry": "Parks",
     "service_standard_days": 1, "daily_volume": 150, "base_online_share": 0.88},
]
# Known non-release events (from the operations calendar). Release-impact analysis will not use a
# service as a control, or test a placebo, while one of these is going on.
EVENTS = [
    {"service_code": "SAA", "start": "2025-08-01", "end": "2025-09-30", "event": "Fall intake backlog"},
    {"service_code": "SAA", "start": "2026-08-01", "end": "2026-09-30", "event": "Fall intake backlog"},
]
CHANNELS = ["online", "phone", "in_person"]


def load_kpis():
    with open(ROOT / "kpis.yml") as f:
        return yaml.safe_load(f)["kpis"]


def ensure_dirs():
    for p in (RAW, CLEAN, OUT, POWERBI):
        p.mkdir(parents=True, exist_ok=True)
