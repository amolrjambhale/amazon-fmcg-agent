-- ==========================================================
-- Amazon India FMCG Intelligence Database Schema (PostgreSQL)
-- Compatible with Supabase / Neon free tier
-- ==========================================================

-- 1. Dimension Table: Categories you track
CREATE TABLE IF NOT EXISTS dim_categories (
    category_node_id TEXT PRIMARY KEY,
    category_name TEXT NOT NULL,
    department_name TEXT NOT NULL,
    bestseller_url TEXT NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Dimension Table: Unique Products & Statutory Manufacturer Metadata
CREATE TABLE IF NOT EXISTS dim_products (
    asin TEXT PRIMARY KEY,
    parent_asin TEXT,
    brand_name TEXT NOT NULL,
    product_title TEXT NOT NULL,
    variant_flavor TEXT,
    variant_pack_size_raw TEXT,
    net_weight_grams NUMERIC,
    pack_count INT DEFAULT 1,
    product_form TEXT,
    is_high_protein BOOLEAN DEFAULT FALSE,
    is_refined_sugar_free BOOLEAN DEFAULT FALSE,
    -- Separate Statutory Manufacturer Columns
    manufacturer_name TEXT,
    manufacturer_address_raw TEXT,
    manufacturer_city TEXT,
    manufacturer_state TEXT,
    manufacturer_pincode TEXT,
    packer_name TEXT,
    packer_address_raw TEXT,
    importer_name TEXT,
    country_of_origin TEXT,
    fssai_license_number TEXT,
    first_seen_date DATE DEFAULT CURRENT_DATE,
    last_updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Fact Table: Daily 6:00 AM Time-Series Snapshots (Append-Only)
CREATE TABLE IF NOT EXISTS fact_daily_snapshots (
    snapshot_date DATE NOT NULL,
    category_node_id TEXT REFERENCES dim_categories(category_node_id),
    asin TEXT REFERENCES dim_products(asin),
    snapshot_timestamp_ist TIMESTAMPTZ DEFAULT NOW(),
    bestseller_rank_in_category INT NOT NULL,
    overall_department_rank INT,
    mrp_inr NUMERIC(10, 2),
    sale_price_inr NUMERIC(10, 2),
    discount_inr NUMERIC(10, 2),
    discount_pct NUMERIC(5, 2),
    price_per_kg_inr NUMERIC(10, 2),
    subscribe_and_save_price_inr NUMERIC(10, 2),
    amazon_bought_past_month_raw TEXT,
    est_monthly_units_sold INT,
    est_monthly_gmv_inr NUMERIC(14, 2),
    sales_signal_source TEXT,
    star_rating NUMERIC(3, 2),
    total_ratings_count INT,
    availability_status TEXT,
    buy_box_seller_name TEXT,
    is_fba_prime BOOLEAN,
    PRIMARY KEY (snapshot_date, category_node_id, asin)
);

-- 4. Operational Table: Error & Retry Logs
CREATE TABLE IF NOT EXISTS scrape_error_logs (
    id SERIAL PRIMARY KEY,
    run_date DATE DEFAULT CURRENT_DATE,
    url TEXT,
    asin TEXT,
    error_type TEXT,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
