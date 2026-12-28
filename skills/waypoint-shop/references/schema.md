# Schema (generated from the live DB 2026-11-10 — trust `.schema` over this file)

```sql
CREATE TABLE jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vehicle_id INTEGER NOT NULL,
        job_number TEXT UNIQUE,
        description TEXT NOT NULL,
        short_desc TEXT,
        start_date TEXT DEFAULT (date('now')),
        end_date TEXT,
        status TEXT DEFAULT 'open' CHECK(status IN ('open', 'active', 'complete', 'cancelled')),
        priority TEXT DEFAULT 'normal' CHECK(priority IN ('low', 'normal', 'high', 'rush')),
        mileage_at_service INTEGER,
        time_in_minutes REAL,
        total_parts_cost REAL,
        total_labor_cost REAL,
        notes TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        updated_at TEXT DEFAULT (datetime('now')), payment_status TEXT, paid_on TEXT, booked_minutes REAL, labor_type TEXT NOT NULL DEFAULT 'own' CHECK(labor_type IN ('own','warranty','outside_shop','no_charge','included_in')),
        FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE
    );
CREATE TABLE job_parts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id INTEGER NOT NULL,
        part_name TEXT NOT NULL,
        part_number TEXT,
        oem_number TEXT,
        quantity INTEGER DEFAULT 1,
        unit_cost REAL,
        supplier TEXT,
        notes TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
    );
CREATE TABLE procedures (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id INTEGER NOT NULL,
        step_number INTEGER,
        title TEXT,
        description TEXT,
        time_estimate_minutes REAL,
        difficulty TEXT CHECK(difficulty IN ('easy', 'medium', 'hard', 'nightmare')),
        tools_needed TEXT,
        pain_points TEXT,
        tips TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
    );
CREATE TABLE job_time_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id INTEGER NOT NULL,
        technician TEXT DEFAULT 'Mason',
        task_description TEXT,
        start_time TEXT,
        end_time TEXT,
        duration_minutes REAL,
        notes TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
    );
CREATE TABLE labor_times (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        service TEXT NOT NULL,
        category TEXT,
        hours REAL NOT NULL,
        notes TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        updated_at TEXT DEFAULT (datetime('now'))
    , make TEXT, model TEXT, year_start INTEGER, year_end INTEGER, generation TEXT);
CREATE TABLE photos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        photo_type TEXT CHECK(photo_type IN ('job', 'inventory', 'vehicle', 'damage', 'parts')),
        reference_id INTEGER,
        file_path TEXT,
        description TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    );
CREATE TABLE customers (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT,
            phone      TEXT,
            email      TEXT,
            notes      TEXT,
            created_at TEXT,
            updated_at TEXT
        );
```
