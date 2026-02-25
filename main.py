from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Literal
from datetime import datetime, timedelta
import sqlite3
import uuid
import json
import os

app = FastAPI(title="BarScan API", version="1.0.0")

# CORS for mobile app
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "barscan.db"

def get_db():
    """Get database connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database with all tables."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Users table
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT UNIQUE,
            name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Locations (bars) table
    c.execute('''
        CREATE TABLE IF NOT EXISTS locations (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            name TEXT NOT NULL,
            address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Products table
    c.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            brand TEXT,
            category TEXT,
            upc TEXT UNIQUE,
            size_ml INTEGER,
            scan_count INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Par levels (minimum stock per location)
    c.execute('''
        CREATE TABLE IF NOT EXISTS par_levels (
            location_id TEXT,
            product_id TEXT,
            par_quantity INTEGER DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (location_id, product_id),
            FOREIGN KEY (location_id) REFERENCES locations(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    ''')
    
    # Inventory sessions
    c.execute('''
        CREATE TABLE IF NOT EXISTS inventory_sessions (
            id TEXT PRIMARY KEY,
            location_id TEXT,
            user_id TEXT,
            status TEXT DEFAULT 'active',
            started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP,
            duration_seconds INTEGER,
            FOREIGN KEY (location_id) REFERENCES locations(id)
        )
    ''')
    
    # Scans (bottle scans during inventory)
    c.execute('''
        CREATE TABLE IF NOT EXISTS scans (
            id TEXT PRIMARY KEY,
            session_id TEXT,
            product_id TEXT,
            level TEXT NOT NULL,
            level_decimal REAL NOT NULL,
            detection_method TEXT,
            photo_url TEXT,
            scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES inventory_sessions(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    ''')
    
    # Voice notes
    c.execute('''
        CREATE TABLE IF NOT EXISTS voice_notes (
            id TEXT PRIMARY KEY,
            session_id TEXT,
            transcript TEXT,
            linked_product_id TEXT,
            recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES inventory_sessions(id),
            FOREIGN KEY (linked_product_id) REFERENCES products(id)
        )
    ''')
    
    # Orders
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            session_id TEXT,
            location_id TEXT,
            status TEXT DEFAULT 'draft',
            items_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES inventory_sessions(id),
            FOREIGN KEY (location_id) REFERENCES locations(id)
        )
    ''')
    
    # Usage history for variance tracking
    c.execute('''
        CREATE TABLE IF NOT EXISTS usage_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            location_id TEXT,
            product_id TEXT,
            quantity_used REAL,
            period_start DATE,
            period_end DATE,
            FOREIGN KEY (location_id) REFERENCES locations(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    ''')
    
    conn.commit()
    conn.close()

def seed_products():
    """Seed database with common bar products."""
    products = [
        ("Tito's Handmade Vodka", "Tito's", "Vodka", "619947000006", 750),
        ("Jameson Irish Whiskey", "Jameson", "Whiskey", "080432400606", 750),
        ("Grey Goose Vodka", "Grey Goose", "Vodka", "080480000055", 750),
        ("Patrón Silver Tequila", "Patrón", "Tequila", "072510000055", 750),
        ("Jack Daniel's Old No. 7", "Jack Daniel's", "Whiskey", "082184090008", 750),
        ("Bacardi Superior Rum", "Bacardi", "Rum", "080480000108", 750),
        ("Tanqueray London Dry Gin", "Tanqueray", "Gin", "080480000162", 750),
        ("Jose Cuervo Especial", "Jose Cuervo", "Tequila", "080480000238", 750),
        ("Absolut Vodka", "Absolut", "Vodka", "835229001505", 750),
        ("Crown Royal Canadian Whisky", "Crown Royal", "Whiskey", "082000000060", 750),
        ("Hennessy VS Cognac", "Hennessy", "Cognac", "080480000403", 750),
        ("Captain Morgan Original Spiced Rum", "Captain Morgan", "Rum", "080480000489", 750),
        ("Smirnoff No. 21 Vodka", "Smirnoff", "Vodka", "082000000130", 750),
        ("Jim Beam Bourbon", "Jim Beam", "Whiskey", "080686900010", 750),
        ("Fireball Cinnamon Whisky", "Fireball", "Whiskey", "088004023540", 750),
        ("Malibu Coconut Rum", "Malibu", "Rum", "089540000010", 750),
        ("Ketel One Vodka", "Ketel One", "Vodka", "080480000664", 750),
        ("Don Julio Blanco Tequila", "Don Julio", "Tequila", "080480000720", 750),
        ("Maker's Mark Bourbon", "Maker's Mark", "Whiskey", "085246000108", 750),
        ("Bombay Sapphire Gin", "Bombay Sapphire", "Gin", "080480000849", 750),
    ]
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    for name, brand, category, upc, size in products:
        try:
            c.execute('''
                INSERT OR IGNORE INTO products (id, name, brand, category, upc, size_ml)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (str(uuid.uuid4())[:8], name, brand, category, upc, size))
        except:
            pass
    
    conn.commit()
    conn.close()

def level_to_decimal(level: str) -> float:
    """Convert level string to decimal."""
    levels = {
        "full": 1.0,
        "3/4": 0.75,
        "half": 0.5,
        "1/4": 0.25,
        "empty": 0.0
    }
    return levels.get(level.lower(), 0.5)

def check_variance(location_id: str, product_id: str, current_usage: float) -> Optional[str]:
    """Check if usage is outside normal range. Returns alert message or None."""
    conn = get_db()
    c = conn.cursor()
    
    # Get 4-week average
    four_weeks_ago = (datetime.now() - timedelta(days=28)).strftime('%Y-%m-%d')
    c.execute('''
        SELECT AVG(quantity_used) as avg_usage
        FROM usage_history
        WHERE location_id = ? AND product_id = ? AND period_start >= ?
    ''', (location_id, product_id, four_weeks_ago))
    
    row = c.fetchone()
    conn.close()
    
    if not row or row['avg_usage'] is None or row['avg_usage'] == 0:
        return None
    
    avg_usage = row['avg_usage']
    
    # Check if 2x above average
    if current_usage >= avg_usage * 2:
        return f"High usage: {current_usage:.1f} vs avg {avg_usage:.1f} (2x+ above normal)"
    
    # Check if 50% below average
    if current_usage <= avg_usage * 0.5:
        return f"Low usage: {current_usage:.1f} vs avg {avg_usage:.1f} (50%+ below normal)"
    
    return None

# Initialize on startup
init_db()
seed_products()

# ============================================================================
# ROOT ENDPOINTS
# ============================================================================

@app.get("/")
async def root():
    """API info and endpoint list."""
    return {
        "name": "BarScan API",
        "version": "1.0.0",
        "endpoints": {
            "health": "GET /health",
            "products": {
                "list": "GET /products?category=",
                "search": "GET /products/search?q=",
                "barcode": "GET /products/barcode/{upc}",
                "add": "POST /products",
                "increment_scan": "POST /products/{id}/increment-scan"
            },
            "locations": {
                "list": "GET /locations",
                "create": "POST /locations",
                "par_levels": "GET /locations/{id}/par-levels",
                "set_par": "POST /locations/{id}/par-levels"
            },
            "inventory": {
                "start": "POST /inventory/start?location_id=",
                "get": "GET /inventory/{session_id}",
                "scan": "POST /inventory/{session_id}/scan",
                "voice": "POST /inventory/{session_id}/voice",
                "complete": "POST /inventory/{session_id}/complete"
            },
            "orders": {
                "generate": "POST /inventory/{session_id}/generate-order",
                "get": "GET /orders/{order_id}",
                "export": "POST /orders/{order_id}/export?format="
            },
            "sync": {
                "sync": "POST /sync",
                "get": "GET /sync/{location_id}"
            }
        }
    }

@app.get("/health")
async def health():
    """Health check."""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

# ============================================================================
# PRODUCT ENDPOINTS
# ============================================================================

class ProductCreate(BaseModel):
    name: str
    brand: Optional[str] = None
    category: Optional[str] = None
    upc: Optional[str] = None
    size_ml: Optional[int] = None

@app.get("/products")
async def list_products(category: Optional[str] = None):
    """List all products, optional category filter."""
    conn = get_db()
    c = conn.cursor()
    
    if category:
        c.execute('SELECT * FROM products WHERE category = ? ORDER BY scan_count DESC', (category,))
    else:
        c.execute('SELECT * FROM products ORDER BY scan_count DESC')
    
    rows = c.fetchall()
    conn.close()
    
    return {"products": [dict(row) for row in rows], "count": len(rows)}

@app.get("/products/search")
async def search_products(q: str):
    """Search by name, brand, or UPC."""
    conn = get_db()
    c = conn.cursor()
    
    search = f"%{q}%"
    c.execute('''
        SELECT * FROM products 
        WHERE name LIKE ? OR brand LIKE ? OR upc LIKE ?
        ORDER BY scan_count DESC
    ''', (search, search, search))
    
    rows = c.fetchall()
    conn.close()
    
    return {"products": [dict(row) for row in rows], "query": q}

@app.get("/products/barcode/{upc}")
async def get_product_by_barcode(upc: str):
    """Lookup by barcode."""
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM products WHERE upc = ?', (upc,))
    row = c.fetchone()
    conn.close()
    
    if not row:
        raise HTTPException(status_code=404, detail="Product not found")
    
    return dict(row)

@app.post("/products")
async def create_product(product: ProductCreate):
    """Add new product (user-submitted)."""
    conn = get_db()
    c = conn.cursor()
    
    product_id = str(uuid.uuid4())[:8]
    c.execute('''
        INSERT INTO products (id, name, brand, category, upc, size_ml)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (product_id, product.name, product.brand, product.category, product.upc, product.size_ml))
    
    conn.commit()
    conn.close()
    
    return {"id": product_id, "message": "Product added", "product": product.dict()}

@app.post("/products/{product_id}/increment-scan")
async def increment_scan_count(product_id: str):
    """Track popularity."""
    conn = get_db()
    c = conn.cursor()
    c.execute('UPDATE products SET scan_count = scan_count + 1 WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    return {"message": "Scan count incremented"}

# ============================================================================
# LOCATION ENDPOINTS
# ============================================================================

class LocationCreate(BaseModel):
    user_id: Optional[str] = None
    name: str
    address: Optional[str] = None

class ParLevelSet(BaseModel):
    product_id: str
    par_quantity: int

@app.post("/locations")
async def create_location(location: LocationCreate):
    """Create location (bar)."""
    conn = get_db()
    c = conn.cursor()
    
    location_id = str(uuid.uuid4())[:8]
    c.execute('''
        INSERT INTO locations (id, user_id, name, address)
        VALUES (?, ?, ?, ?)
    ''', (location_id, location.user_id, location.name, location.address))
    
    conn.commit()
    conn.close()
    
    return {"id": location_id, "message": "Location created"}

@app.get("/locations")
async def list_locations(user_id: Optional[str] = None):
    """List user's locations."""
    conn = get_db()
    c = conn.cursor()
    
    if user_id:
        c.execute('SELECT * FROM locations WHERE user_id = ?', (user_id,))
    else:
        c.execute('SELECT * FROM locations')
    
    rows = c.fetchall()
    conn.close()
    
    return {"locations": [dict(row) for row in rows]}

