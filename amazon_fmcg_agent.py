import asyncio
import os
import random
import re
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional

import asyncpg
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from playwright.async_api import async_playwright
from pydantic import BaseModel, Field

IST = timezone(timedelta(hours=5, minutes=30))

# ==========================================
# MODULE 1: CONFIGURATION
# ==========================================
TARGET_CATEGORIES = [
    {
        "category_node_id": "88365844031",  # Update with exact Amazon.in Muesli Bestseller Node ID
        "category_name": "Muesli",
        "department_name": "Grocery & Gourmet Foods",
        "bestseller_url": "https://www.amazon.in/gp/bestsellers/grocery/88365844031",
    },
        {
        "category_node_id": "4859539031",  # Update with exact Amazon.in Muesli Bestseller Node ID
        "category_name": "Muesli",
        "department_name": "Grocery & Gourmet Foods",
        "bestseller_url": "https://www.amazon.in/gp/bestsellers/grocery/4859539031",
    },
        {
        "category_node_id": "4859540031",  # Update with exact Amazon.in Muesli Bestseller Node ID
        "category_name": "Muesli",
        "department_name": "Grocery & Gourmet Foods",
        "bestseller_url": "https://www.amazon.in/gp/bestsellers/grocery/4859540031",
    },
        {
        "category_node_id": "4859543031",  # Update with exact Amazon.in Muesli Bestseller Node ID
        "category_name": "Muesli",
        "department_name": "Grocery & Gourmet Foods",
        "bestseller_url": "https://www.amazon.in/gp/bestsellers/grocery/4859543031",
    },
    {
        "category_node_id": "88365846031",  # Update with exact Amazon.in Oats Bestseller Node ID
        "category_name": "Oats",
        "department_name": "Grocery & Gourmet Foods",
        "bestseller_url": "https://www.amazon.in/gp/bestsellers/grocery/88365846031",
    },
    {
        "category_node_id": "88365845031",  # Update with exact Amazon.in Oats Bestseller Node ID
        "category_name": "Oats",
        "department_name": "Grocery & Gourmet Foods",
        "bestseller_url": "https://www.amazon.in/gp/bestsellers/grocery/88365845031",
    },
]

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/fmcg_intel")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")  # Free-tier default
GEMINI_CALL_DELAY_SEC = float(os.getenv("GEMINI_CALL_DELAY_SEC", "6.5"))  # Keeps free tier under ~10 RPM

gemini_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


# ==========================================
# MODULE 2: PYDANTIC SCHEMA FOR GEMINI API
# ==========================================
class StatutoryProductMetadata(BaseModel):
    manufacturer_name: Optional[str] = Field(
        default=None,
        description="Legal entity name from the 'Manufacturer' row ONLY. Do not copy brand or marketer if distinct. Null if absent."
    )
    manufacturer_address_raw: Optional[str] = Field(
        default=None,
        description="Full street address, city, state, and PIN code of the manufacturer. Null if absent."
    )
    manufacturer_city: Optional[str] = Field(
        default=None,
        description="City parsed from the manufacturer address. Null if absent."
    )
    manufacturer_state: Optional[str] = Field(
        default=None,
        description="Indian state parsed from the manufacturer address. Null if absent."
    )
    manufacturer_pincode: Optional[str] = Field(
        default=None,
        description="6-digit Indian PIN code parsed from the manufacturer address. Null if absent."
    )
    packer_name: Optional[str] = Field(
        default=None,
        description="Legal entity name from the 'Packer' row. Null if absent."
    )
    packer_address_raw: Optional[str] = Field(
        default=None,
        description="Full address of the packer. Null if absent."
    )
    importer_name: Optional[str] = Field(
        default=None,
        description="Legal entity name from the 'Importer' row, if present. Null if absent."
    )
    country_of_origin: Optional[str] = Field(
        default=None,
        description="Country of origin (e.g., 'India'). Null if absent."
    )
    fssai_license_number: Optional[str] = Field(
        default=None,
        description="Exact 14-digit FSSAI license number if present anywhere in the text. Null if absent."
    )
    variant_flavor: Optional[str] = Field(
        default=None,
        description="Flavor parsed from product title (e.g., 'Dark Chocolate', 'Fruit & Nut', 'Classic Rolled'). Null if absent."
    )
    product_form: Optional[str] = Field(
        default=None,
        description="Physical form (e.g., 'Rolled Oats', 'Steel-Cut', 'Instant Oats', 'Crunchy Muesli', 'Granola'). Null if absent."
    )


