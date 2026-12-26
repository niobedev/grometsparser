"""Category names, by the site numbers used on grometsplaza.net/search.html."""

SITE_NAMES = {
    1: "Selfbound Stories",
    2: "Mummified",
    3: "Bound Stories",
    4: "Latex Stories",
    5: "Packaged/Encasement",
    6: "Doll Stories",
    7: "Spandex",
    8: "Erotic Stories",
    9: "Trashcan Stories",
    10: "Devoured Stories",
    11: "Buried & Sinking",
    12: "Machine",
    13: "Transformation",
    14: "Giantess & Shrinking",
    15: "TG/CD Stories",
    16: "Pony & Pet Girl",
    17: "Halloween Specials",
    18: "Maid-bot Stories",
    19: "Other Worlds",
}

URL_CATEGORIES = {
    "selfbound.net/": "Selfbound Stories",
    "mummified.net/": "Mummified",
    "boundstories.net/": "Bound Stories",
    "latexstories.net/": "Latex Stories",
    "packagedstories.net/": "Packaged/Encasement",
    "dollstories.net/": "Doll Stories",
    "trashcanstories.net/": "Trashcan Stories",
    "devouredstories.net/": "Devoured Stories",
    "maidbots.net/": "Maid-bot Stories",
    "grometsplaza.net/spandex/": "Spandex",
    "grometsplaza.net/eroticstories/": "Erotic Stories",
    "grometsplaza.net/world/buried/": "Buried & Sinking",
    "grometsplaza.net/world/machine/": "Machine",
    "grometsplaza.net/world/transformation/": "Transformation",
    "grometsplaza.net/world/giantess/": "Giantess & Shrinking",
    "grometsplaza.net/world/tg/": "TG/CD Stories",
    "grometsplaza.net/world/ponygirl/": "Pony & Pet Girl",
}


def categories_for(url, site_mapping):
    """Categories from the search-page mapping, else inferred from the URL."""
    if site_mapping.get(url):
        return site_mapping[url].split(", ")
    return [name for part, name in URL_CATEGORIES.items() if part in url][:1]
