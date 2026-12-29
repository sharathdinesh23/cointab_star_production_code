from datetime import date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from logger_config import LOG_FILE, logger, read_recent_logs
from pipeline import (
    DEFAULT_DOWNLOAD_DIR,
    DEFAULT_OUTPUT_DIR,
    ENTITIES,
    delete_managed_folders,
    generate_reports_for_entity,
    get_live_db_overview,
    get_month_output_dir,
    get_network_drive_dir,
    get_schema_name,
    list_managed_folders,
    list_uploaded_files_for_entity,
    preview_sftp_vs_postgres,
    push_files_to_network_drive,
    read_pipeline_status,
    run_backend_pipeline,
    sheets_to_excel_bytes,
)
from query_list import REPORT_SHEETS, query_selection, query_selection_by_file
from sftp_db_operations import (
    BATCH_SIZE,
    get_report_period,
    sftp_session,
    upload_local_file_to_postgres,
)
from table_processing import get_existing_columns, get_postgres_connection

st.set_page_config(
    page_title="Jiostar Invoice Reporting",
    page_icon="📊",
    layout="wide",
)

st.title("Jiostar Invoice Register Pipeline & Reports")

# --- Sidebar Configuration ---
with st.sidebar:
    st.header("Configuration")
    target_date = st.date_input("Reference Date", value=date.today())
    year, month, month_name = get_report_period(target_date)
    schema_name = get_schema_name(month_name)
    month_output_dir = get_month_output_dir(month_name, DEFAULT_OUTPUT_DIR)
    month_download_dir = Path(DEFAULT_DOWNLOAD_DIR) / month_name
    configured_network_dir = get_network_drive_dir()

    st.info(
        f"**Period:** {month_name} {year} (Month {month})\n\n"
        f"**Schema:** `{schema_name}`\n\n"
        f"**Download Dir:** `{month_download_dir}`\n\n"
        f"**Output Dir:** `{month_output_dir}`\n\n"
        f"**Network Drive:** `{configured_network_dir or 'Not set (.env NETWORK_DRIVE_DIR)'}`"
    )

    selected_entities = st.multiselect(
        "Entities",
        options=list(ENTITIES.keys()),
        default=list(ENTITIES.keys()),
    )
    uc_mode_options = {
        "Ignore UC files (Without UC only)": "exclude",
        "Only UC files": "only",
        "Both (UC and Without UC)": "both",
    }
    uc_label = st.selectbox(
        "UC Raw File Filter",
        options=list(uc_mode_options.keys()),
        index=0,
        help="Controls how raw files containing 'uc' (e.g. bot_gb_uc_daily_YYYY-MM-DD.csv) are handled.",
    )
    uc_mode = uc_mode_options[uc_label]
    batch_size = st.number_input(
        "COPY Batch Size",
        min_value=1000,
        max_value=500000,
        value=int(BATCH_SIZE),
        step=5000,
    )

    st.divider()
    if st.button("Test Postgres & SFTP Connections", width="stretch"):
        try:
            conn = get_postgres_connection()
            conn.close()
            st.success("PostgreSQL connection OK")
        except Exception as exc:
            logger.error(f"PostgreSQL connection test failed: {exc}")
            st.error(f"PostgreSQL error: {exc}")

        try:
            with sftp_session():
                pass
            st.success("SFTP connection OK")
        except Exception as exc:
            logger.error(f"SFTP connection test failed: {exc}")
            st.error(f"SFTP error: {exc}")


def _render_workbook_results(
    outputs: list[tuple[str, Path, dict[str, pd.DataFrame]]],
) -> None:
    """Display generated workbooks with download buttons and sheet previews."""
    for query_entity, report_path, sheets in outputs:
        with st.container(border=True):
            col1, col2 = st.columns([3, 1])
            with col1:
                st.subheader(f"{query_entity} — `{report_path.name}`")
                st.caption(f"Saved to `{report_path}`")
            with col2:
                st.download_button(
                    label="Download .xlsx",
                    data=sheets_to_excel_bytes(sheets),
                    file_name=report_path.name,
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"dl_{query_entity}_{report_path.name}",
                    width="stretch",
                )

            sheet_tabs = st.tabs(
                [f"{name} ({len(df):,})" for name, df in sheets.items()]
            )
            for tab, (_, df) in zip(sheet_tabs, sheets.items()):
                with tab:
                    if df.empty:
                        st.info("No rows returned for this sheet.")
                    else:
                        st.dataframe(df, width="stretch", hide_index=True)


