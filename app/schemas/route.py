from pydantic import BaseModel, Field
from typing import Literal, Optional
from datetime import date


class RouteRequest(BaseModel):
    origin: str = Field(..., examples=["Dar es Salaam Port, Tanzania"])
    destination: str = Field(..., examples=["Kigali, Rwanda"])
    truck_class: Literal["rigid", "semi", "tanker"] = "semi"
    cargo_type: Literal["dry_goods", "perishable", "fuel", "construction"] = "dry_goods"
    departure_date: date
    alternatives: int = Field(default=1, ge=0, le=3)
    language: Literal["en", "sw"] = "en"


class Waypoint(BaseModel):
    lat: float
    lng: float
    name: str
    name_sw: Optional[str] = None
    road_quality_score: float = Field(..., ge=0.0, le=1.0)


class Checkpoint(BaseModel):
    name: str
    lat: float
    lng: float
    avg_wait_hours: float
    note: Optional[str] = None


class RiskFlag(BaseModel):
    segment: str
    type: Literal["flood_zone", "poor_road", "weighbridge", "seasonal_closure"]
    severity: Literal["low", "moderate", "high", "critical"]
    description: Optional[str] = None


class RouteOption(BaseModel):
    waypoints: list[Waypoint]
    distance_km: float
    optimized_for: Literal["time", "cost", "road_quality"]


class Estimates(BaseModel):
    transit_hours_min: float
    transit_hours_max: float
    fuel_litres: float
    fuel_cost_tzs: float


class SeasonInfo(BaseModel):
    name: str
    risk_level: Literal["low", "moderate", "high", "critical"]


class Meta(BaseModel):
    data_freshness: str
    engine_version: str = "1.0.0"


class RouteResponse(BaseModel):
    route: RouteOption
    alternatives: list[RouteOption] = []
    estimates: Estimates
    checkpoints: list[Checkpoint] = []
    risks: list[RiskFlag] = []
    season: SeasonInfo
    meta: Meta
