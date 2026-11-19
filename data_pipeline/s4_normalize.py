"""S4 read-only source normalization. No S1-S3 invocation or assets writes."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3

from common.category_l2 import category_l2
from common.query_terms import CATEGORY_LABELS, COLOR_LABELS, FIT_LABELS, SEASON_LABELS

NEW_ITEM_WINDOW_DAYS = 30
DATE_PATTERN = re.compile(r"/(20\d{6})/")
BUNDLE_PATTERN = re.compile(r"세트|셋업|SET|PACK|1\+1", re.IGNORECASE)
SLOTS = {"top": "top", "pants": "bottom", "outer": "outer"}


def read_source(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        products = [dict(row) for row in db.execute("SELECT * FROM products ORDER BY id")]
        raw = [dict(row) for row in db.execute("SELECT product_id,payload FROM catalog_raw_imports")]
        provenance = [dict(row) for row in db.execute("SELECT product_id,attribute,status FROM attribute_provenance")]
    prices = defaultdict(set)
    for row in raw:
        value = json.loads(row["payload"]).get("normal_price")
        if value not in (None, ""):
            prices[row["product_id"]].add(int(value))
    conflicts = [key for key, values in prices.items() if len(values) > 1]
    if conflicts:
        raise ValueError("conflicting_raw_list_prices:" + ",".join(conflicts))
    return products, {key: next(iter(value)) for key, value in prices.items()}, provenance


def split_values(value):
    return [part.strip() for part in (value or "").split(";") if part.strip()]


def registered_date(url):
    match = DATE_PATTERN.search(url or "")
    try:
        return datetime.strptime(match.group(1), "%Y%m%d").date() if match else None
    except ValueError:
        return None


def normalize(products, list_prices, assets):
    dates = {row["id"]: registered_date(row["image_url"]) for row in products}
    latest = max((day for day in dates.values() if day), default=None)
    items = []
    for row in products:
        item_id = row["id"]
        if not isinstance(item_id, str):
            raise ValueError("product_id_not_string")
        category = row["category"]
        date = dates[item_id]
        age = (latest - date).days if latest and date else None
        list_price = list_prices.get(item_id)
        item = {key: row.get(key) for key in ("name", "brand", "gender", "price", "color_sub",
                                             "fit", "thickness", "length", "sleeve", "price_checked_at")}
        item.update(item_id=item_id, category_l1=category,
                    category_l2=category_l2(category, row["sub_category"]),
                    sub_category_raw=row["sub_category"], slot=SLOTS.get(category),
                    color=row["color_main"], list_price=list_price,
                    discount_rate=(1-row["price"]/list_price) if list_price and list_price > 0 else None,
                    season=split_values(row["season"]), material=split_values(row["material"]),
                    product_url=row["url"], source_image_url=row["image_url"], registered_at=date,
                    item_age_days=age, is_new_item=age is not None and age <= NEW_ITEM_WINDOW_DAYS,
                    is_bundle=bool(BUNDLE_PATTERN.search(row["name"] or "")),
                    has_image=assets[item_id]["status"] == "ok", has_embedding=False)
        parts = [item["brand"], item["name"], CATEGORY_LABELS.get(category), item["category_l2"],
                 COLOR_LABELS.get(item["color"]), FIT_LABELS.get(item["fit"])]
        parts += [SEASON_LABELS.get(season) for season in item["season"]]
        item["search_text"] = " ".join(part for part in parts if part).lower()
        items.append(item)
    return items