def _render_live_monitor() -> None:
    """Render live backend status, PostgreSQL table progress, and Loguru logs."""
    status_data = read_pipeline_status(DEFAULT_OUTPUT_DIR)

    if status_data:
        state = status_data.get("state", "unknown").upper()
        step = status_data.get("current_step", "-")
        cur_ent = status_data.get("current_entity") or "-"
        completed = status_data.get("entities_completed", 0)
        total = max(status_data.get("entities_total", 1), 1)
        updated = status_data.get("updated_at", "-")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Backend State", state)
        c2.metric("Current Entity", cur_ent)
        c3.metric("Entities Progress", f"{completed}/{total}")
        c4.metric("Last Updated", updated)

        if state == "RUNNING":
            st.progress(min(completed / total, 0.99), text=f"Running: {step}")
        elif state == "COMPLETED":
            st.progress(1.0, text=f"Completed at {status_data.get('finished_at', updated)}")
        elif state == "ERROR":
            st.error(f"Pipeline error: {step}")

        entities_info = status_data.get("entities", {})
        if entities_info:
            summary_rows = []
            for ent, info in entities_info.items():
                uploaded_rows = info.get("uploaded_rows", {})
                summary_rows.append(
                    {
                        "Entity": ent,
                        "Status": info.get("status", "-"),
                        "Month Files": info.get("month_files", "-"),
                        "Already in DB": info.get("already_uploaded", "-"),
                        "New Files": len(info.get("new_files", [])),
                        "Rows Inserted": sum(uploaded_rows.values()) if uploaded_rows else 0,
                        "Current File": info.get("current_file", "-"),
                    }
                )
            st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)
    else:
        st.info("No backend status recorded yet. Trigger a sync or start the backend container.")

    st.markdown("#### Live PostgreSQL Table Status")
    try:
        db_overview = get_live_db_overview(
            target_date=target_date,
            selected_entities=selected_entities or list(ENTITIES.keys()),
        )
        overview_rows = [
            {
                "Entity": item["entity"],
                "Table": f"{item['schema']}.{item['table']}",
                "Uploaded Files": item["files_uploaded"],
                "Total Rows": item["total_rows"],
            }
            for item in db_overview
        ]
        st.dataframe(pd.DataFrame(overview_rows), width="stretch", hide_index=True)

        for item in db_overview:
            if item["files"]:
                with st.expander(
                    f"{item['entity']} uploaded files ({item['files_uploaded']} files, {item['total_rows']:,} rows)"
                ):
                    st.dataframe(pd.DataFrame(item["files"]), width="stretch", hide_index=True)
    except Exception as exc:
        st.warning(f"Unable to query live PostgreSQL status: {exc}")

    st.markdown(f"#### Loguru Logs (`{LOG_FILE}`)")
    st.code(read_recent_logs(120), language="text")


def _render_folder_cleanup_section(label: str, root_dir: Path, key_prefix: str) -> None:
    """Render interactive folder inspector and selective deletion UI."""
    st.markdown(f"#### {label} (`{root_dir}`)")
    folders = list_managed_folders(root_dir)
    if not folders:
        st.info(f"No folders found under `{root_dir}`.")
        return

    table_df = pd.DataFrame(
        [
            {
                "Folder": f["folder"],
                "Files": f["file_count"],
                "Size (MB)": f["size_mb"],
            }
            for f in folders
        ]
    )
    st.dataframe(table_df, width="stretch", hide_index=True)

    for f in folders:
        if f["direct_files"]:
            with st.expander(f"`{f['folder']}` ({len(f['direct_files'])} file(s), {f['size_mb']} MB)"):
                st.write(f["direct_files"])

    selected_to_delete = st.multiselect(
        f"Select folders inside `{root_dir.name}/` to delete",
        options=[f["folder"] for f in folders],
        key=f"{key_prefix}_select",
    )

    if selected_to_delete:
        confirm = st.checkbox(
            f"Confirm permanent deletion of {len(selected_to_delete)} selected folder(s)",
            key=f"{key_prefix}_confirm",
        )
        if st.button(
            "Delete Selected Folders",
            type="primary",
            disabled=not confirm,
            key=f"{key_prefix}_btn",
        ):
            try:
                deleted = delete_managed_folders(root_dir, selected_to_delete)
                st.success(f"Deleted folder(s): {', '.join(deleted)}")
                st.rerun()
            except Exception as exc:
                logger.exception(f"Folder deletion failed: {exc}")
                st.error(f"Delete failed: {exc}")


