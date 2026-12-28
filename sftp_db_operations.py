import csv
import io
import os
import re
import stat
import time
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

import openpyxl
import paramiko
import pyxlsb
from dotenv import load_dotenv
from psycopg2 import sql

from logger_config import logger
from table_processing import (
    check_table_exists,
    get_existing_columns,
    get_postgres_connection,
)

load_dotenv()

SFTP_HOST = os.getenv("SFTP_HOST")
SFTP_PORT = int(os.getenv("SFTP_PORT") or 22)
SFTP_USER = os.getenv("SFTP_USER")
SFTP_PASSWORD = os.getenv("SFTP_PASSWORD")

BATCH_SIZE = int(os.getenv("BATCH_SIZE") or 50000)
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xlsb"}
DATE_PATTERN = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
UC_TOKEN_PATTERN = re.compile(r"(?:^|[^a-z])uc(?:[^a-z]|$)", re.IGNORECASE)
VALID_UC_MODES = {"exclude", "only", "both"}
LOCAL_FILE_BUFFER_BYTES = 4 * 1024 * 1024  # 4 MB OS read buffer

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DOWNLOAD_DIR = Path(os.getenv("DOWNLOAD_DIR") or (BASE_DIR / "downloads"))


def get_sftp_connection(
    sftp_host=SFTP_HOST,
    sftp_port=SFTP_PORT,
    sftp_user=SFTP_USER,
    sftp_password=SFTP_PASSWORD,
):
    """Open and return an authenticated (sftp, transport) pair."""
    logger.debug(f"Connecting to SFTP {sftp_host}:{sftp_port}")
    transport = paramiko.Transport((sftp_host, int(sftp_port)))
    transport.default_window_size = 2147483647
    transport.packetizer.REKEY_BYTES = pow(2, 40)
    transport.packetizer.REKEY_PACKETS = pow(2, 40)
    transport.connect(username=sftp_user, password=sftp_password)
    sftp = paramiko.SFTPClient.from_transport(transport)
    return sftp, transport


@contextmanager
def sftp_session():
    """Context manager that opens and cleanly closes an SFTP connection."""
    sftp, transport = get_sftp_connection()
    try:
        yield sftp
    finally:
        try:
            sftp.close()
        finally:
            transport.close()


def get_files_list(directory: str, sftp=None) -> list[str]:
    """Return sorted regular filenames inside the given SFTP directory."""
    if sftp is not None:
        attrs = sftp.listdir_attr(directory)
        return sorted(
            attr.filename
            for attr in attrs
            if not stat.S_ISDIR(attr.st_mode)
        )

    with sftp_session() as client:
        attrs = client.listdir_attr(directory)
        return sorted(
            attr.filename
            for attr in attrs
            if not stat.S_ISDIR(attr.st_mode)
        )


def get_report_period(target_date: date | None = None) -> tuple[int, int, str]:
    """Return (year, month, month_name); on day 1, resolves to the previous month."""
    ref_date = target_date or date.today()
    if ref_date.day == 1:
        ref_date = ref_date - timedelta(days=1)
    return ref_date.year, ref_date.month, ref_date.strftime("%b")


def get_month_report(target_date: date | None = None) -> tuple[int, str]:
    """Return (month, month_name) for the active reporting month."""
    _, month, month_name = get_report_period(target_date)
    return month, month_name


