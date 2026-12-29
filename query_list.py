import re
from pathlib import Path

from logger_config import logger

BASE_DIR = Path(__file__).resolve().parent
QUERIES_DIR = BASE_DIR / "queries"

REPORT_SHEETS = {
    "month": "monthly_report",
    "sku": "missing_sku",
    "invoice": "invoice_id_missing",
    "file": "file_summary",
    "worldpay": "worldpay_missing",
    "date": "start_end_missing",
    "duplicate": "duplicate_orders",
    "sync" : "sync_plan",
    "transaction_date":"transaction_date_less"

}

QUERY_FILES: dict[str, dict[str, str]] = {
    entity: {
        report_type: f"queries/{entity}/{report_type}.sql"
        for report_type in REPORT_SHEETS
    }
    for entity in ("india_micro", "india_w_micro", "sg", "uk", "canada")
}

_SQL_KEYWORDS_AND_ALIASES = {
    "with", "select", "from", "where", "as", "and", "or", "not", "in", "is",
    "null", "like", "case", "when", "then", "else", "end", "over", "partition",
    "by", "order", "asc", "desc", "group", "having", "limit", "distinct",
    "row_number", "trim", "to_char", "to_date", "to_timestamp", "abs", "round",
    "count", "sum", "min", "max", "coalesce", "nullif", "cast", "date", "time",
    "numeric", "text", "int", "integer", "bigint", "varchar", "boolean",
    "ranked", "final_report", "aggregated_report", "final_summary", "rn",
    "schema_name", "table_name",
}

_TOKEN_RE = re.compile(
    r"--[^\n]*"                  # SQL single-line comment
    r"|'(?:''|[^'])*'"           # SQL single-quoted string
    r'|"(?:""|[^"])*"'           # Double-quoted identifier
    r"|\b[a-zA-Z_][a-zA-Z0-9_]*\b"  # Unquoted identifier / keyword
    r"|\s+"                      # Whitespace
    r"|."                        # Any single punctuation/operator
)


def _normalize_col_key(name: str) -> str:
    """Normalize a column name for camelCase/snake_case/spacing matching."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def get_query_file_path(entity: str, report_type: str) -> Path:
    """Return the .sql file path for the given entity and report_type."""
    if entity not in QUERY_FILES:
        raise ValueError(f"Unsupported entity={entity!r}")
    if report_type not in QUERY_FILES[entity]:
        raise ValueError(f"Unsupported report_type={report_type!r} for entity={entity!r}")

    rel_path = QUERY_FILES[entity][report_type]
    full_path = (BASE_DIR / rel_path).resolve()
    if not full_path.is_file():
        raise FileNotFoundError(f"SQL query file not found: {full_path}")
    return full_path


def resolve_sql_columns(sql_text: str, table_columns: set[str] | None) -> str:
    """
    Adapt column identifiers in SQL to match the actual PostgreSQL table columns.

    Handles camelCase <-> snake_case <-> mixed case differences (e.g.,
    invoice_id <-> invoiceId, service_start_date <-> serviceStartDate,
    tax_amount <-> taxAmount) without touching string literals, comments,
    CTE names, or AS output aliases.
    """
    if not table_columns:
        return sql_text

    exact_set = set(table_columns)
    norm_map: dict[str, str] = {}
    for col in table_columns:
        norm_map.setdefault(_normalize_col_key(col), col)

    tokens = _TOKEN_RE.findall(sql_text)
    out: list[str] = []
    mapped_notes: dict[str, str] = {}

    def _prev_non_ws(idx: int) -> str:
        for j in range(idx - 1, -1, -1):
            if not tokens[j].isspace() and not tokens[j].startswith("--"):
                return tokens[j]
        return ""

    def _next_non_ws(idx: int) -> str:
        for j in range(idx + 1, len(tokens)):
            if not tokens[j].isspace() and not tokens[j].startswith("--"):
                return tokens[j]
        return ""

    for idx, tok in enumerate(tokens):
        if tok.isspace() or tok.startswith("--") or tok.startswith("'"):
            out.append(tok)
            continue

        is_quoted = tok.startswith('"') and tok.endswith('"')
        is_word = is_quoted or (tok[0].isalpha() or tok[0] == "_")

        if not is_word:
            out.append(tok)
            continue

        prev_tok = _prev_non_ws(idx)
        next_tok = _next_non_ws(idx)
        ident = tok[1:-1].replace('""', '"') if is_quoted else tok

        # Keep AS aliases, table/CTE qualifiers before '.', and function calls before '(' untouched
        if prev_tok.lower() == "as" or next_tok == "." or next_tok == "(":
            out.append(tok)
            continue

        if not is_quoted and ident.lower() in _SQL_KEYWORDS_AND_ALIASES:
            out.append(tok)
            continue

        if ident in exact_set:
            safe_ident = ident.replace('"', '""')
            out.append(f'"{safe_ident}"' if (is_quoted or any(c.isupper() for c in ident)) else tok)
            continue

        norm_key = _normalize_col_key(ident)
        actual_col = norm_map.get(norm_key)
        if actual_col:
            safe_actual = actual_col.replace('"', '""')
            out.append(f'"{safe_actual}"')
            if ident != actual_col:
                mapped_notes[ident] = actual_col
            continue

        out.append(tok)

    if mapped_notes:
        logger.debug(f"Auto-mapped SQL column(s) to table schema: {mapped_notes}")
    return "".join(out)


def query_selection(
    entity: str,
    report_type: str,
    schema_name: str,
    table_name: str,
    file_name: str | None = None,
    table_columns: set[str] | None = None,
) -> str:
    """Load the .sql file for entity/report_type, resolve columns, and bind schema/table."""
    sql_path = get_query_file_path(entity, report_type)
    raw_sql = sql_path.read_text(encoding="utf-8")

    if table_columns:
        raw_sql = resolve_sql_columns(raw_sql, table_columns)

    safe_schema = schema_name.replace('"', '""')
    safe_table = table_name.replace('"', '""')
    relation = f'"{safe_schema}"."{safe_table}"'

    if file_name:
        source_col = "source_name"
        if table_columns:
            for col in table_columns:
                if _normalize_col_key(col) == "sourcename":
                    source_col = col
                    break
        safe_source_col = source_col.replace('"', '""')
        safe_file = file_name.replace("'", "''")
        relation = (
            f'(SELECT * FROM {relation} WHERE "{safe_source_col}" = \'{safe_file}\') '
            "AS _source_filtered"
        )

    return raw_sql.replace("{schema_name}.{table_name}", relation)


def query_selection_by_file(
    entity: str,
    report_type: str,
    schema_name: str,
    table_name: str,
    file_name: str,
    table_columns: set[str] | None = None,
) -> str:
    """Load the .sql file for entity/report_type filtered to a single source_name file."""
    if not file_name:
        raise ValueError("file_name must be provided for per-file report generation.")
    return query_selection(
        entity,
        report_type,
        schema_name,
        table_name,
        file_name=file_name,
        table_columns=table_columns,
    )
