# Backend Helper Scripts & Data (`backend/temp/`)

This directory contains database management and seeding utilities, Shopee API tools, and reference Excel datasets.

All scripts use [PEP 723](https://peps.python.org/pep-0723/) inline script metadata, allowing them to be run directly via `uv run` with self-contained dependencies—no virtual environment setup required.

---

## Quick Reference

| Script | Purpose | Command |
| :--- | :--- | :--- |
| `db_helper.py` | **Unified DB Helper**: Update or Seed any/all warehouse tables from Excel | `uv run temp/db_helper.py <table> --file <path> [options]` |
| `seed_mock_order.py` | Seed offline mock Shopee order `250801MOCK0001` | `uv run temp/seed_mock_order.py` |
| `shopee_request.py` | Execute arbitrary Shopee Open API v2 requests | `uv run temp/shopee_request.py <path> [params]` |
| `shopee_order_details.py` | Batch fetch Shopee order details by SN | `uv run temp/shopee_order_details.py <order_sns...>` |
| `shopee_get_token.py` | Exchange Shopee OAuth code for shop access/refresh tokens | `uv run temp/shopee_get_token.py <code>` |

---

## Unified Database Helper (`db_helper.py`)

`db_helper.py` is the single CLI utility for managing warehouse data. It consolidates all seeding and incremental update tasks with automatic preflight validation, flexible column synonym mapping, multi-sheet auto-detection, and transactional safety.

### 1. Basic Usage & Modes

```bash
uv run temp/db_helper.py <table> --file <path> [options]
```

- **Update Mode (Default)**: Safe, non-destructive upsert (`ON CONFLICT DO UPDATE`) or targeted table refresh without truncating unreferenced rows or unrelated tables.
- **Seed Mode (`--seed`, `-S`)**: Wipes and reseeds the target table(s) from the dataset.
- **Dry Run (Default)**: Validates files, sheet structure, and foreign keys without modifying the database.
- **Apply Changes (`--apply`)**: Executes the database modifications inside a single transaction.

---

### 2. Supported Tables & Aliases

| Target Table | Canonical Name | Supported Aliases | Description |
| :--- | :--- | :--- | :--- |
| `warehouse.items` | `items` | `item`, `msbarang`, `barang`, `warehouse_items`, `i` | Warehouse item master list |
| `warehouse.stocks` | `stocks` | `stock`, `stk`, `s` | Inventory stocks & default bin locations |
| `warehouse.bom_headers` | `bom_headers` | `bom_header`, `bh`, `std_headers`, `std_header` | Standard BOM parent headers |
| `warehouse.bom_details` | `bom_details` | `bom_detail`, `bd`, `std_details`, `std_detail` | Standard BOM component details |
| Standard BOM (both) | `bom` | `boms`, `standard_bom`, `std_bom`, `b` | Standard BOM headers and details |
| Marketplace BOM | `bom_marketplace` | `mp`, `marketplace_bom`, `mp_bom`, `mpbom`, `marketplace`, `both`, `bhm`, `bdm`, `header`, `detail` | Marketplace BOM headers and details (always requires both sheets/tables) |
| `warehouse.shopee_items` | `shopee_items` | `shopee_item`, `shopee`, `ms_shopee`, `msshopee`, `si`, `mbs` | Shopee item variations & SKU mappings |
| All Tables | `all` | `full`, `a` | All warehouse tables |

---

### 3. Command-Line Options

| Option | Shorthand | Description |
| :--- | :--- | :--- |
| `--table <name>` | `-t <name>` | Alternative to positional table argument |
| `--seed` | `-S` | Enable seed mode (wipe & reseed). Defaults to update mode |
| `--apply` | | Execute database modifications (default is dry run) |
| `--force` | | Skip preflight foreign key and reference checks |
| `--file <path>` | `-f <path>` | Path to `.xlsx` file (**required**) |
| `--sheet <name>` | `-s <name>` | Explicit sheet name (for single-table operations) |
| `--item-sheet <name>` | | Explicit sheet name for items |
| `--stock-sheet <name>` | | Explicit sheet name for stocks |
| `--bom-header-sheet <name>` | | Explicit sheet name for standard BOM headers |
| `--bom-detail-sheet <name>` | | Explicit sheet name for standard BOM details |
| `--header-sheet <name>` | `--mp-header-sheet` | Explicit sheet name for marketplace BOM headers |
| `--detail-sheet <name>` | `--mp-detail-sheet` | Explicit sheet name for marketplace BOM details |
| `--shopee-sheet <name>` | | Explicit sheet name for Shopee items |

---

### 4. Common Examples

#### Marketplace BOM Operations
> **Note**: Updating or seeding Marketplace BOM requires **both** tables (headers and details). The helper inspects the `Varian` column in the headers sheet: if `Varian` is populated, it resolves `shopee_id` using `IDVarian`; if `Varian` is empty/null, it resolves `shopee_id` using `IDParent`. Detail rows automatically map their reference IDs to the resolved header IDs.

```bash
# Update BOTH marketplace headers and details (dry run):
uv run temp/db_helper.py mp --file temp/new-data.xlsx

# Apply marketplace BOM update (both headers & details):
uv run temp/db_helper.py mp --file temp/new-data.xlsx --apply

# Update marketplace BOM from custom file with custom sheet names:
uv run temp/db_helper.py mp --file "temp/Update BOM 260811.xlsx" --header-sheet "Header" --detail-sheet "Detail" --apply

# Reseed marketplace BOM (wipe & populate headers + details):
uv run temp/db_helper.py mp --file temp/new-data.xlsx --seed --apply
```

#### Warehouse Items & Stocks
```bash
# Upsert items from reference file (dry run):
uv run temp/db_helper.py items --file temp/msbarang.xlsx

# Apply items upsert from new-data.xlsx:
uv run temp/db_helper.py items --file temp/new-data.xlsx --apply

# Seed items & wipe unreferenced items:
uv run temp/db_helper.py items --file temp/new-data.xlsx --seed --apply
```

#### Standard BOM & Shopee Items
```bash
# Update standard BOM (headers + details) from Book1.xlsx:
uv run temp/db_helper.py bom --file temp/Book1.xlsx --apply

# Update Shopee item mappings:
uv run temp/db_helper.py shopee --file temp/Book1.xlsx --apply
```

#### Full Database Reseed
```bash
# Dry run full seed from Book1.xlsx:
uv run temp/db_helper.py all --file temp/Book1.xlsx --seed

# Apply full database reseed:
uv run temp/db_helper.py all --file temp/Book1.xlsx --seed --apply
```

---

## Shopee API Utilities

#### `shopee_request.py`
Executes authenticated Shopee Open API v2 requests with automatic HMAC signature generation, Redis token caching, and rate-limit retries.
```bash
# GET request:
uv run temp/shopee_request.py /api/v2/order/get_order_list '{"page_size":10,"time_range_field":"create_time","time_from":1750000000,"time_to":1760000000,"order_status":"READY_TO_SHIP"}'

# POST request:
uv run temp/shopee_request.py /api/v2/logistics/get_mass_tracking_number '{"package_list":[{"package_number":"12345"}]}' --method POST
```

#### `shopee_order_details.py`
Fetches full order details for given order SNs using the app's sync fields.
```bash
# By SNs:
uv run temp/shopee_order_details.py 250801MOCK0001 250801MOCK0002

# From file (one SN per line):
uv run temp/shopee_order_details.py --file sns.txt
```

#### `shopee_get_token.py`
Exchanges a temporary Shopee OAuth authorization code for initial `access_token` and `refresh_token`.
```bash
uv run temp/shopee_get_token.py <AUTH_CODE>
```

---

## Excel Datasets (Preserved)

- `Book1.xlsx`: Baseline dataset with `MsBarang`, `BOM_Header`, `BOM_Detail`, `BOM_HeaderMarketplace`, `BOM_DetailMarketplace`, `MsBarangShopee`.
- `new-data.xlsx`: Updated dataset containing `msbarang`, `header` (model-level BOM headers), and `detail`.
- `Update BOM 260811.xlsx`: Incremental marketplace BOM updates.
- `BOMDetailMarketplace_260814.xlsx`: Single-sheet incremental marketplace BOM details dataset.
- `msbarang.xlsx`: Item master reference list.

---

## Directory Guidelines & Documentation Protocol

> [!IMPORTANT]
> **Documentation Scope Rule**: Scripts, utilities, datasets, and transient workflows in `backend/temp/` are auxiliary tools and **not** part of standard production runtime codebase workflows.
> - **Do NOT document temp-specific issues, limitations, or workflows in top-level project documentation (e.g. `KNOWN_LIMITATIONS.md` or `docs/`)**.
> - All documentation, limitations, data oddities, and logic changes concerning scripts and datasets in `backend/temp/` **must be documented directly in this file (`backend/temp/README.md`)** to avoid cluttering the main project documentation.

---

## Known Issues & Notes for Temp Utilities

### 1. Marketplace BOM Seeding and ID Resolution (`db_helper.py`)
- **Background / Issue**: Marketplace BOM tables (`warehouse.bom_headers_marketplace` and `warehouse.bom_details_marketplace`) can experience ID misalignment if headers and details are updated independently or if `IDApps` is erroneously used as an alias for `shopee_id`. Furthermore, items exported from ERP differ in whether `IDVarian` or `IDParent` maps to the actual Shopee ID depending on whether variations exist.
- **Countermeasure & Logic**:
  - The database seeding and update helper (`db_helper.py`) enforces that marketplace BOM operations (`mp`, `bhm`, `bdm`) always process both headers and details sheets simultaneously.
  - Erroneous `IDApps` and `IDVarianApps` aliases have been removed.
  - The `Varian` column in the headers dataset is strictly used as the reference:
    - If `Varian` is populated (not null/empty), `shopee_id` resolves to `IDVarian` (falling back to `IDParent`).
    - If `Varian` is null/empty, `shopee_id` resolves to `IDParent` (falling back to `IDVarian`).
  - Detail rows automatically map their reference IDs (`IDVarian` or `IDParent`) to the resolved header `shopee_id`s before insertion.
- **References**: `backend/temp/db_helper.py`

