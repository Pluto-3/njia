"""RouteRequest input validation — needs only pydantic."""
import pytest
from pydantic import ValidationError

from app.schemas.route import RouteRequest

BASE = {"origin": "Dar es Salaam", "destination": "Dodoma", "departure_date": "2027-07-15"}


def make(**over):
    return RouteRequest(**{**BASE, **over})


def test_valid_request_passes_and_strips_whitespace():
    r = make(origin="  Dar es Salaam  ")
    assert r.origin == "Dar es Salaam"


@pytest.mark.parametrize("bad", ["", "   ", "x", "a" * 201])
@pytest.mark.parametrize("field", ["origin", "destination"])
def test_place_names_must_be_non_blank_and_bounded(field, bad):
    with pytest.raises(ValidationError):
        make(**{field: bad})


@pytest.mark.parametrize("dest", ["Dar es Salaam", "dar es salaam", "  DAR  es   Salaam "])
def test_origin_and_destination_must_differ(dest):
    with pytest.raises(ValidationError, match="must be different"):
        make(destination=dest)


@pytest.mark.parametrize("n", [-1, 4])
def test_alternatives_out_of_range_rejected(n):
    with pytest.raises(ValidationError):
        make(alternatives=n)


def test_unknown_truck_class_rejected():
    with pytest.raises(ValidationError):
        make(truck_class="pickup")