def extract_file_date(filename: str) -> date | None:
    """Extract the YYYY-MM-DD date from a filename, or None if invalid/missing."""
    match = DATE_PATTERN.search(filename)
    if not match:
        return None
    year, month, day = map(int, match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def is_uc_file(filename: str) -> bool:
    """Return True if the filename contains 'uc' as a token (e.g. bot_gb_uc_daily_...)."""
    return bool(UC_TOKEN_PATTERN.search(Path(filename).stem))


def filter_month_files(
    file_list: list[str],
    year: int,
    month: int,
    uc_mode: str = "exclude",
) -> list[str]:
    """
    Filter supported SFTP files (.csv/.xlsx/.xlsb) whose YYYY-MM-DD matches (year, month).

    uc_mode:
      - 'exclude' (default): ignore files containing 'uc'
      - 'only': include only files containing 'uc'
      - 'both': include both 'uc' and non-'uc' files
    """
    if uc_mode not in VALID_UC_MODES:
        raise ValueError(f"Invalid uc_mode={uc_mode!r}; expected one of {sorted(VALID_UC_MODES)}")

    matched: list[tuple[date, str]] = []
    for fname in file_list:
        ext = Path(fname).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            continue
        file_dt = extract_file_date(fname)
        if not (file_dt and file_dt.year == year and file_dt.month == month):
            continue
        has_uc = is_uc_file(fname)
        if uc_mode == "exclude" and has_uc:
            continue
        if uc_mode == "only" and not has_uc:
            continue
        matched.append((file_dt, fname))
    matched.sort(key=lambda item: (item[0], item[1]))
    return [fname for _, fname in matched]


def create_schema_if_not_exists(schema_name: str, conn=None) -> str:
    """Create the PostgreSQL schema if it does not already exist."""
    owns_conn = conn is None
    if owns_conn:
        conn = get_postgres_connection()

    try:
        query = sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(
            sql.Identifier(schema_name)
        )
        with conn.cursor() as cursor:
            cursor.execute(query)
        conn.commit()
        logger.debug(f"Ensured schema '{schema_name}' exists")
        return "pass"
    except Exception as exc:
        conn.rollback()
        logger.exception(f"Schema creation failed for '{schema_name}': {exc}")
        return "fail"
    finally:
        if owns_conn:
            conn.close()


def create_table_if_not_exists(
    schema_name: str,
    table_name: str,
    headers: list[str],
    conn=None,
) -> None:
    """Create target table if missing, or add only missing TEXT columns without redundant locks."""
    owns_conn = conn is None
    if owns_conn:
        conn = get_postgres_connection()

    try:
        table_exists = check_table_exists(conn, schema_name, table_name)
        with conn.cursor() as cursor:
            if not table_exists:
                columns = [sql.SQL("{} TEXT").format(sql.Identifier(col)) for col in headers]
                create_query = sql.SQL("CREATE TABLE IF NOT EXISTS {}.{} ({})").format(
                    sql.Identifier(schema_name),
                    sql.Identifier(table_name),
                    sql.SQL(", ").join(columns),
                )
                index_name = f"idx_{table_name}_source_name"
                index_query = sql.SQL(
                    "CREATE INDEX IF NOT EXISTS {} ON {}.{} (source_name)"
                ).format(
                    sql.Identifier(index_name),
                    sql.Identifier(schema_name),
                    sql.Identifier(table_name),
                )
                cursor.execute(create_query)
                cursor.execute(index_query)
                logger.info(
                    f"Created table {schema_name}.{table_name} with {len(headers)} columns"
                )
            else:
                existing_cols = get_existing_columns(conn, schema_name, table_name)
                missing_cols = [col for col in headers if col not in existing_cols]
                for col in missing_cols:
                    alter_query = sql.SQL(
                        "ALTER TABLE {}.{} ADD COLUMN IF NOT EXISTS {} TEXT"
                    ).format(
                        sql.Identifier(schema_name),
                        sql.Identifier(table_name),
                        sql.Identifier(col),
                    )
                    cursor.execute(alter_query)
                if missing_cols:
                    logger.info(
                        f"Added {len(missing_cols)} new column(s) to {schema_name}.{table_name}: {missing_cols}"
                    )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        if owns_conn:
            conn.close()


def get_table_files(schema_name: str, table_name: str, conn=None) -> list[str]:
    """Return sorted distinct source_name values already uploaded to schema_name.table_name."""
    owns_conn = conn is None
    if owns_conn:
        conn = get_postgres_connection()

    try:
        if not check_table_exists(conn, schema_name, table_name):
            return []
        query = sql.SQL(
            "SELECT DISTINCT source_name FROM {}.{} "
            "WHERE source_name IS NOT NULL ORDER BY source_name"
        ).format(sql.Identifier(schema_name), sql.Identifier(table_name))
        with conn.cursor() as cursor:
            cursor.execute(query)
            return [row[0] for row in cursor.fetchall()]
    finally:
        if owns_conn:
            conn.close()


def get_new_files_for_month(
    directory: str,
    schema_name: str,
    table_name: str,
    year: int,
    month: int,
    sftp=None,
    conn=None,
    uc_mode: str = "exclude",
) -> tuple[list[str], list[str], list[str]]:
    """Return (month_files, uploaded_files, new_files) by comparing SFTP vs Postgres."""
    all_files = get_files_list(directory, sftp=sftp)
    month_files = filter_month_files(all_files, year, month, uc_mode=uc_mode)
    uploaded_files = get_table_files(schema_name, table_name, conn=conn)
    uploaded_set = set(uploaded_files)
    new_files = [f for f in month_files if f not in uploaded_set]
    logger.info(
        f"Scan {directory} (uc_mode={uc_mode}) -> {len(month_files)} month file(s), "
        f"{len(uploaded_files)} in {schema_name}.{table_name}, {len(new_files)} new"
    )
    return month_files, uploaded_files, new_files


def _emit(progress_callback, message: str) -> None:
    if progress_callback:
        progress_callback(message)


def download_file_from_sftp(
    remote_file: str,
    local_path: Path,
    sftp=None,
    progress_callback=None,
) -> Path:
    """Download an entire file directly from SFTP to local_path using sftp.get()."""
    local_path = Path(local_path)
    local_path.parent.mkdir(parents=True, exist_ok=True)
    file_name = os.path.basename(remote_file)

    def _do_download(client) -> Path:
        remote_size = client.stat(remote_file).st_size
        if local_path.exists() and local_path.stat().st_size == remote_size:
            msg = f"Local file already cached ({remote_size / (1024 * 1024):.2f} MB): {local_path}"
            logger.info(msg)
            _emit(progress_callback, msg)
            return local_path

        t0 = time.perf_counter()
        start_msg = f"Downloading entire file {file_name} ({remote_size / (1024 * 1024):.2f} MB) -> {local_path}"
        logger.info(start_msg)
        _emit(progress_callback, start_msg)

        try:
            client.get(
                remote_file,
                str(local_path),
                prefetch=True,
                max_concurrent_prefetch_requests=64,
            )
        except Exception:
            if local_path.exists():
                local_path.unlink(missing_ok=True)
            raise

        elapsed = time.perf_counter() - t0
        speed_mb = (remote_size / (1024 * 1024)) / elapsed if elapsed > 0 else 0
        done_msg = f"Downloaded {file_name} in {elapsed:.2f}s ({speed_mb:.2f} MB/s)"
        logger.success(done_msg)
        _emit(progress_callback, done_msg)
        return local_path

    if sftp is not None:
        return _do_download(sftp)
    with sftp_session() as client:
        return _do_download(client)


def _clean_headers(raw_headers: list) -> tuple[list[str], bool]:
    """Strip whitespace/BOM from headers and ensure source_name is present."""
    cleaned = [str(col).strip().lstrip("\ufeff") for col in raw_headers]
    has_source_col = "source_name" in cleaned
    if not has_source_col:
        cleaned.append("source_name")
    return cleaned, has_source_col


def _build_copy_sql(conn, schema_name: str, table_name: str, headers: list[str]) -> str:
    """Build a headerless COPY FROM STDIN CSV command for fast bulk ingestion."""
    copy_query = sql.SQL(
        "COPY {}.{} ({}) FROM STDIN WITH (FORMAT CSV, HEADER FALSE, DELIMITER ',')"
    ).format(
        sql.Identifier(schema_name),
        sql.Identifier(table_name),
        sql.SQL(", ").join(sql.Identifier(col) for col in headers),
    )
    return copy_query.as_string(conn)


def _copy_batch_rows(conn, copy_sql: str, batch: list[list[str]]) -> float:
    """Serialize a batch of rows in memory and load via COPY FROM STDIN. Returns elapsed seconds."""
    t0 = time.perf_counter()
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerows(batch)
    buf.seek(0)
    with conn.cursor() as cursor:
        cursor.copy_expert(copy_sql, buf)
    return time.perf_counter() - t0


def _stream_rows_to_postgres(
    rows_iter,
    raw_headers: list,
    file_name: str,
    schema_name: str,
    table_name: str,
    conn,
    batch_size: int,
    progress_callback=None,
) -> int:
    """Stream normalized row tuples/lists into PostgreSQL in batched COPY chunks."""
    data_col_count = len(raw_headers)
    headers, has_source_col = _clean_headers(raw_headers)

    create_schema_if_not_exists(schema_name, conn=conn)
    create_table_if_not_exists(schema_name, table_name, headers, conn=conn)
    copy_sql = _build_copy_sql(conn, schema_name, table_name, headers)

    with conn.cursor() as cursor:
        cursor.execute("SET LOCAL synchronous_commit = off;")

    total_records = 0
    batch_num = 0
    batch: list[list[str]] = []

    def _flush_batch() -> None:
        nonlocal total_records, batch_num
        batch_num += 1
        elapsed = _copy_batch_rows(conn, copy_sql, batch)
        count = len(batch)
        total_records += count
        rate = int(count / elapsed) if elapsed > 0 else count
        msg = (
            f"  Batch {batch_num}: copied {count:,} rows "
            f"(total: {total_records:,}) in {elapsed:.2f}s ({rate:,} rows/s)"
        )
        logger.info(msg)
        _emit(progress_callback, msg)
        batch.clear()

    for raw_row in rows_iter:
        if raw_row is None:
            continue
        row = ["" if v is None else str(v) for v in raw_row]
        if len(row) < data_col_count:
            row.extend([""] * (data_col_count - len(row)))
        elif len(row) > data_col_count:
            row = row[:data_col_count]
        if not has_source_col:
            row.append(file_name)
        batch.append(row)

        if len(batch) >= batch_size:
            _flush_batch()

    if batch:
        _flush_batch()

    return total_records


def _upload_local_csv(
    local_path: Path,
    schema_name: str,
    table_name: str,
    conn,
    batch_size: int,
    progress_callback=None,
) -> int:
    """Ingest a local CSV file into PostgreSQL via buffered reading and batched COPY."""
    file_name = local_path.name
    with open(
        local_path,
        "r",
        encoding="utf-8-sig",
        errors="replace",
        newline="",
        buffering=LOCAL_FILE_BUFFER_BYTES,
    ) as fh:
        reader = csv.reader(fh)
        try:
            raw_headers = next(reader)
        except StopIteration:
            logger.warning(f"Local CSV file {file_name} is empty; skipping.")
            return 0

        return _stream_rows_to_postgres(
            rows_iter=reader,
            raw_headers=raw_headers,
            file_name=file_name,
            schema_name=schema_name,
            table_name=table_name,
            conn=conn,
            batch_size=batch_size,
            progress_callback=progress_callback,
        )


def _upload_local_xlsx(
    local_path: Path,
    schema_name: str,
    table_name: str,
    conn,
    batch_size: int,
    progress_callback=None,
) -> int:
    """Ingest a local .xlsx file using openpyxl read_only streaming into batched COPY."""
    file_name = local_path.name
    wb = openpyxl.load_workbook(local_path, read_only=True, data_only=True)
    try:
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        try:
            raw_headers = list(next(rows_iter))
        except StopIteration:
            logger.warning(f"Local XLSX file {file_name} is empty; skipping.")
            return 0

        return _stream_rows_to_postgres(
            rows_iter=rows_iter,
            raw_headers=raw_headers,
            file_name=file_name,
            schema_name=schema_name,
            table_name=table_name,
            conn=conn,
            batch_size=batch_size,
            progress_callback=progress_callback,
        )
    finally:
        wb.close()


def _upload_local_xlsb(
    local_path: Path,
    schema_name: str,
    table_name: str,
    conn,
    batch_size: int,
    progress_callback=None,
) -> int:
    """Ingest a local .xlsb file using pyxlsb streaming into batched COPY."""
    file_name = local_path.name
    with pyxlsb.open_workbook(str(local_path)) as wb:
        with wb.get_sheet(1) as sheet:
            rows_iter = ([cell.v for cell in row] for row in sheet.rows())
            try:
                raw_headers = next(rows_iter)
            except StopIteration:
                logger.warning(f"Local XLSB file {file_name} is empty; skipping.")
                return 0

            return _stream_rows_to_postgres(
                rows_iter=rows_iter,
                raw_headers=raw_headers,
                file_name=file_name,
                schema_name=schema_name,
                table_name=table_name,
                conn=conn,
                batch_size=batch_size,
                progress_callback=progress_callback,
            )


def upload_local_file_to_postgres(
    local_file: str | Path,
    schema_name: str,
    table_name: str,
    conn=None,
    batch_size: int = BATCH_SIZE,
    progress_callback=None,
) -> int:
    """Push a locally staged .csv/.xlsx/.xlsb file to PostgreSQL atomically via COPY."""
    local_path = Path(local_file)
    ext = local_path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file format: {ext}")
    if not local_path.is_file():
        raise FileNotFoundError(f"Local file not found: {local_path}")

    owns_conn = conn is None
    if owns_conn:
        conn = get_postgres_connection()

    t0 = time.perf_counter()
    _emit(progress_callback, f"Inserting {local_path.name} into {schema_name}.{table_name}...")
    try:
        if ext == ".csv":
            total_records = _upload_local_csv(
                local_path, schema_name, table_name, conn, batch_size, progress_callback
            )
        elif ext == ".xlsx":
            total_records = _upload_local_xlsx(
                local_path, schema_name, table_name, conn, batch_size, progress_callback
            )
        else:
            total_records = _upload_local_xlsb(
                local_path, schema_name, table_name, conn, batch_size, progress_callback
            )

        conn.commit()
        elapsed = time.perf_counter() - t0
        rate = int(total_records / elapsed) if elapsed > 0 else total_records
        done_msg = (
            f"Upload completed: {local_path.name} -> {schema_name}.{table_name} "
            f"({total_records:,} rows in {elapsed:.2f}s, {rate:,} rows/s)"
        )
        logger.success(done_msg)
        _emit(progress_callback, done_msg)
        return total_records
    except Exception as exc:
        conn.rollback()
        logger.exception(f"Upload failed for {local_path}: {exc}")
        raise
    finally:
        if owns_conn:
            conn.close()


def upload_file_to_postgres(
    remote_file: str,
    schema_name: str,
    table_name: str,
    sftp=None,
    conn=None,
    batch_size: int = BATCH_SIZE,
    local_dir: Path = DEFAULT_DOWNLOAD_DIR,
    progress_callback=None,
) -> int:
    """Download a remote SFTP file to local_dir and push it to PostgreSQL."""
    local_path = Path(local_dir) / os.path.basename(remote_file)
    download_file_from_sftp(
        remote_file=remote_file,
        local_path=local_path,
        sftp=sftp,
        progress_callback=progress_callback,
    )
    return upload_local_file_to_postgres(
        local_file=local_path,
        schema_name=schema_name,
        table_name=table_name,
        conn=conn,
        batch_size=batch_size,
        progress_callback=progress_callback,
    )