tab_monitor, tab_sync, tab_reports, tab_archive = st.tabs(
    [
        "1. Live Monitor & Logs",
        "2. SFTP Sync (New Files Only)",
        "3. Generate Reports",
        "4. Output Files & Cleanup",
    ]
)

# --- Tab 1: Live Monitor & Logs ---
with tab_monitor:
    st.subheader("Live Backend Progress, PostgreSQL Counts & Loguru Logs")
    col_auto, col_ref = st.columns([2, 1])
    with col_auto:
        auto_refresh = st.toggle("Auto-refresh every 3 seconds", value=False)
    with col_ref:
        if st.button("Refresh Now", width="stretch"):
            st.rerun()

    if auto_refresh:

        @st.fragment(run_every=3)
        def _live_monitor_fragment() -> None:
            _render_live_monitor()

        _live_monitor_fragment()
    else:
        _render_live_monitor()

# --- Tab 2: SFTP Sync & Pipeline ---
with tab_sync:
    st.subheader("Download New Monthly Files Locally, Push to Postgres & Generate Reports")
    st.caption(
        f"Filters SFTP files containing `{year}-{month:02d}-DD` (`.csv`, `.xlsx`, `.xlsb`) "
        f"with UC filter `{uc_label}`, compares against `source_name` in PostgreSQL, "
        f"dumps ONLY new files to `{month_download_dir}/<ENTITY>/`, pushes them via `COPY`, "
        "and generates reports only for entities with new files."
    )

    col_scan, col_mode, col_run = st.columns([1, 1, 1])
    with col_scan:
        scan_clicked = st.button("Scan SFTP vs Postgres", width="stretch")
    with col_mode:
        pipeline_mode = st.selectbox(
            "Pipeline Report Mode",
            options=["monthly", "per_file", "both"],
            index=0,
            label_visibility="collapsed",
        )
    with col_run:
        run_clicked = st.button(
            "Download, Push & Generate Reports",
            type="primary",
            width="stretch",
            disabled=not selected_entities,
        )

    if scan_clicked:
        if not selected_entities:
            st.warning("Select at least one entity in the sidebar.")
        else:
            with st.spinner("Scanning SFTP directories and PostgreSQL tables..."):
                try:
                    st.session_state["scan_summary"] = preview_sftp_vs_postgres(
                        target_date=target_date,
                        selected_entities=selected_entities,
                        uc_mode=uc_mode,
                    )
                except Exception as exc:
                    logger.exception(f"SFTP vs Postgres scan failed: {exc}")
                    st.error(f"Scan failed: {exc}")

    if "scan_summary" in st.session_state:
        scan_summary = st.session_state["scan_summary"]
        rows = []
        for entity_name, (month_files, uploaded, new_files) in scan_summary.items():
            rows.append(
                {
                    "Entity": entity_name,
                    "Table": ENTITIES[entity_name].table_name,
                    "SFTP Month Files": len(month_files),
                    "Already in Postgres": len(uploaded),
                    "New Files Pending": len(new_files),
                }
            )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        for entity_name, (_, uploaded, new_files) in scan_summary.items():
            with st.expander(f"{entity_name} File Details ({len(new_files)} new)"):
                c1, c2 = st.columns(2)
                with c1:
                    st.markdown("**New Files (Pending Download & Upload)**")
                    st.write(new_files if new_files else "None")
                with c2:
                    st.markdown("**Already Uploaded (`source_name`)**")
                    st.write(uploaded if uploaded else "None")

    if run_clicked:
        logs: list[str] = []
        with st.status("Downloading from SFTP, pushing to Postgres, and generating reports...", expanded=True) as status:
            live_step_box = st.empty()
            log_box = st.empty()

            def _on_progress(msg: str) -> None:
                logs.append(msg)
                live_step_box.info(f"Latest: `{msg}`")
                log_box.code("\n".join(logs[-80:]), language="text")

            results = run_backend_pipeline(
                target_date=target_date,
                selected_entities=selected_entities,
                report_mode=pipeline_mode,
                uc_mode=uc_mode,
                output_dir=DEFAULT_OUTPUT_DIR,
                download_dir=DEFAULT_DOWNLOAD_DIR,
                batch_size=int(batch_size),
                progress_callback=_on_progress,
            )
            has_err = any(r.error for r in results)
            status.update(
                label="Pipeline completed with errors" if has_err else "Pipeline completed",
                state="error" if has_err else "complete",
            )
        st.session_state["last_pipeline_results"] = results

    if "last_pipeline_results" in st.session_state:
        st.divider()
        st.markdown("### Last Sync Results")
        for r in st.session_state["last_pipeline_results"]:
            if r.error:
                st.error(f"**{r.entity_name}**: {r.error}")
            elif r.skipped:
                st.info(
                    f"**{r.entity_name}**: Skipped — no new files found "
                    f"({len(r.already_uploaded)} file(s) already in `{r.table_name}`)."
                )
            else:
                total_rows = sum(r.uploaded_rows.values())
                st.success(
                    f"**{r.entity_name}**: Downloaded & uploaded {len(r.new_files)} new file(s) "
                    f"({total_rows:,} rows) and generated {len(r.generated_reports)} workbook(s)."
                )
        st.info("You can review or delete downloaded local staging folders in **Tab 4: Output Files & Cleanup**.")

    st.divider()
    st.subheader("Manual File Upload to PostgreSQL")
    st.caption(
        "Select the target entity, add one or more files manually, and upload them directly "
        f"into the corresponding PostgreSQL table in schema `{schema_name}`."
    )
    upload_entity_name = st.selectbox(
        "Select Entity for Upload",
        options=list(ENTITIES.keys()),
        key="manual_upload_entity",
    )
    upload_entity_cfg = ENTITIES[upload_entity_name]
    st.caption(f"Target table: `{schema_name}.{upload_entity_cfg.table_name}`")

    uploader_key_num = st.session_state.setdefault("manual_upload_key_num", 0)
    uploaded_files = st.file_uploader(
        "Add file(s) to upload",
        accept_multiple_files=True,
        key=f"manual_upload_files_{uploader_key_num}",
    )

    if st.session_state.get("manual_upload_summary"):
        for fname, target_tbl, count in st.session_state["manual_upload_summary"]:
            st.success(f"**{fname}** uploaded to `{target_tbl}` ({count:,} rows).")

    if st.button(
        "Upload Files to PostgreSQL",
        type="primary",
        disabled=not uploaded_files,
        key="manual_upload_btn",
    ):
        staging_dir = month_download_dir / upload_entity_name
        staging_dir.mkdir(parents=True, exist_ok=True)
        upload_logs: list[str] = []
        uploaded_summary: list[tuple[str, str, int]] = []
        target_tbl = f"{schema_name}.{upload_entity_cfg.table_name}"

        with st.status(
            f"Uploading {len(uploaded_files)} file(s) to {target_tbl}...",
            expanded=True,
        ) as status:
            log_box = st.empty()

            def _on_upload_progress(msg: str) -> None:
                upload_logs.append(msg)
                log_box.code("\n".join(upload_logs[-60:]), language="text")

            conn = get_postgres_connection()
            try:
                for idx, uf in enumerate(uploaded_files, start=1):
                    local_path = staging_dir / uf.name
                    local_path.write_bytes(uf.getbuffer())
                    _on_upload_progress(
                        f"[{upload_entity_name}] ({idx}/{len(uploaded_files)}) "
                        f"Uploading {uf.name} -> {target_tbl}"
                    )
                    try:
                        row_count = upload_local_file_to_postgres(
                            local_file=local_path,
                            schema_name=schema_name,
                            table_name=upload_entity_cfg.table_name,
                            conn=conn,
                            batch_size=BATCH_SIZE,
                            progress_callback=_on_upload_progress,
                        )
                        uploaded_summary.append((uf.name, target_tbl, row_count))
                        _on_upload_progress(f"Inserted {uf.name} ({row_count:,} rows)")
                    except Exception as file_exc:
                        logger.exception(f"Manual upload failed for {uf.name}: {file_exc}")
                        st.error(f"**{uf.name}**: {file_exc}")
                status.update(label="Manual upload complete", state="complete")
            finally:
                conn.close()

        if uploaded_summary:
            st.session_state["manual_upload_summary"] = uploaded_summary
            st.session_state["manual_upload_key_num"] = uploader_key_num + 1
            st.rerun()

