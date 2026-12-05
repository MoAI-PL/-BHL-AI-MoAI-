CREATE TABLE IF NOT EXISTS export_meta (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    export_ts TEXT NOT NULL, warehouse TEXT NOT NULL, demo INTEGER NOT NULL CHECK (demo = 1),
    cold_failure_procedure TEXT, depot_id TEXT
);
CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY, name TEXT NOT NULL, "group" TEXT NOT NULL,
    unit TEXT NOT NULL, unit_mass_kg REAL NOT NULL, portions_per_unit REAL,
    storage_temp_min_c REAL NOT NULL, storage_temp_max_c REAL NOT NULL,
    transport_requirement TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS zones (
    zone_id TEXT PRIMARY KEY, type TEXT NOT NULL, temp_min_c REAL, temp_max_c REAL,
    operational INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS locations (
    location_id TEXT PRIMARY KEY, zone_id TEXT NOT NULL REFERENCES zones(zone_id),
    rack TEXT NOT NULL, UNIQUE (location_id, zone_id)
);
CREATE TABLE IF NOT EXISTS lots (
    lot_id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(product_id),
    qty REAL NOT NULL, unit TEXT NOT NULL, best_before TEXT NOT NULL,
    location_id TEXT NOT NULL, zone_id TEXT NOT NULL, status TEXT NOT NULL, hold_reason TEXT,
    FOREIGN KEY (location_id, zone_id) REFERENCES locations(location_id, zone_id)
);
CREATE INDEX IF NOT EXISTS lots_product_zone ON lots(product_id, zone_id);
CREATE INDEX IF NOT EXISTS lots_zone ON lots(zone_id);
CREATE TABLE IF NOT EXISTS routes (
    route_id TEXT PRIMARY KEY, "from" TEXT NOT NULL, "to" TEXT NOT NULL,
    distance_km REAL NOT NULL, drive_min REAL NOT NULL, source TEXT NOT NULL, valid_as_of TEXT NOT NULL
);
-- Brak wpisu trasy jest obsługiwanym przypadkiem demo.
CREATE TABLE IF NOT EXISTS recipients (
    recipient_id TEXT PRIMARY KEY, name TEXT NOT NULL, priority INTEGER NOT NULL, route_id TEXT
);
CREATE TABLE IF NOT EXISTS reservations (
    reservation_id TEXT PRIMARY KEY, lot_id TEXT NOT NULL REFERENCES lots(lot_id),
    qty REAL NOT NULL, for_recipient_id TEXT REFERENCES recipients(recipient_id), note TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reservations_lot ON reservations(lot_id);
CREATE TABLE IF NOT EXISTS temperatures (
    zone_id TEXT NOT NULL REFERENCES zones(zone_id), ts TEXT NOT NULL,
    temp_c REAL NOT NULL, source TEXT NOT NULL, PRIMARY KEY (zone_id, ts, source)
);
CREATE TABLE IF NOT EXISTS requests (
    request_id TEXT PRIMARY KEY, recipient_id TEXT NOT NULL REFERENCES recipients(recipient_id),
    product_id TEXT REFERENCES products(product_id), product_group TEXT,
    qty REAL NOT NULL, unit TEXT NOT NULL, priority INTEGER NOT NULL, due TEXT NOT NULL,
    created_at TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE, source_note TEXT NOT NULL,
    CHECK ((product_id IS NULL) != (product_group IS NULL))
);
CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id TEXT PRIMARY KEY, capacity_kg REAL, refrigerated INTEGER NOT NULL, fuel_l REAL,
    fuel_reserve_l REAL, consumption_l_per_100km REAL, available_from TEXT NOT NULL, available_to TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY, kind TEXT NOT NULL, target_id TEXT NOT NULL, ts TEXT NOT NULL,
    "by" TEXT NOT NULL, note TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE
);
