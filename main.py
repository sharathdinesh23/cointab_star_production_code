import argparse
from datetime import datetime
from pathlib import Path

from pipeline import ENTITIES, run_backend_pipeline
from sftp_db_operations import BATCH_SIZE, get_month_report

_, month_name = get_month_report()
SCHEMA_NAME = f"jiostar_{month_name}_report"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Download new monthly SFTP files locally, push to PostgreSQL, and generate Excel reports."
    )
    parser.add_argument(
        "--entities",
        nargs="+",
        choices=list(ENTITIES.keys()),
        default=list(ENTITIES.keys()),
        help="Entities to process (default: all).",
    )
    parser.add_argument(
        "--mode",
        choices=["monthly", "per_file", "both"],
        default="monthly",
        help="Report mode for newly uploaded files: monthly, per_file, or both.",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="Optional reference date (YYYY-MM-DD) for the reporting month.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional output directory override (default: ./output).",
    )
    parser.add_argument(
        "--download-dir",
        type=Path,
        default=None,
        help="Optional local staging directory override (default: ./downloads).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help="Batch size for PostgreSQL COPY (default: BATCH_SIZE from .env or 50000).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    target_date = (
        datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else None
    )

    kwargs = {
        "target_date": target_date,
        "selected_entities": args.entities,
        "report_mode": args.mode,
        "batch_size": args.batch_size,
    }
    if args.output_dir is not None:
        kwargs["output_dir"] = args.output_dir
    if args.download_dir is not None:
        kwargs["download_dir"] = args.download_dir

    results = run_backend_pipeline(**kwargs)

    print("\n=== Pipeline Summary ===")
    has_errors = False
    for r in results:
        if r.error:
            has_errors = True
            print(f"- {r.entity_name}: FAILED ({r.error})")
        elif r.skipped:
            print(f"- {r.entity_name}: No new files (already uploaded: {len(r.already_uploaded)})")
        else:
            total_rows = sum(r.uploaded_rows.values())
            print(
                f"- {r.entity_name}: Downloaded & uploaded {len(r.new_files)} new file(s) "
                f"({total_rows:,} rows), generated {len(r.generated_reports)} workbook(s)"
            )
    return 1 if has_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
