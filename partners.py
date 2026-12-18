"""Issuer-verified examples, not a general list of eligible grocery merchants."""

_CHECKED = "2026-12-18"

_PC = (
    "https://www.pcfinancial.ca/en/credit-cards/",
    (
        "Participating Loblaw grocers include Loblaws, No Frills, Real Canadian Superstore, "
        "Atlantic Superstore, Maxi, Zehrs, Fortinos and Your Independent Grocer.",
        "Separate PC Optimum terms apply at Shoppers Drug Mart, Pharmaprix and Joe Fresh, "
        "and for fuel at Esso and Mobil in Canada.",
    ),
)

_RBC = "https://www.rbcroyalbank.com/credit-cards/rewards/"
_MORE = (
    "Participating More Rewards locations include Save-On-Foods, Quality Foods, Buy-Low Foods, "
    "PriceSmart Foods, Urban Fare, Nesters Market and Pure Pharmacy.",
    "Pay with your linked Visa. The partner must appear as the merchant on your statement; "
    "some locations and third-party orders may not qualify for extra points.",
)

_SCOTIA = "https://www.scotiabank.com/ca/en/personal/"
_SCENE_GROCERS = (
    "Eligible purchases at participating Sobeys, Safeway, IGA, Foodland, co-ops, FreshCo, "
    "Chalo! FreshCo, Thrifty Foods, Rachelle Béry and Les Marchés Tradition.",
    "Online: Voilà by Sobeys, Voilà by Safeway and Voilà par IGA.",
)
_SCENE = (_SCOTIA + "programs-services/participatingstores.html", _SCENE_GROCERS)
_SCENE_VISA = _SCENE_GROCERS + (
    "Also Cineplex theatres, app and website, plus eligible Canadian Home Hardware, "
    "Home Building Centre and Home Hardware Building Centre locations and homehardware.ca.",
)

_AMAZON = (
    "https://asset.chase.com/content/dam/card/rulesregulations/en/RPA0441_0510_Web.pdf",
    (
        "Eligible Amazon Fresh orders on Amazon.com and U.S. Whole Foods Market purchases. "
        "The higher Prime rate requires an eligible Prime membership.",
        "Whole Foods orders through third parties such as Instacart or Shipt do not earn the partner rate.",
    ),
)

# Match exact catalogue IDs: similarly named cards can have different issuers and terms.
_SUPPLEMENTS = {
    "ca-pc-mastercard": _PC,
    "ca-pc-world-mastercard": _PC,
    "ca-pc-world-elite-mastercard": _PC,
    "ca-pc-insiders-world-elite-mastercard": _PC,
    "ca-more-rewards-rbc-visa": (
        _RBC + "more-rewards-rbc-visa/more-rewards-rbc-visa-benefits-guide.pdf",
        _MORE,
    ),
    "ca-fcac-2f166764-d72f-49b6-9665-91fcc295d8e5": (
        _RBC + "more-rewards-rbc-visa-infinite/more-rewards-rbc-visa-infinite-benefits-guide.pdf",
        _MORE,
    ),
    "ca-fcac-1a37b1c7-a676-4848-be41-f249e1027530": (
        _RBC + "moi-rbc-visa.html",
        (
            "Swipe your Moi card and pay with the moi RBC Visa for extra points on qualifying "
            "purchases at participating Metro, Brunet and Première Moisson in Quebec and "
            "Jean Coutu in Quebec, Ontario and New Brunswick.",
            "Super C earns the regular Visa rate, not the partner bonus.",
        ),
    ),
    "ca-scotiabank-amex": _SCENE,
    "ca-scotiabank-gold-amex": _SCENE,
    "ca-scotiabank-passport-visa-infinite": _SCENE,
    "ca-scotiabank-scene-plus-visa": (_SCOTIA + "credit-cards/visa/scene-card.html", _SCENE_VISA),
    "ca-scotia-scene-student-card": (_SCOTIA + "credit-cards/visa/scene-student-card.html", _SCENE_VISA),
    "us-chase-amazon-prime": _AMAZON,
    "us-chase-amazon-visa": _AMAZON,
    "us-kroger-rewards-world-elite-mastercard": (
        "https://assets.imprint.co/partners/krogerco/legal/rewards-terms/en",
        (
            "Participating stores include Kroger, Baker’s, City Market, Dillons, Fred Meyer, Fry’s, "
            "Gerbes, Harris Teeter, Jay C, King Soopers, Mariano’s, Metro Market, Pay Less, "
            "Pick ’n Save, QFC, Ralphs and Smith’s.",
            "Earning differs for eligible store, fuel pump and direct website or app purchases. "
            "Third-party payment processing can affect eligibility.",
        ),
    ),
}


def enrich(cards):
    """Attach merchant summaries in place without changing reported rates or terms."""
    for card in cards:
        entry = _SUPPLEMENTS.get(card["id"])
        if entry:
            url, partners = entry
            card.update(partners=list(partners), supplementDate=_CHECKED, supplementUrl=url)