@app.get("/locations/{location_id}/par-levels")
async def get_par_levels(location_id: str):
    """Get par levels for location."""
    conn = get_db()
    c = conn.cursor()
    
    c.execute('''
        SELECT pl.*, p.name as product_name, p.brand as product_brand
        FROM par_levels pl
        JOIN products p ON pl.product_id = p.id
        WHERE pl.location_id = ?
    ''', (location_id,))
    
    rows = c.fetchall()
    conn.close()
    
    return {"par_levels": [dict(row) for row in rows]}

@app.post("/locations/{location_id}/par-levels")
async def set_par_level(location_id: str, par: ParLevelSet):
    """Set par level for a product."""
    conn = get_db()
    c = conn.cursor()
    
    c.execute('''
        INSERT OR REPLACE INTO par_levels (location_id, product_id, par_quantity, updated_at)
        VALUES (?, ?, ?, ?)
    ''', (location_id, par.product_id, par.par_quantity, datetime.now().isoformat()))
    
    conn.commit()
    conn.close()
    
    return {"message": "Par level set"}

# ============================================================================
# INVENTORY ENDPOINTS
# ============================================================================

class ScanCreate(BaseModel):
    product_id: str
    level: Literal["full", "3/4", "half", "1/4", "empty"]
    detection_method: Optional[str] = "manual"
    photo_url: Optional[str] = None

