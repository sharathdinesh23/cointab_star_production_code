import io
import json
import os
import posixpath
import shutil
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from logger_config import logger
from query_list import (
    REPORT_SHEETS,
    get_query_file_path,
    query_selection,
    query_selection_by_file,
)
from sftp_db_operations import (
    BATCH_SIZE,
    DEFAULT_DOWNLOAD_DIR,
    create_schema_if_not_exists,
    download_file_from_sftp,
    get_new_files_for_month,
    get_report_period,
    get_table_files,
    sftp_session,
    upload_local_file_to_postgres,
)
from table_processing import (
    check_table_exists,
    execute_query_to_dataframe,
    get_existing_columns,
    get_postgres_connection,
    get_table_upload_stats,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR") or (BASE_DIR / "output"))


def get_network_drive_dir() -> str:
    """Return configured NETWORK_DRIVE_DIR from environment."""
    load_dotenv(override=False)
    return (os.getenv("NETWORK_DRIVE_DIR") or "").strip()


@dataclass(frozen=True)
class EntityConfig:
    """Configuration mapping an entity name to its SFTP folder, table, and query keys."""

    name: str
    sftp_dir: str
    table_name: str
    query_entities: tuple[str, ...]


ENTITIES: dict[str, EntityConfig] = {
    "INDIA": EntityConfig(
        name="INDIA",
        sftp_dir="INVOICE_REG_PRD/India_Invoice_Reg",
        table_name="india_internal_report",
        query_entities=("india_micro", "india_w_micro"),
    ),
    "SG": EntityConfig(
        name="SG",
        sftp_dir="INVOICE_REG_PRD/SG_Invoice_Reg",
        table_name="sg_internal_report",
        query_entities=("sg",),
    ),
    "UK": EntityConfig(
        name="UK",
        sftp_dir="INVOICE_REG_PRD/GB_Invoice_Reg",
        table_name="uk_internal_report",
        query_entities=("uk",),
    ),
    "Canada": EntityConfig(
        name="Canada",
        sftp_dir="INVOICE_REG_PRD/CA_Invoice_Reg",
        table_name="canada_internal_report",
        query_entities=("canada",),
    ),
}


@dataclass
class EntitySyncResult:
    """Result summary for syncing and reporting a single entity."""

    entity_name: str
    table_name: str
    month_files: list[str] = field(default_factory=list)
    already_uploaded: list[str] = field(default_factory=list)
    new_files: list[str] = field(default_factory=list)
    downloaded_paths: list[Path] = field(default_factory=list)
    uploaded_rows: dict[str, int] = field(default_factory=dict)
    generated_reports: list[Path] = field(default_factory=list)
    skipped: bool = False
    error: str | None = None


def get_schema_name(month_name: str) -> str:
    """Return the PostgreSQL schema name for the given reporting month."""
    return f"jiostar_{month_name}_report"


def get_month_output_dir(month_name: str, output_dir: Path = DEFAULT_OUTPUT_DIR) -> Path:
    """Return and ensure the output/<month_name> directory."""
    target = Path(output_dir) / month_name
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_entity_download_dir(
    month_name: str,
    entity_name: str,
    download_dir: Path = DEFAULT_DOWNLOAD_DIR,
) -> Path:
    """Return and ensure the downloads/<month_name>/<entity_name> directory."""
    target = Path(download_dir) / month_name / entity_name
    target.mkdir(parents=True, exist_ok=True)
    return target


def list_managed_folders(root_dir: Path) -> list[dict]:
    """List subfolders under root_dir with file counts, sizes, and file lists."""
    root = Path(root_dir)
    if not root.exists():
        return []

    folders: list[dict] = []
    for path in sorted(root.rglob("*")):
        if not path.is_dir():
            continue
        files = [p for p in path.rglob("*") if p.is_file()]
        direct_files = [p.name for p in sorted(path.iterdir()) if p.is_file()]
        total_bytes = sum(p.stat().st_size for p in files)
        rel = path.relative_to(root).as_posix()
        folders.append(
            {
                "folder": rel,
                "full_path": str(path),
                "depth": len(Path(rel).parts),
                "file_count": len(files),
                "size_mb": round(total_bytes / (1024 * 1024), 2),
                "direct_files": direct_files,
            }
        )
    return folders


def delete_managed_folders(root_dir: Path, relative_folders: list[str]) -> list[str]:
    """Safely delete selected subdirectories strictly within root_dir."""
    root_resolved = Path(root_dir).resolve()
    deleted: list[str] = []

    # Sort deepest paths first so parent + child selection never raises FileNotFoundError
    sorted_rels = sorted(
        set(relative_folders),
        key=lambda r: len(Path(r).parts),
        reverse=True,
    )
    for rel in sorted_rels:
        candidate = (root_resolved / rel).resolve()
        if candidate == root_resolved or not candidate.is_relative_to(root_resolved):
            raise ValueError(f"Unsafe folder path rejected: {rel}")
        if candidate.exists() and candidate.is_dir():
            shutil.rmtree(candidate)
            logger.warning(f"Deleted local folder: {candidate}")
            deleted.append(rel)
    return deleted


def _get_entity_report_files(
    entity_cfg: EntityConfig,
    month_name: str,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> list[Path]:
    """Return generated .xlsx report files in output/<month_name>/ belonging to entity_cfg."""
    month_dir = Path(output_dir) / month_name
    if not month_dir.is_dir():
        return []
    prefixes = tuple(f"{qe}_" for qe in sorted(entity_cfg.query_entities, key=len, reverse=True))
    return sorted(
        p for p in month_dir.glob("*.xlsx")
        if p.is_file() and p.name.startswith(prefixes)
    )


def _get_entity_raw_files(
    entity_name: str,
    month_name: str,
    download_dir: Path = DEFAULT_DOWNLOAD_DIR,
) -> list[Path]:
    """Return locally downloaded raw files in downloads/<month_name>/<entity_name>/."""
    ent_dir = Path(download_dir) / month_name / entity_name
    if not ent_dir.is_dir():
        return []
    return sorted(p for p in ent_dir.iterdir() if p.is_file())


def push_files_to_network_drive(
    network_drive_dir: str | Path,
    month_name: str,
    selected_entities: list[str] | None = None,
    file_scope: str = "reports",
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    download_dir: Path = DEFAULT_DOWNLOAD_DIR,
    overwrite: bool = True,
    progress_callback=None,
) -> list[dict]:
    """
    Copy generated .xlsx reports and/or raw downloaded files to a network drive.

    Destination structure: <network_drive_dir>/<entity>/<month_name>/
    file_scope: 'reports' | 'raw' | 'both'
    """
    if file_scope not in {"reports", "raw", "both"}:
        raise ValueError(f"Invalid file_scope={file_scope!r}")

    drive_str = str(network_drive_dir).strip()
    if not drive_str:
        raise ValueError("NETWORK_DRIVE_DIR is not configured. Set it in .env or in the UI.")

    drive_root = Path(drive_str)
    drive_root.mkdir(parents=True, exist_ok=True)

    entity_names = selected_entities or list(ENTITIES.keys())
    summary: list[dict] = []

    def _emit(msg: str, level: str = "info") -> None:
        getattr(logger, level)(msg)
        if progress_callback:
            progress_callback(msg)

    for entity_name in entity_names:
        cfg = ENTITIES[entity_name]
        sources: list[Path] = []
        if file_scope in {"reports", "both"}:
            sources.extend(_get_entity_report_files(cfg, month_name, output_dir))
        if file_scope in {"raw", "both"}:
            sources.extend(_get_entity_raw_files(entity_name, month_name, download_dir))

        dest_dir = drive_root / entity_name / month_name
        copied: list[str] = []
        skipped: list[str] = []
        total_bytes = 0

        if not sources:
            _emit(f"[{entity_name}] No matching files found to push ({file_scope}).")
            summary.append(
                {
                    "entity": entity_name,
                    "dest_dir": str(dest_dir),
                    "copied": copied,
                    "skipped": skipped,
                    "size_mb": 0.0,
                }
            )
            continue

        dest_dir.mkdir(parents=True, exist_ok=True)
        for src in sources:
            dest_path = dest_dir / src.name
            if dest_path.exists() and not overwrite:
                skipped.append(src.name)
                _emit(f"[{entity_name}] Skipped existing file: {dest_path}")
                continue
            shutil.copy2(src, dest_path)
            total_bytes += src.stat().st_size
            copied.append(src.name)
            _emit(f"[{entity_name}] Copied {src.name} -> {dest_path}", level="success")

        summary.append(
            {
                "entity": entity_name,
                "dest_dir": str(dest_dir),
                "copied": copied,
                "skipped": skipped,
                "size_mb": round(total_bytes / (1024 * 1024), 2),
            }
        )

    return summary


def get_status_file_path(output_dir: Path = DEFAULT_OUTPUT_DIR) -> Path:
    """Return path to the shared live status JSON file."""
    return Path(output_dir) / "pipeline_status.json"


def read_pipeline_status(output_dir: Path = DEFAULT_OUTPUT_DIR) -> dict:
    """Read the shared backend pipeline status JSON if present."""
    path = get_status_file_path(output_dir)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_pipeline_status(payload: dict, output_dir: Path = DEFAULT_OUTPUT_DIR) -> None:
    """Atomically persist pipeline status JSON for live UI monitoring."""
    path = get_status_file_path(output_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    tmp_path.replace(path)


def build_report_filename(
    query_entity: str,
    month_name: str,
    file_name: str | None = None,
) -> str:
    """Build the output .xlsx filename for either monthly or per-file mode."""
    if file_name:
        safe_stem = Path(file_name).stem.replace("/", "_").replace("\\", "_")
        return f"{query_entity}_{safe_stem}_report.xlsx"
    return f"{query_entity}_{month_name}_report.xlsx"


def run_entity_queries(
    conn,
    query_entity: str,
    schema_name: str,
    table_name: str,
    file_name: str | None = None,
    progress_callback=None,
) -> dict[str, pd.DataFrame]:
    """Execute all 7 .sql files for a query_entity and return {sheet_name: DataFrame}."""
    sheets: dict[str, pd.DataFrame] = {}
    table_columns = get_existing_columns(conn, schema_name, table_name)
    total = len(REPORT_SHEETS)
    for idx, (report_type, sheet_name) in enumerate(REPORT_SHEETS.items(), start=1):
        sql_file = get_query_file_path(query_entity, report_type)
        msg = (
            f"  Running query {idx}/{total} [{query_entity}] "
            f"({sql_file.parent.name}/{sql_file.name}) -> sheet '{sheet_name}'..."
        )
        logger.info(msg)
        if progress_callback:
            progress_callback(msg)
        if file_name:
            sql_text = query_selection_by_file(
                query_entity,
                report_type,
                schema_name,
                table_name,
                file_name,
                table_columns=table_columns,
            )
        else:
            sql_text = query_selection(
                query_entity,
                report_type,
                schema_name,
                table_name,
                table_columns=table_columns,
            )
        t0 = time.perf_counter()
        try:
            df = execute_query_to_dataframe(conn, sql_text)
        except Exception as exc:
            conn.rollback()
            logger.error(
                f"SQL error in {sql_file} on {schema_name}.{table_name} "
                f"(table columns={sorted(table_columns)}): {exc}"
            )
            raise
        elapsed = time.perf_counter() - t0
        done_msg = f"  Completed '{sheet_name}': {len(df):,} rows ({elapsed:.2f}s)"
        logger.info(done_msg)
        if progress_callback:
            progress_callback(done_msg)
        sheets[sheet_name] = df
    return sheets


def export_sheets_to_excel(
    sheets: dict[str, pd.DataFrame],
    output_path: Path,
) -> Path:
    """Write {sheet_name: DataFrame} to an .xlsx file with openpyxl."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for sheet_name, df in sheets.items():
            df.to_excel(writer, sheet_name=sheet_name, index=False)
    logger.success(f"Exported workbook: {output_path}")
    return output_path


def sheets_to_excel_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    """Serialize {sheet_name: DataFrame} into in-memory .xlsx bytes."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for sheet_name, df in sheets.items():
            df.to_excel(writer, sheet_name=sheet_name, index=False)
    buf.seek(0)
    return buf.getvalue()


def generate_reports_for_entity(
    conn,
    entity_cfg: EntityConfig,
    schema_name: str,
    month_name: str,
    file_name: str | None = None,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    progress_callback=None,
) -> list[tuple[str, Path, dict[str, pd.DataFrame]]]:
    """Run queries and write .xlsx workbooks for all query_entities of an entity."""
    if not check_table_exists(conn, schema_name, entity_cfg.table_name):
        raise ValueError(
            f"Table {schema_name}.{entity_cfg.table_name} does not exist yet."
        )

    month_dir = get_month_output_dir(month_name, output_dir)
    outputs: list[tuple[str, Path, dict[str, pd.DataFrame]]] = []

    for query_entity in entity_cfg.query_entities:
        sheets = run_entity_queries(
            conn=conn,
            query_entity=query_entity,
            schema_name=schema_name,
            table_name=entity_cfg.table_name,
            file_name=file_name,
            progress_callback=progress_callback,
        )
        filename = build_report_filename(query_entity, month_name, file_name=file_name)
        report_path = export_sheets_to_excel(sheets, month_dir / filename)
        outputs.append((query_entity, report_path, sheets))

    return outputs


def preview_sftp_vs_postgres(
    target_date: date | None = None,
    selected_entities: list[str] | None = None,
    uc_mode: str = "exclude",
) -> dict[str, tuple[list[str], list[str], list[str]]]:
    """Inspect month files on SFTP vs uploaded source_name values in Postgres per entity."""
    year, month, month_name = get_report_period(target_date)
    schema_name = get_schema_name(month_name)
    entity_names = selected_entities or list(ENTITIES.keys())

    summary: dict[str, tuple[list[str], list[str], list[str]]] = {}
    conn = get_postgres_connection()
    try:
        with sftp_session() as sftp:
            for entity_name in entity_names:
                cfg = ENTITIES[entity_name]
                summary[entity_name] = get_new_files_for_month(
                    directory=cfg.sftp_dir,
                    schema_name=schema_name,
                    table_name=cfg.table_name,
                    year=year,
                    month=month,
                    sftp=sftp,
                    conn=conn,
                    uc_mode=uc_mode,
                )
    finally:
        conn.close()

    return summary


def list_uploaded_files_for_entity(
    entity_name: str,
    target_date: date | None = None,
) -> list[str]:
    """Return distinct source_name files already uploaded in Postgres for an entity."""
    _, _, month_name = get_report_period(target_date)
    schema_name = get_schema_name(month_name)
    cfg = ENTITIES[entity_name]
    return get_table_files(schema_name, cfg.table_name)


def get_live_db_overview(
    target_date: date | None = None,
    selected_entities: list[str] | None = None,
) -> list[dict]:
    """Fetch per-entity uploaded file counts and row totals from PostgreSQL."""
    _, _, month_name = get_report_period(target_date)
    schema_name = get_schema_name(month_name)
    entity_names = selected_entities or list(ENTITIES.keys())
    overview: list[dict] = []

    conn = get_postgres_connection()
    try:
        for entity_name in entity_names:
            cfg = ENTITIES[entity_name]
            stats = get_table_upload_stats(conn, schema_name, cfg.table_name)
            overview.append(
                {
                    "entity": entity_name,
                    "schema": schema_name,
                    "table": cfg.table_name,
                    "files_uploaded": len(stats),
                    "total_rows": sum(s["row_count"] for s in stats),
                    "files": stats,
                }
            )
    finally:
        conn.close()
    return overview


def run_backend_pipeline(
    target_date: date | None = None,
    selected_entities: list[str] | None = None,
    report_mode: str = "monthly",
    uc_mode: str = "exclude",
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    download_dir: Path = DEFAULT_DOWNLOAD_DIR,
    batch_size: int = BATCH_SIZE,
    progress_callback=None,
) -> list[EntitySyncResult]:
    """
    Download new monthly SFTP files locally, push them to Postgres, and generate reports.

    1. Scans SFTP for files matching the active reporting month (YYYY-MM-DD) and uc_mode.
    2. Compares against source_name values already in PostgreSQL.
    3. Downloads ONLY new files into downloads/<month_name>/<entity_name>/.
    4. Inserts downloaded local files into PostgreSQL via fast COPY batches.
    5. Generates .xlsx reports ONLY for entities that received new files.

    uc_mode: 'exclude' (ignore 'uc' files, default) | 'only' (only 'uc' files) | 'both'
    """
    if report_mode not in {"monthly", "per_file", "both"}:
        raise ValueError(f"Invalid report_mode={report_mode!r}")

    year, month, month_name = get_report_period(target_date)
    schema_name = get_schema_name(month_name)
    entity_names = selected_entities or list(ENTITIES.keys())
    results: list[EntitySyncResult] = []
    started_at = datetime.now().isoformat(timespec="seconds")

    status_state = {
        "state": "running",
        "started_at": started_at,
        "updated_at": started_at,
        "schema_name": schema_name,
        "month_name": month_name,
        "uc_mode": uc_mode,
        "current_entity": None,
        "current_step": "Initializing pipeline",
        "entities_completed": 0,
        "entities_total": len(entity_names),
        "entities": {},
    }
    _write_pipeline_status(status_state, output_dir)

    def _update_status(entity_name: str | None, step: str, extra: dict | None = None) -> None:
        status_state["updated_at"] = datetime.now().isoformat(timespec="seconds")
        status_state["current_entity"] = entity_name
        status_state["current_step"] = step
        if entity_name and extra:
            ent_entry = status_state["entities"].setdefault(entity_name, {})
            ent_entry.update(extra)
        _write_pipeline_status(status_state, output_dir)

    def _log(msg: str, level: str = "info") -> None:
        getattr(logger, level)(msg)
        if progress_callback:
            progress_callback(msg)

    conn = get_postgres_connection()
    try:
        create_schema_if_not_exists(schema_name, conn=conn)

        with sftp_session() as sftp:
            for idx, entity_name in enumerate(entity_names, start=1):
                cfg = ENTITIES[entity_name]
                res = EntitySyncResult(entity_name=entity_name, table_name=cfg.table_name)
                _update_status(
                    entity_name,
                    f"Scanning SFTP vs Postgres ({idx}/{len(entity_names)})",
                    {"status": "scanning"},
                )

                try:
                    _log(
                        f"[{entity_name}] Checking SFTP ({cfg.sftp_dir}, uc_mode={uc_mode}) "
                        f"vs {schema_name}.{cfg.table_name}..."
                    )
                    month_files, uploaded_files, new_files = get_new_files_for_month(
                        directory=cfg.sftp_dir,
                        schema_name=schema_name,
                        table_name=cfg.table_name,
                        year=year,
                        month=month,
                        sftp=sftp,
                        conn=conn,
                        uc_mode=uc_mode,
                    )
                    res.month_files = month_files
                    res.already_uploaded = uploaded_files
                    res.new_files = new_files

                    _update_status(
                        entity_name,
                        f"Found {len(new_files)} new file(s)",
                        {
                            "month_files": len(month_files),
                            "already_uploaded": len(uploaded_files),
                            "new_files": new_files,
                        },
                    )

                    if not new_files:
                        res.skipped = True
                        _log(f"[{entity_name}] No new files found for {month_name} {year}. Skipping.")
                        _update_status(entity_name, "Skipped (no new files)", {"status": "skipped"})
                        status_state["entities_completed"] = idx
                        results.append(res)
                        continue

                    entity_dl_dir = get_entity_download_dir(month_name, entity_name, download_dir)

                    # Step 1: Dump all new SFTP files to local staging directory first
                    staged_files: list[tuple[str, Path]] = []
                    for file_idx, fname in enumerate(new_files, start=1):
                        remote_path = posixpath.join(cfg.sftp_dir, fname)
                        local_path = entity_dl_dir / fname
                        _log(
                            f"[{entity_name}] Downloading file {file_idx}/{len(new_files)}: "
                            f"{fname} -> {local_path}"
                        )
                        _update_status(
                            entity_name,
                            f"Downloading {fname} ({file_idx}/{len(new_files)})",
                            {"status": "downloading", "current_file": fname},
                        )
                        downloaded = download_file_from_sftp(
                            remote_file=remote_path,
                            local_path=local_path,
                            sftp=sftp,
                            progress_callback=progress_callback,
                        )
                        res.downloaded_paths.append(downloaded)
                        staged_files.append((fname, downloaded))

                    # Step 2: Push locally downloaded files to PostgreSQL
                    for file_idx, (fname, local_path) in enumerate(staged_files, start=1):
                        _log(
                            f"[{entity_name}] Pushing local file {file_idx}/{len(staged_files)}: "
                            f"{local_path.name} (batch_size={batch_size:,})"
                        )
                        _update_status(
                            entity_name,
                            f"Inserting {fname} from local ({file_idx}/{len(staged_files)})",
                            {"status": "uploading", "current_file": fname},
                        )
                        count = upload_local_file_to_postgres(
                            local_file=local_path,
                            schema_name=schema_name,
                            table_name=cfg.table_name,
                            conn=conn,
                            batch_size=batch_size,
                            progress_callback=progress_callback,
                        )
                        res.uploaded_rows[fname] = count
                        _update_status(
                            entity_name,
                            f"Inserted {fname} ({count:,} rows)",
                            {"uploaded_rows": res.uploaded_rows},
                        )

                    # Step 3: Generate Excel reports
                    if report_mode in {"monthly", "both"}:
                        _log(f"[{entity_name}] Generating monthly workbook(s)...")
                        _update_status(
                            entity_name,
                            "Running monthly report queries",
                            {"status": "reporting"},
                        )
                        monthly_outputs = generate_reports_for_entity(
                            conn=conn,
                            entity_cfg=cfg,
                            schema_name=schema_name,
                            month_name=month_name,
                            file_name=None,
                            output_dir=output_dir,
                            progress_callback=progress_callback,
                        )
                        for _, report_path, _ in monthly_outputs:
                            res.generated_reports.append(report_path)
                            _log(f"[{entity_name}] Saved: {report_path}", level="success")

                    if report_mode in {"per_file", "both"}:
                        for fname in new_files:
                            _log(f"[{entity_name}] Generating per-file workbook for {fname}...")
                            _update_status(
                                entity_name,
                                f"Running per-file queries for {fname}",
                                {"status": "reporting", "current_file": fname},
                            )
                            file_outputs = generate_reports_for_entity(
                                conn=conn,
                                entity_cfg=cfg,
                                schema_name=schema_name,
                                month_name=month_name,
                                file_name=fname,
                                output_dir=output_dir,
                                progress_callback=progress_callback,
                            )
                            for _, report_path, _ in file_outputs:
                                res.generated_reports.append(report_path)
                                _log(f"[{entity_name}] Saved: {report_path}", level="success")

                    _update_status(
                        entity_name,
                        "Completed",
                        {
                            "status": "completed",
                            "generated_reports": [str(p) for p in res.generated_reports],
                        },
                    )

                except Exception as exc:
                    res.error = str(exc)
                    _log(f"[{entity_name}] ERROR: {exc}", level="error")
                    _update_status(
                        entity_name,
                        f"Failed: {exc}",
                        {"status": "error", "error": str(exc)},
                    )

                status_state["entities_completed"] = idx
                results.append(res)

        status_state["state"] = "error" if any(r.error for r in results) else "completed"
        status_state["current_entity"] = None
        status_state["current_step"] = "Finished"
        status_state["finished_at"] = datetime.now().isoformat(timespec="seconds")
        _write_pipeline_status(status_state, output_dir)
    except Exception as exc:
        status_state["state"] = "error"
        status_state["current_step"] = f"Fatal error: {exc}"
        status_state["finished_at"] = datetime.now().isoformat(timespec="seconds")
        _write_pipeline_status(status_state, output_dir)
        raise
    finally:
        conn.close()

    return results
