"""Every sentence a customer can be shown by the API, in English and Kiswahili."""
COUNTRIES = {
    "en": {"TZ": "Tanzania", "KE": "Kenya", "UG": "Uganda"},
    "sw": {"TZ": "Tanzania", "KE": "Kenya", "UG": "Uganda"},
}

SIDES = {
    "en": {"origin": "Origin", "destination": "Destination"},
    "sw": {"origin": "Mahali pa kuanzia", "destination": "Mahali pa kufika"},
}

TEXT = {
    "en": {
        "not_found": "{side}: could not find '{query}' in Tanzania, Kenya or Uganda.",
        "outside": "{side}: '{query}' is {name}, which is outside the area Njia covers (Tanzania, Kenya and Uganda).",
        "namesake": " If you meant the smaller {query} in {country}, type '{query}, {country}'.",
        "area": "{side}: '{query}' is a large area, not a town ({name}). Type a town in it.",
        "island": "{side}: '{query}' is an island. The truck needs a ferry to reach it, and Njia does not plan ferries.",
        "outside_point": "{side}: the point {name} is not in Tanzania, Kenya or Uganda.",
        "did_you_mean": " Did you mean {names}?",
        "or": " or ",
        "too_far": "{side} is too far from the road network: {km} km to the nearest road (limit {limit} km). "
                   "Njia currently covers Tanzania, Kenya and Uganda.",
        "read_as": " '{query}' was read as {name}.",
        "same_place": "Origin and destination are the same place ({name}).",
        "same_point": "Origin and destination resolve to the same point on the road network.",
        "no_route": "No route found by road between {origin} and {destination}. "
                    "If one of them is on an island, the truck needs a ferry, and Njia does not plan ferries.",
        "no_route_backup": "No route found between {origin} and {destination}. The backup route engine answered, and it "
                           "can miss long or roundabout routes. Try again shortly.",
        "geocoder_down": "Geocoding service is unavailable. Please retry shortly.",
        "date_past": "The departure date {date} has already passed.",
        "date_far": "The departure date {date} is more than a year away.",
        "season_moderate": "Rain is likely on this date. Njia does not add time for rain, so allow extra.",
        "season_high": "Heavy rain season. Roads can flood or close. Njia does not add time for rain, so allow extra "
                       "and check the road before leaving.",
        "cargo_not_used": "Cargo type is not used yet. It does not change the route, the time or the fuel.",
        "no_alternatives": "No other sensible route was found.",
        "alternatives_not_checked": "Other routes could not be checked just now.",
        "similar_town": "'{query}' was read as {name}, a small place. Did you mean {other}?",
        "several_towns": "There is more than one {query}: {others}. The route uses {name}. "
                         "For another, type its name and district, or its coordinates.",
        "both_sides": "{query} is on both sides of the border. The route uses {name}. For the other side, type '{other}'.",
        "approximate": "'{query}' was not found exactly. The route uses {name}.",
        "approximate_district": "'{query}' was only found as a district, so the route uses the middle of it. "
                                "Type a town for a better answer.",
        "unlisted_border": "Border crossing not in Njia's list ({from_} to {to})",
    },
    "sw": {
        "not_found": "{side}: '{query}' haipatikani Tanzania, Kenya wala Uganda.",
        "outside": "{side}: '{query}' ni {name}, nje ya eneo la Njia (Tanzania, Kenya na Uganda).",
        "namesake": " Kama ulimaanisha {query} ndogo iliyopo {country}, andika '{query}, {country}'.",
        "area": "{side}: '{query}' ni eneo kubwa, si mji ({name}). Andika mji uliopo ndani yake.",
        "island": "{side}: '{query}' ni kisiwa. Lori linahitaji kivuko kufika huko, na Njia haipangi safari za kivuko.",
        "outside_point": "{side}: {name} haiko Tanzania, Kenya wala Uganda.",
        "did_you_mean": " Je, ulimaanisha {names}?",
        "or": " au ",
        "too_far": "{side} pako mbali sana na barabara: km {km} hadi barabara ya karibu zaidi (kikomo ni km {limit}). "
                   "Kwa sasa Njia inahudumia Tanzania, Kenya na Uganda.",
        "read_as": " '{query}' imetambuliwa kama {name}.",
        "same_place": "Mahali pa kuanzia na pa kufika ni sehemu moja ({name}).",
        "same_point": "Mahali pa kuanzia na pa kufika pako kwenye sehemu moja ya barabara.",
        "no_route": "Hakuna njia ya barabara kati ya {origin} na {destination}. "
                    "Kama mojawapo iko kisiwani, lori linahitaji kivuko, na Njia haipangi safari za kivuko.",
        "no_route_backup": "Hakuna njia iliyopatikana kati ya {origin} na {destination}. Jibu limetoka kwenye mfumo wa "
                           "akiba, ambao unaweza kukosa njia ndefu au za kuzunguka. Jaribu tena baada ya muda mfupi.",
        "geocoder_down": "Huduma ya kutafuta maeneo haipatikani kwa sasa. Jaribu tena baada ya muda mfupi.",
        "date_past": "Tarehe ya kuondoka {date} imeshapita.",
        "date_far": "Tarehe ya kuondoka {date} ni zaidi ya mwaka mmoja kuanzia leo.",
        "season_moderate": "Kuna uwezekano wa mvua tarehe hii. Njia haiongezi muda kwa sababu ya mvua, "
                           "hivyo jipe muda wa ziada.",
        "season_high": "Msimu wa mvua kubwa. Barabara zinaweza kufurika au kufungwa. Njia haiongezi muda kwa sababu "
                       "ya mvua, hivyo jipe muda wa ziada na uulize hali ya barabara kabla ya kuondoka.",
        "cargo_not_used": "Aina ya mzigo bado haitumiki. Haibadilishi njia, muda wala mafuta.",
        "no_alternatives": "Hakuna njia nyingine inayofaa iliyopatikana.",
        "alternatives_not_checked": "Njia nyingine hazikuweza kuangaliwa kwa sasa.",
        "similar_town": "'{query}' imetambuliwa kama {name}, sehemu ndogo. Je, ulimaanisha {other}?",
        "several_towns": "Kuna zaidi ya {query} moja: {others}. Njia imetumia {name}. "
                         "Ili kupata nyingine, andika jina lake na wilaya yake, au latitudo na longitudo zake.",
        "both_sides": "{query} iko pande zote mbili za mpaka. Njia imetumia {name}. Kama unataka upande mwingine, andika '{other}'.",
        "approximate": "'{query}' haikupatikana moja kwa moja. Njia imetumia {name}.",
        "approximate_district": "'{query}' imepatikana kama wilaya tu, hivyo Njia imetumia katikati ya wilaya. "
                                "Andika mji ili upate jibu sahihi zaidi.",
        "unlisted_border": "Mpaka usio kwenye orodha ya Njia ({from_} kwenda {to})",
    },
}


