"""Fixed, approved black VXE variants. Prices are integer paise."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from html import unescape
import json
import re

import requests

STORES = ["Neo Macro", "GenesisPC", "Meckeys"]
PAGES = [
    "https://neomacro.in/products/vgn-vxe-r1-series",
    "https://www.genesispc.in/products/vxe-dragonfly-r1",
    "https://meckeys.com/shop/mouse/vxe-r1-series/",
]
# Model, Neo Macro ID, GenesisPC ID, Meckeys slug and variation ID
MODELS = [
    ("R1 S", 51089222467862, 45137603395637, "r1-s", 199370),
    ("R1 NearLink", 51089222533398, 68545644232757, "r1-nearlink", 143709),
    ("R1 SE+", 47176631648534, 44571088945205, "r1se", 53827),
    ("R1", 50225517723926, 44571088748597, "r1", 50465),
    ("R1 Pro", 51089222598934, 44888184094773, "r1-pro", 50467),
]


def listing_url(store, model):
    if store == 2:
        return PAGES[store] + "?attribute_pa_mouse-colour=r1-black&attribute_pa_mouse-model=" + model[3]
    return f"{PAGES[store]}?variant={model[store+1]}"


def parse_store(store, body):
    if store == 2:
        match = re.search(r'''data-product_variations=["']([^"']+)''', body)
        if not match:
            raise ValueError("Missing variation data")
        return json.loads(unescape(match[1]))
    product = json.loads(body)
    # Both approved Indian storefronts omit currency in their product JS.
    if product.get("currency", "INR") != "INR":
        raise ValueError("Unexpected currency")
    return product["variants"]


def extract(store, model, variants):
    if store == 2:
        item = next(v for v in variants if v["variation_id"] == model[4])
        attrs = item["attributes"]
        if attrs["attribute_pa_mouse-colour"] != "r1-black" or attrs["attribute_pa_mouse-model"] != model[3]:
            raise ValueError("Variant changed")
        price = Decimal(str(item["display_price"])) * 100
        available = item["is_in_stock"]
        if re.search("pre.?order|back.?order", item.get("availability_html", ""), re.I):
            return int(price), "Preorder"
    else:
        item = next(v for v in variants if v["id"] == model[store+1])
        expected = "R1 N" if store == 1 and model[0] == "R1 NearLink" else model[0]
        if item["title"].lower().replace(" ", "") != expected.lower().replace(" ", "") + "/black":
            raise ValueError("Variant changed")
        price = Decimal(str(item["price"]))
        available = item["available"]
    if type(available) is not bool or price <= 0 or price != int(price):
        raise ValueError("Invalid price or stock")
    return int(price), "In stock" if available else "Sold out"


def collect_store(store, models=MODELS):
    error = None
    try:
        url = PAGES[store] + (".js" if store != 2 else "")
        response = requests.get(url, timeout=(5, 15), allow_redirects=False,
                                headers={"User-Agent": "PriceMonitor/1.0 (catalogue comparison)"})
        if response.status_code != 200:
            error = f"HTTP {response.status_code}"
        else:
            variants = parse_store(store, response.text)
    except requests.Timeout:
        error = "Timeout"
    except requests.RequestException:
        error = "Connection failed"
    except (KeyError, TypeError, ValueError):
        error = "Unrecognised store data"
    checked = datetime.now(timezone.utc).isoformat()
    result = []
    for model in models:
        price, stock, issue = None, "Unknown", error
        if not issue:
            try:
                price, stock = extract(store, model, variants)
            except (KeyError, TypeError, ValueError, StopIteration, ArithmeticError):
                issue = "Verify variant, price or availability"
        result.append(dict(store=STORES[store], model=model[0], url=listing_url(store, model),
                           checked=checked, price=price, stock=stock, error=issue))
    return result


def collect(only=None):
    """Fetch each affected page once, retaining only requested variants."""
    with ThreadPoolExecutor(max_workers=3) as workers:
        jobs = []
        for store in range(len(STORES)):
            models = [m for m in MODELS if only is None or listing_url(store, m) in only]
            if models:
                jobs.append(workers.submit(collect_store, store, models))
        return [offer for job in jobs for offer in job.result()]
