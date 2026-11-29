"""
HiSky Airports and Routes Directory.
Contains IATA codes, city names (Russian & English), countries, and popular routes.
"""

AIRPORTS = [
    {
        "code": "RMO",
        "name_ru": "Кишинёв",
        "name_en": "Chisinau",
        "country_ru": "Молдова",
        "country_en": "Moldova",
        "popular": True,
    },
    {
        "code": "OTP",
        "name_ru": "Бухарест (Отопени)",
        "name_en": "Bucharest (Otopeni)",
        "country_ru": "Румыния",
        "country_en": "Romania",
        "popular": True,
    },
    {
        "code": "CLJ",
        "name_ru": "Клуж-Напока",
        "name_en": "Cluj-Napoca",
        "country_ru": "Румыния",
        "country_en": "Romania",
        "popular": True,
    },
    {
        "code": "IAS",
        "name_ru": "Яссы",
        "name_en": "Iasi",
        "country_ru": "Румыния",
        "country_en": "Romania",
        "popular": True,
    },
    {
        "code": "TSR",
        "name_ru": "Тимишоара",
        "name_en": "Timisoara",
        "country_ru": "Румыния",
        "country_en": "Romania",
        "popular": False,
    },
    {
        "code": "BAY",
        "name_ru": "Бая-Маре",
        "name_en": "Baia Mare",
        "country_ru": "Румыния",
        "country_en": "Romania",
        "popular": False,
    },
    {
        "code": "OMR",
        "name_ru": "Орадя",
        "name_en": "Oradea",
        "country_ru": "Румыния",
        "country_en": "Romania",
        "popular": False,
    },
    {
        "code": "DUB",
        "name_ru": "Дублин",
        "name_en": "Dublin",
        "country_ru": "Ирландия",
        "country_en": "Ireland",
        "popular": True,
    },
    {
        "code": "FRA",
        "name_ru": "Франкфурт-на-Майне",
        "name_en": "Frankfurt am Main",
        "country_ru": "Германия",
        "country_en": "Germany",
        "popular": True,
    },
    {
        "code": "DUS",
        "name_ru": "Дюссельдорф",
        "name_en": "Dusseldorf",
        "country_ru": "Германия",
        "country_en": "Germany",
        "popular": True,
    },
    {
        "code": "HAM",
        "name_ru": "Гамбург",
        "name_en": "Hamburg",
        "country_ru": "Германия",
        "country_en": "Germany",
        "popular": False,
    },
    {
        "code": "BVA",
        "name_ru": "Париж (Бове)",
        "name_en": "Paris (Beauvais)",
        "country_ru": "Франция",
        "country_en": "France",
        "popular": True,
    },
    {
        "code": "CDG",
        "name_ru": "Париж (Шарль де Голль)",
        "name_en": "Paris (Charles de Gaulle)",
        "country_ru": "Франция",
        "country_en": "France",
        "popular": False,
    },
    {
        "code": "STN",
        "name_ru": "Лондон (Станстед)",
        "name_en": "London (Stansted)",
        "country_ru": "Великобритания",
        "country_en": "United Kingdom",
        "popular": True,
    },
    {
        "code": "BGY",
        "name_ru": "Милан (Бергамо)",
        "name_en": "Milan (Bergamo)",
        "country_ru": "Италия",
        "country_en": "Italy",
        "popular": True,
    },
    {
        "code": "BLQ",
        "name_ru": "Болонья",
        "name_en": "Bologna",
        "country_ru": "Италия",
        "country_en": "Italy",
        "popular": True,
    },
    {
        "code": "VCE",
        "name_ru": "Венеция (Марко Поло)",
        "name_en": "Venice (Marco Polo)",
        "country_ru": "Италия",
        "country_en": "Italy",
        "popular": True,
    },
    {
        "code": "TLV",
        "name_ru": "Тель-Авив (Бен Гурион)",
        "name_en": "Tel Aviv (Ben Gurion)",
        "country_ru": "Израиль",
        "country_en": "Israel",
        "popular": True,
    },
    {
        "code": "IST",
        "name_ru": "Стамбул",
        "name_en": "Istanbul",
        "country_ru": "Турция",
        "country_en": "Turkey",
        "popular": True,
    },
    {
        "code": "JFK",
        "name_ru": "Нью-Йорк (JFK)",
        "name_en": "New York (JFK)",
        "country_ru": "США",
        "country_en": "United States",
        "popular": True,
    },
    {
        "code": "BRU",
        "name_ru": "Брюссель",
        "name_en": "Brussels",
        "country_ru": "Бельгия",
        "country_en": "Belgium",
        "popular": False,
    },
]

AIRPORT_BY_CODE = {a["code"]: a for a in AIRPORTS}

def get_airport_name(code: str, lang: str = "ru") -> str:
    airport = AIRPORT_BY_CODE.get(code.upper())
    if not airport:
        return code
    if lang == "ru":
        return f"{airport['name_ru']} ({airport['code']})"
    return f"{airport['name_en']} ({airport['code']})"