# Pydantic's error types, for bodies that ask for Kiswahili. English keeps the original text.
INVALID_SW = {
    "string_too_short": "Andika jina la mahali, angalau herufi 2.",
    "string_too_long": "Jina la mahali ni refu mno. Tumia herufi 200 au pungufu.",
    "same_place": "Mahali pa kuanzia na pa kufika lazima pawe tofauti.",
    "missing": "Taarifa hii inahitajika.",
    "date_from_datetime_parsing": "Tarehe si sahihi. Tumia muundo huu: 2027-01-31.",
    "date_parsing": "Tarehe si sahihi. Tumia muundo huu: 2027-01-31.",
}
INVALID_SW_OTHER = "Taarifa hii si sahihi."


def say(code: str, lang: str = "en", **params) -> str:
    return TEXT[lang][code].format(**params)


class RouteProblem(ValueError):
    """Something about the request stops a route. Carries a code and its values
    so the sentence can be written in the customer's language."""

    def __init__(self, code: str, side: str | None = None, suggestions: tuple[str, ...] = (), **params):
        self.code = code
        self.side = side
        self.suggestions = suggestions
        self.params = params
        super().__init__(code)

    def text(self, lang: str = "en") -> str:
        params = {k: v.label(lang) if hasattr(v, "label") else v for k, v in self.params.items()}
        if self.side:
            params["side"] = SIDES[lang][self.side]
        out = say(self.code, lang, **params)
        if self.code == "too_far" and "name" in params:
            out += say("read_as", lang, **params)
        if self.code == "outside" and params.get("country"):
            out += say("namesake", lang, query=params["query"], country=COUNTRIES[lang][params["country"]])
        if self.suggestions:
            out += say("did_you_mean", lang, names=say("or", lang).join(self.suggestions))
        return out

    def __str__(self) -> str:
        return self.text("en")