def extract_metadata_with_gemini(
    title: str, brand: str, raw_details_text: str, fssai_context: str
) -> Optional[StatutoryProductMetadata]:
    """Calls the free-tier Gemini API with structured JSON output to parse statutory fields."""
    if not gemini_client:
        return None

    prompt = f"""
You are a strict Indian FMCG compliance data parser.
Extract statutory manufacturer, packer, importer, FSSAI license, and variant metadata from the Amazon India product listing below.

RULES:
- Never guess, infer, or fabricate missing values. Return null if a field is not explicitly present.
- Strictly separate Manufacturer, Packer, and Importer. Do NOT copy Brand Name into Manufacturer Name unless explicitly stated as the Manufacturer.
- Only return an FSSAI license number if it is an exact 14-digit number.

PRODUCT TITLE: {title}
BRAND NAME: {brand}

RAW PRODUCT DETAILS TABLE:
{raw_details_text}

ADDITIONAL FSSAI / BULLET TEXT:
{fssai_context}
"""
    response = gemini_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=StatutoryProductMetadata,
            temperature=0.0,
        ),
    )
    return StatutoryProductMetadata.model_validate_json(response.text)


# ==========================================
# MODULE 3: BASIC PARSING UTILITIES
# ==========================================
def parse_price(text: Optional[str]) -> Optional[float]:
    if not text:
        return None
    cleaned = re.sub(r"[^\d.]", "", text.replace(",", ""))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def parse_bought_past_month(text: Optional[str]) -> Optional[int]:
    if not text:
        return None
    match = re.search(r"([\d.]+)\s*([kKmM]?)\+?\s*bought", text)
    if not match:
        return None
    num = float(match.group(1))
    suffix = match.group(2).lower()
    if suffix == "k":
        num *= 1000
    elif suffix == "m":
        num *= 1_000_000
    return int(num)


def parse_net_weight_grams(title_or_size: str) -> Optional[float]:
    if not title_or_size:
        return None
    text = title_or_size.lower().replace(",", "")
    kg_match = re.search(r"(\d+(?:\.\d+)?)\s*kg", text)
    g_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:g|gm|gms|grams)\b", text)
    pack_match = re.search(r"(?:pack of|x|\*)\s*(\d+)", text)
    multiplier = int(pack_match.group(1)) if pack_match else 1

    if kg_match:
        return float(kg_match.group(1)) * 1000 * multiplier
    if g_match:
        return float(g_match.group(1)) * multiplier
    return None


