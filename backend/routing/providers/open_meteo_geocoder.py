"""Place search via Open-Meteo Geocoding (GeoNames data, no API key).

It matches place names only, so "Denver, CO" is searched as "Denver" and the
part after the comma ranks results by state / country.
"""

from __future__ import annotations

from typing import Any

import httpx

from .base import Place, ProviderError

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "District of Columbia",
}  # fmt: skip
STATE_ABBR = {v: k for k, v in US_STATES.items()}


class OpenMeteoGeocoder:
    def __init__(self, client: httpx.Client, base_url: str) -> None:
        self.client = client
        self.base_url = base_url.rstrip("/")

    def suggest(self, query: str, limit: int = 6) -> list[Place]:
        name, _, qualifier = (s.strip() for s in query.partition(","))
        if len(name) < 2:
            return []
        try:
            resp = self.client.get(
                f"{self.base_url}/v1/search",
                params={
                    "name": name,
                    "count": 20 if qualifier else limit,
                    "language": "en",
                    "format": "json",
                },
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError("Place search is unavailable right now.") from exc

        results: list[dict[str, Any]] = resp.json().get("results") or []
        if qualifier:
            results = [r for r in results if _matches(r, qualifier)] or results
        return [Place(label=_label(r), lat=r["latitude"], lon=r["longitude"]) for r in results[:limit]]


def _matches(r: dict[str, Any], qualifier: str) -> bool:
    q = qualifier.lower()
    admin1 = (r.get("admin1") or "").lower()
    state_name = US_STATES.get(qualifier.upper(), "").lower()
    return (
        admin1.startswith(q)
        or (bool(state_name) and admin1 == state_name)
        or (r.get("country") or "").lower().startswith(q)
        or (r.get("country_code") or "").lower() == q
    )


def _label(r: dict[str, Any]) -> str:
    admin1 = r.get("admin1")
    if r.get("country_code") == "US" and admin1 in STATE_ABBR:
        return f"{r['name']}, {STATE_ABBR[admin1]}, USA"
    return ", ".join(x for x in (r["name"], admin1, r.get("country")) if x)