class VoiceNoteCreate(BaseModel):
    transcript: str
    linked_product_id: Optional[str] = None

@app.post("/inventory/start")
async def start_inventory(location_id: str, user_id: Optional[str] = None):
    """Start inventory session."""
    conn = get_db()
    c = conn.cursor()
    
    session_id = str(uuid.uuid4())[:8]
    c.execute('''
        INSERT INTO inventory_sessions (id, location_id, user_id, status, started_at)
        VALUES (?, ?, ?, 'active', ?)
    ''', (session_id, location_id, user_id, datetime.now().isoformat()))
    
    conn.commit()
    conn.close()
    
    return {"session_id": session_id, "location_id": location_id, "status": "active"}

@app.get("/inventory/{session_id}")
async def get_inventory_session(session_id: str):
    """Get session with all scans and voice notes."""
    conn = get_db()
    c = conn.cursor()
    
    # Get session
    c.execute('SELECT * FROM inventory_sessions WHERE id = ?', (session_id,))
    session = c.fetchone()
    
    if not session:
        conn.close()
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get scans
    c.execute('''
        SELECT s.*, p.name as product_name
        FROM scans s
        JOIN products p ON s.product_id = p.id
        WHERE s.session_id = ?
        ORDER BY s.scanned_at
    ''', (session_id,))
    scans = c.fetchall()
    
    # Get voice notes
    c.execute('SELECT * FROM voice_notes WHERE session_id = ? ORDER BY recorded_at', (session_id,))
    voice_notes = c.fetchall()
    
    conn.close()
    
    return {
        "session": dict(session),
        "scans": [dict(row) for row in scans],
        "voice_notes": [dict(row) for row in voice_notes]
    }

