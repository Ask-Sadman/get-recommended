"""Check structured data (JSON-LD) against Google's rules and the words on the page."""
import json
import re
from collections import deque

from .page import squash

LOCAL = {"LocalBusiness", "Plumber", "Electrician", "HVACBusiness", "RoofingContractor", "GeneralContractor", "Locksmith",
         "HousePainter", "MovingCompany", "HomeAndConstructionBusiness", "Restaurant", "Bakery", "CafeOrCoffeeShop",
         "BarOrPub", "FoodEstablishment", "FastFoodRestaurant", "Dentist", "Physician", "MedicalBusiness", "MedicalClinic",
         "Optician", "Pharmacy", "VeterinaryCare", "LegalService", "Attorney", "Notary", "AccountingService",
         "FinancialService", "InsuranceAgency", "RealEstateAgent", "Store", "ClothingStore", "Florist", "BookStore",
         "FurnitureStore", "JewelryStore", "GroceryStore", "AutoRepair", "AutoDealer", "AutomotiveBusiness", "GasStation",
         "HairSalon", "BeautySalon", "NailSalon", "DaySpa", "HealthAndBeautyBusiness", "HealthClub", "ExerciseGym",
         "SportsActivityLocation", "Hotel", "LodgingBusiness", "BedAndBreakfast", "ChildCare", "DryCleaningOrLaundry",
         "EntertainmentBusiness", "ProfessionalService", "TravelAgency", "AnimalShelter", "SelfStorage"}
BUSINESS = LOCAL | {"Organization", "Corporation", "OnlineBusiness", "OnlineStore", "NGO", "EducationalOrganization"}
GOOGLE = "https://developers.google.com/search/docs/appearance/structured-data/"
MAX_ITEMS = 200
MAX_STEPS = 5000
# Schema.org has too many business types to list them all. These endings cover most of the rest.
BUSINESS_ENDING = re.compile(r"(Store|Shop|Business|Service|Organization|Agency|Clinic|Salon|Restaurant|Contractor|"
                             r"Parlor|Club|Office|Repair|Hospital|School|Company|Practice|Studio|Museum|Hotel)$")


def items_in(data):
    """List every top-level item, including those inside @graph."""
    waiting, found, steps = deque([data]), [], 0
    while waiting and len(found) < MAX_ITEMS and steps < MAX_STEPS:
        value, steps = waiting.popleft(), steps + 1
        if isinstance(value, dict):
            if "@type" in value:
                found.append(value)
            value = value.get("@graph")
        if isinstance(value, list):
            waiting.extendleft(reversed(value[:MAX_ITEMS]))
    return found


def types_inside(item):
    """List the types of the items inside this one, such as an article's publisher."""
    waiting, found, steps = deque(item.values()), [], 0
    while waiting and steps < MAX_STEPS:
        value, steps = waiting.popleft(), steps + 1
        if isinstance(value, dict):
            found += types_of(value)
            value = list(value.values())
        if isinstance(value, list):
            waiting.extend(value[:MAX_ITEMS])
    return found


def is_described(types):
    """True when the types cover a person, business or organization."""
    return any(name in BUSINESS or name in ("Person", "ProfilePage") or BUSINESS_ENDING.search(name) for name in types)


def types_of(item):
    value = item.get("@type")
    names = value if isinstance(value, list) else [value]
    return [re.split(r"[/#:]", name)[-1] for name in names if isinstance(name, str)]


def plain(text):
    return squash(text.replace("\u2019", "'").replace("\u2018", "'")).casefold()


def has_name(name, text):
    """Look for a whole name, so "Ace" is not found in "replace"."""
    name = plain(name)
    return bool(name) and bool(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", plain(text)))


def digits(text):
    return re.sub(r"\D", "", text)


def check(blocks, text, phones):
    types, inside, problems = [], [], []

    def problem(kind, detail, page):
        problems.append({"id": kind, "detail": detail, "source": GOOGLE + page})

    for block in blocks:
        try:
            data = json.loads(block)
        except (ValueError, RecursionError):
            problem("schema-broken", "One JSON-LD block has an error that stops it from being read.",
                    "intro-structured-data")
            continue
        for item in items_in(data):
            names = types_of(item)
            types += [name for name in names if name not in types]
            inside += [name for name in types_inside(item) if name not in inside][:MAX_ITEMS]
            kinds = set(names)
            if kinds & LOCAL:
                missing = [key for key in ("name", "address") if not item.get(key)]
                if missing:
                    problem("schema-missing", "%s is missing: %s." % (names[0], ", ".join(missing)), "local-business")
            if "Product" in kinds:
                missing = [] if item.get("name") else ["name"]
                if not any(item.get(key) for key in ("offers", "review", "aggregateRating")):
                    missing.append("one of offers, review or aggregateRating")
                if missing:
                    problem("schema-missing", "Product is missing: %s." % ", ".join(missing), "product-snippet")
            if kinds & BUSINESS:
                _check_business(item, names, text, phones, problem)
    return {"types": types, "inside": inside, "problems": problems}


def _check_business(item, names, text, phones, problem):
    name, phone = item.get("name"), item.get("telephone")
    if isinstance(name, str) and name.strip() and plain(name) not in plain(text):
        problem("schema-mismatch", "The %s name \"%s\" is not in the words on this page." % (names[0], squash(name)[:80]),
                "sd-policies")
    if isinstance(phone, str) and len(digits(phone)) >= 7:
        # Only the last 7 digits are compared, because country codes and a leading 0 come and go.
        if digits(phone)[-7:] not in digits(text) + " " + " ".join(map(digits, phones)):
            problem("schema-mismatch", "The %s phone number is not shown on this page." % names[0], "sd-policies")
    if item.get("aggregateRating") or item.get("review"):
        problem("schema-own-reviews",
                "Review markup about your own business, on your own site, cannot earn stars in Google.", "review-snippet")
