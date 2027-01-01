from pydantic import AfterValidator, BaseModel, Field, WithJsonSchema, model_validator
from pydantic_core import PydanticCustomError
from typing import Annotated, Literal, Optional
from datetime import date


def _place_name(value: str) -> str:
    """Place names can be forwarded to Nominatim: strip whitespace and bound the
    length so empty, whitespace-only or megabyte-sized strings are rejected here
    (422) instead of becoming an upstream call."""
    value = value.strip()
    if len(value) < 2:
        raise PydanticCustomError("string_too_short", "Type a place name, at least 2 letters.")
    if len(value) > 200:
        raise PydanticCustomError("string_too_long", "That place name is too long. Use 200 letters or fewer.")
    return value


PlaceName = Annotated[
    str, AfterValidator(_place_name), WithJsonSchema({"type": "string", "minLength": 2, "maxLength": 200})
]


class RouteRequest(BaseModel):
    origin: PlaceName = Field(..., examples=["Dar es Salaam Port, Tanzania"])
    destination: PlaceName = Field(..., examples=["Kampala, Uganda"])
    truck_class: Literal["rigid", "semi", "tanker"] = "semi"
    cargo_type: Literal["dry_goods", "perishable", "fuel", "construction"] = Field(
        default="dry_goods", description="Accepted but not used yet: it does not change the answer."
    )
    departure_date: date = Field(..., description="Today or later, up to a year ahead.")
    alternatives: int = Field(default=1, ge=0, le=3, description="The most other routes to return.")
    language: Literal["en", "sw"] = "en"

    @model_validator(mode="after")
    def _distinct_endpoints(self):
        if " ".join(self.origin.casefold().split()) == " ".join(self.destination.casefold().split()):
            # PydanticCustomError keeps a plain-string message in the 422 body
            # (no exception object in the error ctx for FastAPI to serialise).
            raise PydanticCustomError(
                "same_place", "origin and destination must be different places"
            )
        return self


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
    avg_wait_hours: Optional[float] = Field(description="Null when the wait is not known.")
    note: Optional[str] = None
    crossed: bool = Field(
        default=True, description="False for a post the trip starts or ends at without crossing the border."
    )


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
    border_wait_hours: float = Field(description="Known waits at the borders this route crosses.")
    border_waits_unknown: int = Field(description="Borders crossed whose wait is not known, so not counted.")
    total_hours_min: float = Field(description="Driving and known border waits. Rest stops are not included.")
    total_hours_max: float


class RoutePlace(BaseModel):
    query: str
    name: str = Field(description="The place the query was read as.")
    lat: float
    lng: float
    notice: Optional[str] = None


class AlternativeRoute(RouteOption):
    estimates: Estimates
    checkpoints: list[Checkpoint] = []


class Notice(BaseModel):
    code: Literal["cargo_not_used", "no_alternatives", "alternatives_not_checked"]
    message: str


class SeasonInfo(BaseModel):
    name: str
    risk_level: Literal["low", "moderate", "high", "critical"]
    warning: Optional[str] = None


class Meta(BaseModel):
    data_freshness: str
    engine_version: str = "1.0.0"


class RouteResponse(BaseModel):
    origin: RoutePlace
    destination: RoutePlace
    route: RouteOption
    alternatives: list[AlternativeRoute] = []
    estimates: Estimates
    checkpoints: list[Checkpoint] = []
    risks: list[RiskFlag] = []
    season: SeasonInfo
    notices: list[Notice] = []
    meta: Meta
