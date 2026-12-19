from datetime import datetime, timezone
from decimal import Decimal
from .sources import MODELS, STORES, listing_url


def baseline():
    """Archived 18 Dec observations from the original Neo Macro workbook."""
    prices = [[199000, 275000, 275000, 320000, 410000],
              [179999, 249999, 249999, 319999, 439999],
              [179900, 239900, 239900, 319900, 435000]]
    times = ["22:02:54", "22:02:21", "22:03:42"]
    offers = []
    for j, store in enumerate(STORES):
        for i, model in enumerate(MODELS):
            sold = (j == 0 and i != 0) or (j == 2 and i == 2)
            offers.append(dict(store=store, model=model[0], url=listing_url(j, model),
                               price=prices[j][i], stock="Sold out" if sold else "In stock",
                               checked="2026-12-18T" + times[j] + "+05:30", error=None))
    return offers


def compare(offers, previous):
    rows = []
    for model, *_ in MODELS:
        group = sorted((o for o in offers if o["model"] == model),
                       key=lambda o: STORES.index(o["store"]))
        own = group[0]
        eligible = [o for o in group[1:] if o["stock"] == "In stock" and not o["error"] and o["price"]]
        best = min((o["price"] for o in eligible), default=None)
        winners = [o["store"] for o in eligible if o["price"] == best]
        gap = own["price"] - best if best and own["price"] and not own["error"] else None
        pct = str(round(Decimal(gap) * 100 / best, 2)) if gap is not None else None
        flags = []
        if any(o["error"] for o in group):
            flags.append("Data issue")
        if best is None:
            flags.append("No comparison")
        elif own["stock"] == "Sold out":
            flags.append("Restock")
        elif own["stock"] == "In stock" and gap is not None and gap > 0:
            flags.append("Price review")
        for o in group:
            prior = previous.get(o["url"])
            o["previous"] = prior
            o["change"] = None
            if not prior or o["error"]:
                continue
            if prior["stock"] != o["stock"]:
                o["change"] = prior["stock"] + " → " + o["stock"]
            elif o["stock"] == "In stock" and prior["price"] != o["price"]:
                o["change"] = f"₹{(o['price']-prior['price'])/100:+,.2f}"
            if o["change"] and "Changed" not in flags:
                flags.append("Changed")
        rows.append(dict(model=model, offers=group, best=best, winners=winners,
                         gap=gap, pct=pct, flags=flags))
    count = sum(not o["error"] for o in offers)
    return dict(rows=rows, verified=count, status="Complete" if count == 15 else "Partial" if count else "Failed",
                created=datetime.now(timezone.utc).isoformat())