# --- Tab 3: Generate Reports (Monthly vs Single File) ---
with tab_reports:
    st.subheader("Run Report Queries on PostgreSQL Data")
    report_scope = st.radio(
        "Report Scope",
        options=["Monthly Report (Full Month)", "Single File Report (By source_name)"],
        horizontal=True,
    )

    if report_scope.startswith("Monthly"):
        monthly_entities = st.multiselect(
            "Select Entities to Run",
            options=list(ENTITIES.keys()),
            default=selected_entities,
            key="monthly_report_entities",
        )
        if st.button(
            "Generate Monthly Reports",
            type="primary",
            disabled=not monthly_entities,
        ):
            all_outputs = []
            query_logs: list[str] = []
            with st.status("Executing monthly queries...", expanded=True) as status:
                log_box = st.empty()

                def _on_q(msg: str) -> None:
                    query_logs.append(msg)
                    log_box.code("\n".join(query_logs[-60:]), language="text")

                conn = get_postgres_connection()
                try:
                    for entity_name in monthly_entities:
                        try:
                            outputs = generate_reports_for_entity(
                                conn=conn,
                                entity_cfg=ENTITIES[entity_name],
                                schema_name=schema_name,
                                month_name=month_name,
                                file_name=None,
                                output_dir=DEFAULT_OUTPUT_DIR,
                                progress_callback=_on_q,
                            )
                            all_outputs.extend(outputs)
                        except Exception as exc:
                            logger.error(f"Monthly report error for {entity_name}: {exc}")
                            st.error(f"{entity_name}: {exc}")
                finally:
                    conn.close()
                status.update(label="Monthly reports generated", state="complete")
            st.session_state["generated_workbooks"] = all_outputs
    else:
        col_ent, col_refresh = st.columns([2, 1])
        with col_ent:
            target_entity = st.selectbox(
                "Select Entity",
                options=list(ENTITIES.keys()),
            )
        with col_refresh:
            st.write("")
            st.write("")
            refresh_files = st.button("Load Uploaded Files", width="stretch")

        cache_key = f"files_{schema_name}_{target_entity}"
        if refresh_files:
            try:
                st.session_state[cache_key] = list_uploaded_files_for_entity(
                    target_entity, target_date=target_date
                )
            except Exception as exc:
                logger.error(f"Failed loading files for {target_entity}: {exc}")
                st.error(f"Could not fetch uploaded files: {exc}")
                st.session_state[cache_key] = []

        available_files = st.session_state.get(cache_key)
        if available_files is None:
            st.info("Click **Load Uploaded Files** to list `source_name` files from PostgreSQL.")
        elif not available_files:
            st.warning(
                f"No uploaded files found in `{schema_name}.{ENTITIES[target_entity].table_name}`."
            )
        else:
            chosen_file = st.selectbox(
                "Select `source_name` File",
                options=available_files,
            )
            if st.button("Generate Single-File Report", type="primary"):
                query_logs = []
                with st.status(f"Running per-file queries for {chosen_file}...", expanded=True) as status:
                    log_box = st.empty()

                    def _on_qf(msg: str) -> None:
                        query_logs.append(msg)
                        log_box.code("\n".join(query_logs[-60:]), language="text")

                    conn = get_postgres_connection()
                    try:
                        outputs = generate_reports_for_entity(
                            conn=conn,
                            entity_cfg=ENTITIES[target_entity],
                            schema_name=schema_name,
                            month_name=month_name,
                            file_name=chosen_file,
                            output_dir=DEFAULT_OUTPUT_DIR,
                            progress_callback=_on_qf,
                        )
                        st.session_state["generated_workbooks"] = outputs
                        status.update(label="Single-file report generated", state="complete")
                    except Exception as exc:
                        logger.exception(f"Single-file report failed: {exc}")
                        st.error(f"Report generation failed: {exc}")
                        status.update(label="Report generation failed", state="error")
                    finally:
                        conn.close()

    st.divider()
    st.subheader("View SQL Query (Copy for pgAdmin)")
    col_q_ent, col_q_sub, col_q_rep = st.columns(3)
    with col_q_ent:
        sql_entity_name = st.selectbox(
            "Entity",
            options=list(ENTITIES.keys()),
            key="sql_preview_entity",
        )
    sql_entity_cfg = ENTITIES[sql_entity_name]
    with col_q_sub:
        sql_query_entity = st.selectbox(
            "Query Variant",
            options=list(sql_entity_cfg.query_entities),
            key=f"sql_preview_variant_{sql_entity_name}",
        )
    with col_q_rep:
        report_labels = {
            f"{sheet_name} ({report_type})": report_type
            for report_type, sheet_name in REPORT_SHEETS.items()
        }
        sql_report_label = st.selectbox(
            "Report / Sheet",
            options=list(report_labels.keys()),
            key="sql_preview_report",
        )
        sql_report_type = report_labels[sql_report_label]

    sql_file_filter = None
    if not report_scope.startswith("Monthly"):
        sql_file_filter = st.text_input(
            "Optional `source_name` Filter (leave blank for full month)",
            value="",
            key="sql_preview_file_filter",
        ).strip() or None

    if st.button("Show SQL Query", key="show_sql_query_btn"):
        try:
            table_columns = None
            try:
                conn = get_postgres_connection()
                try:
                    table_columns = get_existing_columns(
                        conn, schema_name, sql_entity_cfg.table_name
                    )
                finally:
                    conn.close()
            except Exception as db_exc:
                logger.warning(
                    f"Could not fetch columns for {schema_name}.{sql_entity_cfg.table_name}: {db_exc}"
                )
                st.warning(
                    f"Could not fetch live table columns from `{schema_name}.{sql_entity_cfg.table_name}` "
                    f"({db_exc}). Showing raw query without column mapping."
                )

            if sql_file_filter:
                sql_text = query_selection_by_file(
                    entity=sql_query_entity,
                    report_type=sql_report_type,
                    schema_name=schema_name,
                    table_name=sql_entity_cfg.table_name,
                    file_name=sql_file_filter,
                    table_columns=table_columns,
                )
            else:
                sql_text = query_selection(
                    entity=sql_query_entity,
                    report_type=sql_report_type,
                    schema_name=schema_name,
                    table_name=sql_entity_cfg.table_name,
                    table_columns=table_columns,
                )
            st.session_state["sql_preview_text"] = sql_text
            st.session_state["sql_preview_meta"] = (
                f"{sql_entity_name} / {sql_query_entity} — {sql_report_label} "
                f"(`{schema_name}.{sql_entity_cfg.table_name}`)"
            )
        except Exception as exc:
            logger.error(f"Failed to load SQL query preview: {exc}")
            st.error(f"Could not load SQL query: {exc}")

    if st.session_state.get("sql_preview_text"):
        st.caption(
            f"Showing query for **{st.session_state['sql_preview_meta']}**. "
            "Use the copy button in the top-right corner of the code block to paste into pgAdmin."
        )
        st.code(st.session_state["sql_preview_text"], language="sql")

    if "generated_workbooks" in st.session_state and st.session_state["generated_workbooks"]:
        st.divider()
        _render_workbook_results(st.session_state["generated_workbooks"])

