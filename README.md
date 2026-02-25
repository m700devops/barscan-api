# BarScan API

Backend API for BarScan bar inventory app.

## Features

- **Product Database**: 20+ seeded products with real UPC codes, grows with usage
- **Barcode/UPC Lookup**: Instant product identification
- **Inventory Sessions**: Track scans, voice notes, completion time
- **Par Level Management**: Set minimum stock levels per location
- **Order Generation**: Auto-generate orders based on par vs current stock
- **Variance Alerts**: Flags unusual usage patterns (2x above or 50% below average)
- **Voice Notes**: Record observations during inventory

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```

API runs on http://localhost:8080

## Key Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /` | API info and full endpoint list |
| `GET /health` | Health check |
| `GET /products` | List all products |
| `GET /products/search?q=titos` | Search products |
| `GET /products/barcode/{upc}` | Lookup by barcode |
| `POST /inventory/start?location_id=xyz` | Start inventory session |
| `POST /inventory/{id}/scan` | Add bottle scan |
| `POST /inventory/{id}/generate-order` | Generate order from scans |

## Database Schema

- **products**: Bar products with UPC codes
- **locations**: Bars/venues
- **par_levels**: Minimum stock per location
- **inventory_sessions**: Inventory counts
- **scans**: Individual bottle scans
- **voice_notes**: Audio observations
- **orders**: Generated purchase orders
- **usage_history**: For variance tracking

## Seeded Products

Tito's, Jameson, Grey Goose, Patrón, Jack Daniel's, Bacardi, Tanqueray, 
Jose Cuervo, Absolut, Crown Royal, Hennessy, Captain Morgan, Smirnoff, 
Jim Beam, Fireball, Malibu, Ketel One, Don Julio, Maker's Mark, Bombay Sapphire

## Deploy

Deployed on Render at https://barscan-api.onrender.com