@app.post("/inventory/{session_id}/scan")
async def add_scan(session_id: str, scan: ScanCreate):
    """Add bottle scan."""
    conn = get_db()
    c = conn.cursor()
    
    scan_id = str(uuid.uuid4())[:8]
    level_decimal = level_to_decimal(scan.level)
    
    c.execute('''
        INSERT INTO scans (id, session_id, product_id, level, level_decimal, detection_method, photo_url)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (scan_id, session_id, scan.product_id, scan.level, level_decimal, scan.detection_method, scan.photo_url))
    
    # Increment product scan count
    c.execute('UPDATE products SET scan_count = scan_count + 1 WHERE id = ?', (scan.product_id,))
    
    conn.commit()
    conn.close()
    
    return {"scan_id": scan_id, "level_decimal": level_decimal}

@app.post("/inventory/{session_id}/voice")
async def add_voice_note(session_id: str, note: VoiceNoteCreate):
    """Add voice note."""
    conn = get_db()
    c = conn.cursor()
    
    note_id = str(uuid.uuid4())[:8]
    c.execute('''
        INSERT INTO voice_notes (id, session_id, transcript, linked_product_id)
        VALUES (?, ?, ?, ?)
    ''', (note_id, session_id, note.transcript, note.linked_product_id))
    
    conn.commit()
    conn.close()
    
    return {"note_id": note_id}

@app.post("/inventory/{session_id}/complete")
async def complete_inventory(session_id: str):
    """Mark session complete, calculate duration."""
    conn = get_db()
    c = conn.cursor()
    
    # Get start time
    c.execute('SELECT started_at FROM inventory_sessions WHERE id = ?', (session_id,))
    row = c.fetchone()
    
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Session not found")
    
    started = datetime.fromisoformat(row['started_at'])
    completed = datetime.now()
    duration = int((completed - started).total_seconds())
    
    c.execute('''
        UPDATE inventory_sessions
        SET status = 'completed', completed_at = ?, duration_seconds = ?
        WHERE id = ?
    ''', (completed.isoformat(), duration, session_id))
    
    conn.commit()
    conn.close()
    
    return {"message": "Session completed", "duration_seconds": duration}

# ============================================================================
# ORDER ENDPOINTS
# ============================================================================

@app.post("/inventory/{session_id}/generate-order")
async def generate_order(session_id: str):
    """Compare scans to par levels, generate order with variance alerts."""
    conn = get_db()
    c = conn.cursor()
    
    # Get session
    c.execute('SELECT location_id FROM inventory_sessions WHERE id = ?', (session_id,))
    session = c.fetchone()
    
    if not session:
        conn.close()
        raise HTTPException(status_code=404, detail="Session not found")
    
    location_id = session['location_id']
    
    # Get par levels for this location
    c.execute('SELECT product_id, par_quantity FROM par_levels WHERE location_id = ?', (location_id,))
    par_levels = {row['product_id']: row['par_quantity'] for row in c.fetchall()}
    
    # Get latest scan for each product in this session
    c.execute('''
        SELECT product_id, level_decimal, scanned_at
        FROM scans
        WHERE session_id = ?
        ORDER BY scanned_at DESC
    ''', (session_id,))
    scans = c.fetchall()
    
    # Calculate current inventory (assume full bottles, partial based on scan)
    current_inventory = {}
    for scan in scans:
        if scan['product_id'] not in current_inventory:
            current_inventory[scan['product_id']] = scan['level_decimal']
    
    # Generate order
    order_items = []
    for product_id, par_qty in par_levels.items():
        current_qty = current_inventory.get(product_id, 0)
        needed = par_qty - current_qty
        
        if needed > 0:
            # Check variance
            variance_alert = check_variance(location_id, product_id, needed)
            
            # Get product info
            c.execute('SELECT name, brand FROM products WHERE id = ?', (product_id,))
            product = c.fetchone()
            
            order_items.append({
                "product_id": product_id,
                "product_name": product['name'] if product else "Unknown",
                "brand": product['brand'] if product else None,
                "current_level": current_qty,
                "par_level": par_qty,
                "order_quantity": int(needed),
                "variance_alert": variance_alert
            })
    
    # Create order
    order_id = str(uuid.uuid4())[:8]
    c.execute('''
        INSERT INTO orders (id, session_id, location_id, items_json)
        VALUES (?, ?, ?, ?)
    ''', (order_id, session_id, location_id, json.dumps(order_items)))
    
    conn.commit()
    conn.close()
    
    return {"order_id": order_id, "items": order_items, "total_items": len(order_items)}

@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    """Get order details."""
    conn = get_db()
    c = conn.cursor()
    
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    row = c.fetchone()
    conn.close()
    
    if not row:
        raise HTTPException(status_code=404, detail="Order not found")
    
    return {
        "order": dict(row),
        "items": json.loads(row['items_json'])
    }

@app.post("/orders/{order_id}/export")
async def export_order(order_id: str, format: Literal["json", "text"] = "json"):
    """Export as json or text."""
    conn = get_db()
    c = conn.cursor()
    
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    row = c.fetchone()
    conn.close()
    
    if not row:
        raise HTTPException(status_code=404, detail="Order not found")
    
    items = json.loads(row['items_json'])
    
    if format == "text":
        lines = ["BAR ORDER", "=" * 40, ""]
        for item in items:
            lines.append(f"{item['product_name']} - Qty: {item['order_quantity']}")
            if item.get('variance_alert'):
                lines.append(f"  ⚠️ {item['variance_alert']}")
        lines.append("")
        lines.append(f"Total items: {len(items)}")
        return {"format": "text", "content": "\n".join(lines)}
    
    return {"format": "json", "order": dict(row), "items": items}

# ============================================================================
# SYNC ENDPOINTS
# ============================================================================

@app.post("/sync")
async def sync_data(data: dict):
    """Sync local device data to cloud."""
    # For now, just acknowledge receipt
    return {"status": "synced", "timestamp": datetime.now().isoformat(), "records_received": len(data)}

@app.get("/sync/{location_id}")
async def get_sync_data(location_id: str):
    """Get latest data for location."""
    conn = get_db()
    c = conn.cursor()
    
    # Get par levels
    c.execute('''
        SELECT pl.*, p.name, p.brand, p.upc
        FROM par_levels pl
        JOIN products p ON pl.product_id = p.id
        WHERE pl.location_id = ?
    ''', (location_id,))
    par_levels = c.fetchall()
    
    # Get recent inventory sessions
    c.execute('''
        SELECT * FROM inventory_sessions
        WHERE location_id = ?
        ORDER BY started_at DESC
        LIMIT 10
    ''', (location_id,))
    sessions = c.fetchall()
    
    conn.close()
    
    return {
        "location_id": location_id,
        "par_levels": [dict(row) for row in par_levels],
        "recent_sessions": [dict(row) for row in sessions]
    }

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)