# --- Tab 4: Output Files & Cleanup ---
with tab_archive:
    st.subheader(f"Generated Workbooks in `{month_output_dir}`")
    if st.button("Refresh Files & Folders"):
        st.rerun()

    xlsx_files = sorted(
        month_output_dir.glob("*.xlsx"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not xlsx_files:
        st.info("No .xlsx reports generated in this month's folder yet.")
    else:
        for xlsx_path in xlsx_files:
            stat_info = xlsx_path.stat()
            mod_time = datetime.fromtimestamp(stat_info.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            size_kb = stat_info.st_size / 1024
            col_info, col_dl = st.columns([4, 1])
            with col_info:
                st.markdown(f"**{xlsx_path.name}** — {size_kb:.1f} KB · Updated `{mod_time}`")
            with col_dl:
                st.download_button(
                    label="Download",
                    data=xlsx_path.read_bytes(),
                    file_name=xlsx_path.name,
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"archive_{xlsx_path.name}",
                    width="stretch",
                )

    st.divider()
    st.subheader("Push Files to Network Drive")
    st.caption(
        f"Copies selected files into `<NETWORK_DRIVE_DIR>/<ENTITY>/{month_name}/`."
    )

    with st.container(border=True):
        net_col1, net_col2 = st.columns([2, 1])
        with net_col1:
            network_drive_input = st.text_input(
                "Network Drive Parent Folder (`NETWORK_DRIVE_DIR`)",
                value=configured_network_dir,
                placeholder=r"e.g. Z:\Jiostar_Reports or \\server\share\Jiostar or /mnt/network_drive",
            )
        with net_col2:
            scope_label = st.selectbox(
                "Files to Push",
                options=[
                    "Reports Only (.xlsx)",
                    "Raw Downloaded Files",
                    "Both (Reports + Raw Files)",
                ],
                index=0,
            )

        scope_map = {
            "Reports Only (.xlsx)": "reports",
            "Raw Downloaded Files": "raw",
            "Both (Reports + Raw Files)": "both",
        }
        overwrite_net = st.checkbox("Overwrite existing files on network drive", value=True)

        push_disabled = not network_drive_input.strip() or not selected_entities
        if st.button(
            "Push Files to Network Drive",
            type="primary",
            disabled=push_disabled,
            key="push_network_drive_btn",
        ):
            push_logs: list[str] = []
            with st.status("Pushing files to network drive...", expanded=True) as status:
                push_log_box = st.empty()

                def _on_push(msg: str) -> None:
                    push_logs.append(msg)
                    push_log_box.code("\n".join(push_logs[-60:]), language="text")

                try:
                    push_summary = push_files_to_network_drive(
                        network_drive_dir=network_drive_input.strip(),
                        month_name=month_name,
                        selected_entities=selected_entities,
                        file_scope=scope_map[scope_label],
                        output_dir=DEFAULT_OUTPUT_DIR,
                        download_dir=DEFAULT_DOWNLOAD_DIR,
                        overwrite=overwrite_net,
                        progress_callback=_on_push,
                    )
                    st.session_state["last_network_push"] = push_summary
                    status.update(label="Network drive push completed", state="complete")
                except Exception as exc:
                    logger.exception(f"Network drive push failed: {exc}")
                    st.error(f"Network drive push failed: {exc}")
                    status.update(label="Network drive push failed", state="error")

        if "last_network_push" in st.session_state:
            push_rows = [
                {
                    "Entity": item["entity"],
                    "Destination Folder": item["dest_dir"],
                    "Files Copied": len(item["copied"]),
                    "Skipped": len(item["skipped"]),
                    "Size (MB)": item["size_mb"],
                }
                for item in st.session_state["last_network_push"]
            ]
            st.dataframe(pd.DataFrame(push_rows), width="stretch", hide_index=True)

    st.divider()
    st.subheader("Folder Cleanup (Choose Which Folders to Delete)")
    col_dl_clean, col_out_clean = st.columns(2)
    with col_dl_clean:
        _render_folder_cleanup_section(
            label="Downloaded SFTP Staging Folders",
            root_dir=DEFAULT_DOWNLOAD_DIR,
            key_prefix="cleanup_downloads",
        )
    with col_out_clean:
        _render_folder_cleanup_section(
            label="Output Report Folders",
            root_dir=DEFAULT_OUTPUT_DIR,
            key_prefix="cleanup_output",
        )
