"""Small offline gazetteer: maps free-text locations to Adzuna countries and a scope.

It only needs to cover the locations people commonly type into a hiring request.
Anything it does not recognise is reported as `unknown`, which makes the agent ask
for the country instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

# Countries supported by the Adzuna API, with the currency their salaries are quoted in.
ADZUNA_COUNTRIES: dict[str, tuple[str, str]] = {
    "at": ("Austria", "EUR"),
    "au": ("Australia", "AUD"),
    "be": ("Belgium", "EUR"),
    "br": ("Brazil", "BRL"),
    "ca": ("Canada", "CAD"),
    "ch": ("Switzerland", "CHF"),
    "de": ("Germany", "EUR"),
    "es": ("Spain", "EUR"),
    "fr": ("France", "EUR"),
    "gb": ("United Kingdom", "GBP"),
    "in": ("India", "INR"),
    "it": ("Italy", "EUR"),
    "mx": ("Mexico", "MXN"),
    "nl": ("Netherlands", "EUR"),
    "nz": ("New Zealand", "NZD"),
    "pl": ("Poland", "PLN"),
    "sg": ("Singapore", "SGD"),
    "us": ("United States", "USD"),
    "za": ("South Africa", "ZAR"),
}

_COUNTRY_ALIASES: dict[str, str] = {
    "austria": "at",
    "australia": "au",
    "belgium": "be",
    "brazil": "br",
    "canada": "ca",
    "switzerland": "ch",
    "germany": "de",
    "spain": "es",
    "france": "fr",
    "uk": "gb",
    "united kingdom": "gb",
    "great britain": "gb",
    "britain": "gb",
    "england": "gb",
    "scotland": "gb",
    "wales": "gb",
    "india": "in",
    "italy": "it",
    "mexico": "mx",
    "netherlands": "nl",
    "holland": "nl",
    "new zealand": "nz",
    "poland": "pl",
    "singapore": "sg",
    "usa": "us",
    "us": "us",
    "u.s.": "us",
    "united states": "us",
    "united states of america": "us",
    "america": "us",
    "south africa": "za",
}

_US_STATES: dict[str, str] = {
    "alabama": "AL",
    "alaska": "AK",
    "arizona": "AZ",
    "arkansas": "AR",
    "california": "CA",
    "colorado": "CO",
    "connecticut": "CT",
    "delaware": "DE",
    "florida": "FL",
    "georgia": "GA",
    "hawaii": "HI",
    "idaho": "ID",
    "illinois": "IL",
    "indiana": "IN",
    "iowa": "IA",
    "kansas": "KS",
    "kentucky": "KY",
    "louisiana": "LA",
    "maine": "ME",
    "maryland": "MD",
    "massachusetts": "MA",
    "michigan": "MI",
    "minnesota": "MN",
    "mississippi": "MS",
    "missouri": "MO",
    "montana": "MT",
    "nebraska": "NE",
    "nevada": "NV",
    "new hampshire": "NH",
    "new jersey": "NJ",
    "new mexico": "NM",
    "new york state": "NY",
    "north carolina": "NC",
    "north dakota": "ND",
    "ohio": "OH",
    "oklahoma": "OK",
    "oregon": "OR",
    "pennsylvania": "PA",
    "rhode island": "RI",
    "south carolina": "SC",
    "south dakota": "SD",
    "tennessee": "TN",
    "texas": "TX",
    "utah": "UT",
    "vermont": "VT",
    "virginia": "VA",
    "washington state": "WA",
    "west virginia": "WV",
    "wisconsin": "WI",
    "wyoming": "WY",
}
_US_ABBR_TO_STATE = {abbr: name for name, abbr in _US_STATES.items()}

_OTHER_REGIONS: dict[str, tuple[str, str]] = {
    # region alias -> (canonical region, country)
    "karnataka": ("Karnataka", "in"),
    "maharashtra": ("Maharashtra", "in"),
    "tamil nadu": ("Tamil Nadu", "in"),
    "telangana": ("Telangana", "in"),
    "kerala": ("Kerala", "in"),
    "gujarat": ("Gujarat", "in"),
    "west bengal": ("West Bengal", "in"),
    "uttar pradesh": ("Uttar Pradesh", "in"),
    "haryana": ("Haryana", "in"),
    "rajasthan": ("Rajasthan", "in"),
    "ncr": ("Delhi NCR", "in"),
    "delhi ncr": ("Delhi NCR", "in"),
    "ontario": ("Ontario", "ca"),
    "british columbia": ("British Columbia", "ca"),
    "quebec": ("Quebec", "ca"),
    "new south wales": ("New South Wales", "au"),
    "victoria": ("Victoria", "au"),
    "queensland": ("Queensland", "au"),
    "bavaria": ("Bavaria", "de"),
}

# city alias -> (canonical city, country, region)
_CITIES: dict[str, tuple[str, str, str]] = {}


def _add_cities(country: str, rows: list[tuple[str, str, list[str]]]) -> None:
    for canonical, region, aliases in rows:
        for alias in [canonical.lower(), *aliases]:
            _CITIES[alias] = (canonical, country, region)


_add_cities(
    "in",
    [
        ("Bangalore", "Karnataka", ["bengaluru", "blr"]),
        ("Mysore", "Karnataka", ["mysuru"]),
        ("Mumbai", "Maharashtra", ["bombay"]),
        ("Pune", "Maharashtra", []),
        ("Nagpur", "Maharashtra", []),
        ("Delhi", "Delhi NCR", ["new delhi"]),
        ("Gurgaon", "Delhi NCR", ["gurugram"]),
        ("Noida", "Delhi NCR", []),
        ("Hyderabad", "Telangana", []),
        ("Chennai", "Tamil Nadu", ["madras"]),
        ("Coimbatore", "Tamil Nadu", []),
        ("Kolkata", "West Bengal", ["calcutta"]),
        ("Ahmedabad", "Gujarat", []),
        ("Surat", "Gujarat", []),
        ("Jaipur", "Rajasthan", []),
        ("Kochi", "Kerala", ["cochin"]),
        ("Thiruvananthapuram", "Kerala", ["trivandrum"]),
        ("Chandigarh", "Chandigarh", []),
        ("Indore", "Madhya Pradesh", []),
        ("Lucknow", "Uttar Pradesh", []),
        ("Bhubaneswar", "Odisha", []),
        ("Shimla", "Himachal Pradesh", []),
    ],
)
_add_cities(
    "us",
    [
        ("Austin", "Texas", []),
        ("Dallas", "Texas", []),
        ("Houston", "Texas", []),
        ("San Antonio", "Texas", []),
        ("Fort Worth", "Texas", []),
        ("El Paso", "Texas", []),
        ("New York", "New York", ["nyc", "new york city", "manhattan"]),
        ("San Francisco", "California", ["sf"]),
        ("San Jose", "California", []),
        ("Los Angeles", "California", []),
        ("San Diego", "California", []),
        ("Seattle", "Washington", []),
        ("Boston", "Massachusetts", []),
        ("Chicago", "Illinois", []),
        ("Atlanta", "Georgia", []),
        ("Denver", "Colorado", []),
        ("Miami", "Florida", []),
        ("Phoenix", "Arizona", []),
        ("Washington, DC", "District of Columbia", ["washington dc", "washington d.c.", "dc"]),
        ("Philadelphia", "Pennsylvania", []),
        ("Pittsburgh", "Pennsylvania", []),
        ("Raleigh", "North Carolina", []),
        ("Charlotte", "North Carolina", []),
        ("Nashville", "Tennessee", []),
        ("Detroit", "Michigan", []),
        ("Minneapolis", "Minnesota", []),
    ],
)
_add_cities(
    "gb",
    [
        ("London", "England", []),
        ("Manchester", "England", []),
        ("Leeds", "England", []),
        ("Bristol", "England", []),
        ("Oxford", "England", []),
        ("Liverpool", "England", []),
        ("Edinburgh", "Scotland", []),
        ("Glasgow", "Scotland", []),
        ("Belfast", "Northern Ireland", []),
    ],
)
_add_cities(
    "ca",
    [("Toronto", "Ontario", []), ("Vancouver", "British Columbia", []), ("Montreal", "Quebec", [])],
)
_add_cities(
    "au",
    [
        ("Sydney", "New South Wales", []),
        ("Melbourne", "Victoria", []),
        ("Brisbane", "Queensland", []),
    ],
)
_add_cities(
    "de",
    [
        ("Berlin", "Berlin", []),
        ("Munich", "Bavaria", ["münchen"]),
        ("Hamburg", "Hamburg", []),
        ("Frankfurt", "Hesse", []),
    ],
)
_add_cities("fr", [("Paris", "Ile-de-France", []), ("Lyon", "Auvergne-Rhone-Alpes", [])])
_add_cities("nl", [("Amsterdam", "North Holland", []), ("Rotterdam", "South Holland", [])])
_add_cities("es", [("Madrid", "Madrid", []), ("Barcelona", "Catalonia", [])])
_add_cities("it", [("Milan", "Lombardy", ["milano"]), ("Rome", "Lazio", ["roma"])])
_add_cities("ch", [("Zurich", "Zurich", ["zürich"]), ("Geneva", "Geneva", [])])
_add_cities("at", [("Vienna", "Vienna", ["wien"])])
_add_cities("be", [("Brussels", "Brussels", [])])
_add_cities("pl", [("Warsaw", "Masovia", []), ("Krakow", "Lesser Poland", ["kraków"])])
_add_cities("br", [("Sao Paulo", "Sao Paulo", ["são paulo"])])
_add_cities("mx", [("Mexico City", "CDMX", [])])
_add_cities("za", [("Johannesburg", "Gauteng", []), ("Cape Town", "Western Cape", [])])
_add_cities("nz", [("Auckland", "Auckland", []), ("Wellington", "Wellington", [])])
_add_cities("sg", [("Singapore", "Singapore", [])])

# Place names that exist in more than one supported country/state.
_AMBIGUOUS_CITIES: dict[str, list[tuple[str, str, str]]] = {
    "cambridge": [("Cambridge", "gb", "England"), ("Cambridge", "us", "Massachusetts")],
    "birmingham": [("Birmingham", "gb", "England"), ("Birmingham", "us", "Alabama")],
    "portland": [("Portland", "us", "Oregon"), ("Portland", "us", "Maine")],
}

_SCOPE_WORDS = re.compile(
    r"\b(all of|anywhere in|across|entire|whole|statewide|state-wide|state wide|"
    r"the state of|state of|throughout)\b",
    re.IGNORECASE,
)
_REMOTE_WORDS = re.compile(r"\b(remote|anywhere|work from home|wfh)\b", re.IGNORECASE)

LocationKind = Literal["city", "region", "country", "remote", "unknown"]


@dataclass(frozen=True)
class LocationResolution:
    kind: LocationKind
    canonical: str
    country_code: str | None = None
    region: str | None = None
    explicit_scope: bool = False
    alternatives: tuple[str, ...] = field(default_factory=tuple)

    @property
    def label(self) -> str:
        country = country_name(self.country_code) if self.country_code else None
        if self.kind == "country" or not country:
            return self.canonical
        if self.kind == "city" and self.region and self.region != self.canonical:
            return f"{self.canonical}, {self.region}, {country}"
        return f"{self.canonical}, {country}"


def country_name(code: str | None) -> str | None:
    return ADZUNA_COUNTRIES[code][0] if code in ADZUNA_COUNTRIES else None


def currency_for(code: str | None) -> str | None:
    return ADZUNA_COUNTRIES[code][1] if code in ADZUNA_COUNTRIES else None


def resolve_country(text: str) -> str | None:
    key = _norm(text)
    if key in ADZUNA_COUNTRIES:
        return key
    return _COUNTRY_ALIASES.get(key)


def cities_in_region(country_code: str, region: str, limit: int = 3) -> list[str]:
    seen: list[str] = []
    for canonical, country, city_region in _CITIES.values():
        if country == country_code and city_region == region and canonical not in seen:
            seen.append(canonical)
    return seen[:limit]


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s.,'-]", " ", text.lower()).split()).strip(" ,.")


def _resolve_region(key: str) -> tuple[str, str] | None:
    if key in _US_STATES:
        return _US_STATES_CANONICAL[key], "us"
    if key in ("new york", "washington"):
        return None  # handled as cities; states need the explicit "state" suffix
    if key.upper() in _US_ABBR_TO_STATE and len(key) == 2:
        return _US_STATES_CANONICAL[_US_ABBR_TO_STATE[key.upper()]], "us"
    if key in _OTHER_REGIONS:
        return _OTHER_REGIONS[key]
    return None


_US_STATES_CANONICAL = {name: name.removesuffix(" state").title() for name in _US_STATES}


def resolve_location(text: str) -> LocationResolution:
    """Resolve free text such as 'Bangalore', 'Austin, TX' or 'all of Texas'."""
    raw = text.strip()
    explicit_scope = bool(_SCOPE_WORDS.search(raw))
    cleaned = _norm(_SCOPE_WORDS.sub(" ", raw))
    if not cleaned:
        return LocationResolution(kind="unknown", canonical=raw)

    if _REMOTE_WORDS.search(cleaned):
        rest = _norm(_REMOTE_WORDS.sub(" ", cleaned).replace("(", " ").replace(")", " "))
        country = resolve_country(rest) if rest else None
        if country:
            return LocationResolution(
                kind="country",
                canonical=country_name(country) or rest,
                country_code=country,
                explicit_scope=True,
            )
        return LocationResolution(kind="remote", canonical="Remote")

    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    head, hints = parts[0], parts[1:]
    hint_country = next((resolve_country(h) for h in hints if resolve_country(h)), None)
    hint_region = next((_resolve_region(h) for h in hints if _resolve_region(h)), None)

    country = resolve_country(cleaned) or (resolve_country(head) if not hints else None)
    if country:
        return LocationResolution(
            kind="country",
            canonical=country_name(country) or head,
            country_code=country,
            explicit_scope=True,
        )

    if head in _AMBIGUOUS_CITIES:
        options = _AMBIGUOUS_CITIES[head]
        if hint_region or hint_country:
            for canonical, ctry, region in options:
                if (hint_region and hint_region[0] == region) or (
                    hint_country and hint_country == ctry and not hint_region
                ):
                    return LocationResolution("city", canonical, ctry, region, explicit_scope)
        labels = tuple(f"{c}, {r}, {country_name(ctry)}" for c, ctry, r in options)
        return LocationResolution(kind="unknown", canonical=raw, alternatives=labels)

    if head in _CITIES:
        canonical, ctry, region = _CITIES[head]
        return LocationResolution("city", canonical, ctry, region, explicit_scope)
    if cleaned in _CITIES:
        canonical, ctry, region = _CITIES[cleaned]
        return LocationResolution("city", canonical, ctry, region, explicit_scope)

    region = _resolve_region(head)
    if region:
        return LocationResolution(
            kind="region",
            canonical=region[0],
            country_code=region[1],
            region=region[0],
            explicit_scope=explicit_scope,
        )

    # Unknown place: keep the user's spelling and use any country hint they gave.
    if hint_country or hint_region:
        ctry = hint_country or (hint_region[1] if hint_region else None)
        return LocationResolution(
            kind="city",
            canonical=raw.split(",")[0].strip().title(),
            country_code=ctry,
            region=hint_region[0] if hint_region else None,
            explicit_scope=explicit_scope,
        )
    return LocationResolution(kind="unknown", canonical=raw)