# ==========================================
# MODULE 4: DATABASE LOOKUP FOR SMART CACHING
# ==========================================
async def needs_gemini_enrichment(pool: asyncpg.Pool, asin: str) -> bool:
    """Returns True only if the ASIN is new or missing manufacturer_name."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT manufacturer_name FROM dim_products WHERE asin = $1", asin
        )
        return (row is None) or (row["manufacturer_name"] is None)


# ==========================================
# MODULE 5: SCRAPER ENGINE (PLAYWRIGHT)
# ==========================================
async def fetch_bestseller_asins(page, category_url: str, max_items: int = 100) -> List[Dict[str, Any]]:
    items = []
    for page_num in [1, 2]:
        url = f"{category_url}?pg={page_num}"
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        for _ in range(6):
            await page.evaluate("window.scrollBy(0, 1200)")
            await asyncio.sleep(0.8)

        soup = BeautifulSoup(await page.content(), "html.parser")
        for card in soup.select("div[id^='gridItemRoot']"):
            rank_el = card.select_one(".zg-bdg-text")
            link_el = card.select_one("a.a-link-normal[href*='/dp/']")
            if not link_el:
                continue
            asin_match = re.search(r"/dp/([A-Z0-9]{10})", link_el.get("href", ""))
            if not asin_match:
                continue
            rank = int(re.sub(r"\D", "", rank_el.text)) if rank_el else len(items) + 1
            items.append({"asin": asin_match.group(1), "rank": rank})

        await asyncio.sleep(random.uniform(2.5, 5.0))

    seen = set()
    unique = []
    for it in sorted(items, key=lambda x: x["rank"]):
        if it["asin"] not in seen and len(unique) < max_items:
            seen.add(it["asin"])
            unique.append(it)
    return unique


async def parse_pdp(page, asin: str, call_gemini: bool) -> Dict[str, Any]:
    url = f"https://www.amazon.in/dp/{asin}"
    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(random.uniform(2.0, 4.0))

    soup = BeautifulSoup(await page.content(), "html.parser")

    def text_of(selector: str) -> Optional[str]:
        el = soup.select_one(selector)
        return el.get_text(" ", strip=True) if el else None

    title = text_of("#productTitle") or ""
    brand = (
        (text_of("#bylineInfo") or "")
        .replace("Visit the", "")
        .replace("Store", "")
        .replace("Brand:", "")
        .strip()
    )

    sale_price = parse_price(
        text_of(".priceToPay .a-offscreen")
        or text_of("#corePriceDisplay_desktop_feature_div .a-offscreen")
    )
    mrp = parse_price(
        text_of(".basisPrice .a-offscreen")
        or text_of("span.a-price.a-text-price .a-offscreen")
    )
    if mrp and sale_price and mrp < sale_price:
        mrp = sale_price

    discount_inr = round(mrp - sale_price, 2) if (mrp and sale_price) else None
    discount_pct = round(((mrp - sale_price) / mrp) * 100, 2) if (mrp and sale_price and mrp > 0) else None

    bought_raw = text_of("#social-proofing-faceout-title-tk_bought")
    est_units = parse_bought_past_month(bought_raw)
    est_gmv = round(est_units * sale_price, 2) if (est_units and sale_price) else None

    rating_text = text_of("#acrPopover .a-icon-alt")
    star_rating = float(rating_text.split()[0]) if rating_text and rating_text[0].isdigit() else None
    reviews_text = text_of("#acrCustomerReviewText")
    total_ratings = int(re.sub(r"\D", "", reviews_text)) if reviews_text else None
    availability = text_of("#availability span")
    seller = text_of("#sellerProfileTriggerId") or text_of("#merchant-info")
    is_fba = "fulfilled by amazon" in (text_of("#merchant-info") or "").lower()

    detail_lines = []
    kv_details: Dict[str, str] = {}
    for row in soup.select("#productDetails_detailBullets_sections1 tr, #detailBullets_feature_div li, table.prodDetTable tr"):
        key_el = row.select_one("th, span.a-text-bold")
        val_el = row.select_one("td, span:not(.a-text-bold)")
        if key_el and val_el:
            k = re.sub(r"[\u200e\u200f:]", "", key_el.get_text(" ", strip=True)).strip()
            v = re.sub(r"[\u200e\u200f]", "", val_el.get_text(" ", strip=True)).strip()
            detail_lines.append(f"{k}: {v}")
            kv_details[k.lower()] = v

    net_qty_raw = kv_details.get("net quantity") or kv_details.get("item weight")
    net_grams = parse_net_weight_grams(net_qty_raw or title)
    price_per_kg = round((sale_price / net_grams) * 1000, 2) if (sale_price and net_grams and net_grams > 0) else None

    statutory = {
        "manufacturer_name": None,
        "manufacturer_address_raw": None,
        "manufacturer_city": None,
        "manufacturer_state": None,
        "manufacturer_pincode": None,
        "packer_name": None,
        "packer_address_raw": None,
        "importer_name": None,
        "country_of_origin": kv_details.get("country of origin"),
        "fssai_license_number": None,
        "variant_flavor": None,
        "product_form": None,
    }

    if call_gemini and detail_lines:
        raw_text = "\n".join(detail_lines)
        bullets_text = text_of("#feature-bullets") or ""
        imp_info_text = text_of("#important-information") or ""
        fssai_context = f"{bullets_text}\n{imp_info_text}"[:2500]

        parsed = extract_metadata_with_gemini(title, brand, raw_text, fssai_context)
        if parsed:
            statutory.update(parsed.model_dump())
        await asyncio.sleep(GEMINI_CALL_DELAY_SEC)

    return {
        "asin": asin,
        "brand_name": brand or "Unknown",
        "product_title": title,
        "variant_pack_size_raw": net_qty_raw,
        "net_weight_grams": net_grams,
        "is_high_protein": "high protein" in title.lower() or "protein" in title.lower(),
        "is_refined_sugar_free": any(
            kw in title.lower() for kw in ["no added sugar", "zero sugar", "refined sugar free"]
        ),
        **statutory,
        "mrp_inr": mrp,
        "sale_price_inr": sale_price,
        "discount_inr": discount_inr,
        "discount_pct": discount_pct,
        "price_per_kg_inr": price_per_kg,
        "amazon_bought_past_month_raw": bought_raw,
        "est_monthly_units_sold": est_units,
        "est_monthly_gmv_inr": est_gmv,
        "sales_signal_source": "amazon_badge" if est_units else "missing_badge",
        "star_rating": star_rating,
        "total_ratings_count": total_ratings,
        "availability_status": availability,
        "buy_box_seller_name": seller,
        "is_fba_prime": is_fba,
    }


# ==========================================
# MODULE 6: DATABASE UPSERT & RUNNER
# ==========================================
async def upsert_record(pool: asyncpg.Pool, category_node_id: str, rank: int, data: Dict[str, Any], snapshot_date):
    async with pool.acquire() as conn:
        await conn.execute("""
            INSERT INTO dim_products (
                asin, brand_name, product_title, variant_flavor, product_form,
                variant_pack_size_raw, net_weight_grams, is_high_protein, is_refined_sugar_free,
                manufacturer_name, manufacturer_address_raw, manufacturer_city,
                manufacturer_state, manufacturer_pincode, packer_name, packer_address_raw,
                importer_name, country_of_origin, fssai_license_number, last_updated_at
            ) VALUES (
                $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,NOW()
            )
            ON CONFLICT (asin) DO UPDATE SET
                product_title = EXCLUDED.product_title,
                variant_flavor = COALESCE(EXCLUDED.variant_flavor, dim_products.variant_flavor),
                product_form = COALESCE(EXCLUDED.product_form, dim_products.product_form),
                manufacturer_name = COALESCE(EXCLUDED.manufacturer_name, dim_products.manufacturer_name),
                manufacturer_address_raw = COALESCE(EXCLUDED.manufacturer_address_raw, dim_products.manufacturer_address_raw),
                manufacturer_city = COALESCE(EXCLUDED.manufacturer_city, dim_products.manufacturer_city),
                manufacturer_state = COALESCE(EXCLUDED.manufacturer_state, dim_products.manufacturer_state),
                manufacturer_pincode = COALESCE(EXCLUDED.manufacturer_pincode, dim_products.manufacturer_pincode),
                packer_name = COALESCE(EXCLUDED.packer_name, dim_products.packer_name),
                packer_address_raw = COALESCE(EXCLUDED.packer_address_raw, dim_products.packer_address_raw),
                importer_name = COALESCE(EXCLUDED.importer_name, dim_products.importer_name),
                fssai_license_number = COALESCE(EXCLUDED.fssai_license_number, dim_products.fssai_license_number),
                last_updated_at = NOW();
        """,
            data["asin"], data["brand_name"], data["product_title"],
            data["variant_flavor"], data["product_form"],
            data["variant_pack_size_raw"], data["net_weight_grams"],
            data["is_high_protein"], data["is_refined_sugar_free"],
            data["manufacturer_name"], data["manufacturer_address_raw"], data["manufacturer_city"],
            data["manufacturer_state"], data["manufacturer_pincode"],
            data["packer_name"], data["packer_address_raw"],
            data["importer_name"], data["country_of_origin"], data["fssai_license_number"]
        )

        await conn.execute("""
            INSERT INTO fact_daily_snapshots (
                snapshot_date, category_node_id, asin, bestseller_rank_in_category,
                mrp_inr, sale_price_inr, discount_inr, discount_pct, price_per_kg_inr,
                amazon_bought_past_month_raw, est_monthly_units_sold, est_monthly_gmv_inr,
                sales_signal_source, star_rating, total_ratings_count,
                availability_status, buy_box_seller_name, is_fba_prime
            ) VALUES (
                $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18
            )
            ON CONFLICT (snapshot_date, category_node_id, asin) DO UPDATE SET
                bestseller_rank_in_category = EXCLUDED.bestseller_rank_in_category,
                sale_price_inr = EXCLUDED.sale_price_inr,
                discount_pct = EXCLUDED.discount_pct,
                price_per_kg_inr = EXCLUDED.price_per_kg_inr,
                est_monthly_units_sold = EXCLUDED.est_monthly_units_sold,
                est_monthly_gmv_inr = EXCLUDED.est_monthly_gmv_inr;
        """,
            snapshot_date, category_node_id, data["asin"], rank,
            data["mrp_inr"], data["sale_price_inr"], data["discount_inr"], data["discount_pct"],
            data["price_per_kg_inr"], data["amazon_bought_past_month_raw"],
            data["est_monthly_units_sold"], data["est_monthly_gmv_inr"],
            data["sales_signal_source"], data["star_rating"], data["total_ratings_count"],
            data["availability_status"], data["buy_box_seller_name"], data["is_fba_prime"]
        )


async def run_daily_agent():
    today_ist = datetime.now(IST).date()
    clean_url = DATABASE_URL.strip().strip('"').strip("'").replace("[", "").replace("]", "")
if "@" not in clean_url or "://" not in clean_url:
    raise ValueError("DATABASE_URL is missing scheme or '@'. Check GitHub Secret.")

scheme_and_creds, host_and_db = clean_url.rsplit("@", 1)
creds = scheme_and_creds.split("://", 1)[1]
db_user, db_pass = creds.split(":", 1)
host_port, db_name = host_and_db.split("/", 1)
db_host, db_port = host_port.split(":", 1)

print(f"Connecting to host={db_host} port={db_port} db={db_name} user={db_user}")
pool = await asyncpg.create_pool(
    user=db_user,
    password=db_pass,
    database=db_name,
    host=db_host,
    port=int(db_port),
)
    gemini_calls = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            locale="en-IN",
        )
        page = await context.new_page()

        for cat in TARGET_CATEGORIES:
            async with pool.acquire() as conn:
                await conn.execute("""
                    INSERT INTO dim_categories (category_node_id, category_name, department_name, bestseller_url)
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (category_node_id) DO NOTHING;
                """, cat["category_node_id"], cat["category_name"], cat["department_name"], cat["bestseller_url"])

            print(f"[{datetime.now(IST)}] Scraping {cat['category_name']}...")
            asins = await fetch_bestseller_asins(page, cat["bestseller_url"], max_items=100)

            for item in asins:
                try:
                    enrich = await needs_gemini_enrichment(pool, item["asin"])
                    data = await parse_pdp(page, item["asin"], call_gemini=enrich)
                    if enrich and gemini_client:
                        gemini_calls += 1
                    await upsert_record(pool, cat["category_node_id"], item["rank"], data, today_ist)
                    tag = "AI-PARSED" if enrich else "CACHED"
                    print(f"  ✓ [{tag}] Rank #{item['rank']} | {item['asin']} | ₹{data['sale_price_inr']} | {data['manufacturer_name']}")
                except Exception as e:
                    async with pool.acquire() as conn:
                        await conn.execute(
                            "INSERT INTO scrape_error_logs (url, asin, error_type, error_message) VALUES ($1,$2,$3,$4)",
                            f"https://www.amazon.in/dp/{item['asin']}", item["asin"], type(e).__name__, str(e)
                        )
                    print(f"  ✗ Error on {item['asin']}: {e}")

        await browser.close()
    await pool.close()
    print(f"[{datetime.now(IST)}] Done. Total Gemini API calls used today: {gemini_calls}")


if __name__ == "__main__":
    asyncio.run(run_daily_agent())
