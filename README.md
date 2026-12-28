# Jiostar Invoice Register Pipeline & Reporting UI

Automated SFTP-to-PostgreSQL ingestion and Excel reporting pipeline with a Streamlit UI and Docker support.

## Summary of Changes

1. **SQL File Execution & Column Resolution (`queries/`, `query_list.py`)**
   - Extracted all 35 queries into standalone `.sql` files under `queries/{entity}/{report_type}.sql` and mapped them in `QUERY_FILES` inside `query_list.py`.
   - Fixed broken SQL quoting (`rn."..."`, `final_report."..."`, `"originalServiceEndDate"`, `"processedBy"`, `"transactionDate"`, `"transactionTime"`).
   - `query_selection()` and `query_selection_by_file()` load the `.sql` file dynamically, bind the active month's `{schema_name}.{table_name}` (with `source_name` filtering for single-file reports), and auto-resolve column names via `resolve_sql_columns()` against `information_schema.columns` (supporting both camelCase and snake_case table schemas).

2. **SFTP & PostgreSQL Operations (`sftp_db_operations.py`, `table_processing.py`)**
   - Fixed `get_month_report()` and added `get_report_period()` so day `1` of a month resolves to the previous month.
   - Fixed schema/table existence checks (`check_schema_exists`, `check_table_exists`), table creation (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`, `source_name` index), and `get_table_files()` (returning `[]` when the target table does not yet exist).
   - Added `extract_file_date()`, `filter_month_files()`, `is_uc_file()`, and `get_new_files_for_month()` to filter `.csv`, `.xlsx`, and `.xlsb` files by `YYYY-MM-DD` in the filename for the active reporting year and month, apply `uc_mode` (`exclude` by default to ignore `uc` files such as `bot_gb_uc_daily_YYYY-MM-DD.csv`, `only`, or `both`), and compare against `source_name` values already present in PostgreSQL.
   - Added `download_file_from_sftp()` and `upload_local_file_to_postgres()` so new SFTP files are first dumped locally via `sftp.get()` under `downloads/{month_name}/{entity_name}/`, then ingested from local disk using buffered CSV / streaming `openpyxl` (`read_only=True`) / streaming `pyxlsb` into batched `COPY ... FROM STDIN` (`BATCH_SIZE`, default `50000` or `.env` `BATCH_SIZE`).
   - Added `logger_config.py` using `loguru` for console + rotating file logging (`logs/pipeline.log`).

3. **Pipeline Orchestration & Excel Export (`pipeline.py`, `main.py`)**
   - Configured `ENTITIES` mapping each entity to its SFTP directory, PostgreSQL table (`{entity}_internal_report`), and query entities:
     - `INDIA` -> `INVOICE_REG_PRD/India_Invoice_Reg` -> `india_internal_report` (`india_micro`, `india_w_micro`)
     - `SG` -> `INVOICE_REG_PRD/SG_Invoice_Reg` -> `sg_internal_report` (`sg`)
     - `UK` -> `INVOICE_REG_PRD/GB_Invoice_Reg` -> `uk_internal_report` (`uk`)
     - `Canada` -> `INVOICE_REG_PRD/CA_Invoice_Reg` -> `canada_internal_report` (`canada`)
   - `run_backend_pipeline()` fetches only new SFTP files missing from PostgreSQL and generates `.xlsx` workbooks **only for entities with newly uploaded files**.
   - Exports 7-sheet `.xlsx` reports under `output/{month_name}/`:
     - Monthly workbook: `{query_entity}_{month_name}_report.xlsx`
     - Per-file workbook: `{query_entity}_{file_stem}_report.xlsx`
   - Sheet mapping:
     - `month` -> `monthly_report`
     - `sku` -> `missing_sku`
     - `invoice` -> `invoice_id_missing`
     - `file` -> `file_summary`
     - `worldpay` -> `worldpay_missing`
     - `date` -> `start_end_missing`
     - `duplicate` -> `duplicate_orders`

4. **Streamlit UI (`app.py`)**
   - **Sidebar**: Configure Reference Date, Entities, **UC Raw File Filter** (`Ignore UC files (Without UC only)`, `Only UC files`, `Both (UC and Without UC)`), COPY Batch Size, and connection checks.
   - **Tab 1 (`1. Live Monitor & Logs`)**: Shows live backend pipeline status (`output/pipeline_status.json`), live PostgreSQL per-entity file & row counts, and `loguru` logs (`logs/pipeline.log`) with optional 3-second auto-refresh.
   - **Tab 2 (`2. SFTP Sync (New Files Only)`)**: Scans SFTP month files vs PostgreSQL `source_name` entries, previews pending files, and runs `run_backend_pipeline()` with real-time batch and query logs.
   - **Tab 3 (`3. Generate Reports`)**: Supports both **Monthly Report (Full Month)** and **Single File Report (By source_name)** with sheet previews and `.xlsx` downloads.
   - **Tab 4 (`4. Output Files & Cleanup`)**: Lists and lets you download generated `.xlsx` files from `output/{month_name}/`, push generated reports and/or raw downloaded files to `{NETWORK_DRIVE_DIR}/{entity}/{month_name}/`, and choose which local staging folders (`downloads/`) or report folders (`output/`) to delete after reports finish.

5. **Docker & Dependencies (`requirements.txt`, `Dockerfile`, `docker-compose.yml`, `.dockerignore`)**
   - Packaged backend CLI and Streamlit UI in a single container image with `./output:/app/output`, `./downloads:/app/downloads`, and `./logs:/app/logs` volume mounts.

---

## Configuration (`.env`)

Ensure `.env` in the project root defines your SFTP and PostgreSQL credentials:

- **SFTP**: `SFTP_HOST`, `SFTP_PORT`, `SFTP_USER`, `SFTP_PASSWORD`
- **PostgreSQL**: `PG_HOST` (or `DB_HOST`), `PG_PORT` (or `DB_PORT`), `PG_DATABASE` (or `DB_NAME`), `PG_USER` (or `DB_USER`), `PG_PASSWORD` (or `DB_PASSWORD`)
- **Ingestion / Paths (optional)**: `BATCH_SIZE` (default `50000`), `DOWNLOAD_DIR` (default `./downloads`), `OUTPUT_DIR` (default `./output`), `LOG_DIR` (default `./logs`), `NETWORK_DRIVE_DIR` (parent directory on your network drive; UI pushes into `{NETWORK_DRIVE_DIR}/{entity}/{month_name}/`)

---

## Commands to Run

### Option 1: Docker / Docker Compose (Recommended)

Build the image:

```bash
docker compose build
```

Run the backend sync & report job once (pushes only new SFTP files and generates reports only for entities with new files):

```bash
docker compose run --rm backend
```

Run the backend with custom CLI options (e.g., specific entities, `both` monthly + per-file reports, or a specific reference date):

```bash
docker compose run --rm backend python main.py --mode both
docker compose run --rm backend python main.py --entities INDIA SG --date 2026-12-10
```

Start the Streamlit UI (accessible at `http://localhost:8501`):

```bash
docker compose up ui
```

Stop the Streamlit UI:

```bash
docker compose down
```

### Option 2: Local Python Environment

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell)**:
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **Linux / macOS**:
  ```bash
  source .venv/bin/activate
  ```

Install requirements:

```bash
pip install -r requirements.txt
```

Run the backend pipeline:

```bash
python main.py
```

Backend CLI options:

```bash
python main.py --entities INDIA SG UK Canada --mode monthly --batch-size 50000
python main.py --mode per_file
python main.py --mode both --date 2026-12-10 --output-dir ./output
```

Launch the Streamlit UI:

```bash
streamlit run app.py
```
