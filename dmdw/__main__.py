"""Command-line interface.

Usage::

    python -m dmdw build-warehouse [--sales 100000]
    python -m dmdw benchmark [--product 1 --location 1 --runs 7]
    python -m dmdw generate-hospital [--records 5000] [--out data/hospital.csv]
    python -m dmdw train [--tabnet] [--save models/readmission.joblib]
    python -m dmdw predict --input patients.csv --output predictions.csv
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from dmdw import config


def _print_table(df) -> None:
    print(df.to_string(index=False))


def cmd_build_warehouse(args: argparse.Namespace) -> None:
    from dmdw.warehouse.etl import build_all

    print(f"Building OLTP database and warehouse with {args.sales:,} sales rows ...")
    counts, report = build_all(n_sales=args.sales, seed=args.seed)
    print("\nOLTP row counts:", counts)
    print("\nETL steps:")
    _print_table(report.as_frame())
    print("\nWarehouse row counts:", report.row_counts)
    print(f"\nDone in {report.total_seconds:.1f}s -> {config.OLTP_DB_PATH.name}, {config.WAREHOUSE_DB_PATH.name}")


def cmd_benchmark(args: argparse.Namespace) -> None:
    from dmdw.warehouse.benchmark import run_benchmark, write_report
    from dmdw.warehouse.etl import warehouse_exists

    if not warehouse_exists():
        sys.exit("Warehouse not found. Run `python -m dmdw build-warehouse` first.")
    params = {"product_id": args.product, "location_id": args.location}
    table, matches = run_benchmark(params, runs=args.runs)
    _print_table(table[["query", "schema", "median_ms", "min_ms", "max_ms", "rows"]].round(3))
    print("\nIdentical results across schemas:", matches)
    with closing(sqlite3.connect(config.WAREHOUSE_DB_PATH)) as conn:
        facts = conn.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
    path = write_report(table, matches, runs=args.runs, fact_rows=facts)
    print(f"\nReport written to {path.relative_to(config.ROOT_DIR)}")


def cmd_generate_hospital(args: argparse.Namespace) -> None:
    from dmdw.hospital.data_generator import generate_hospital_data

    df = generate_hospital_data(num_records=args.records, seed=args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(f"Wrote {len(df):,} patient records to {out}")


def _load_hospital(path: str | None):
    from dmdw.hospital.data_generator import generate_hospital_data, load_hospital_csv

    return load_hospital_csv(path) if path else generate_hospital_data()


def cmd_train(args: argparse.Namespace) -> None:
    from dmdw.hospital.models import tabnet_available, train_models

    if args.tabnet and not tabnet_available():
        sys.exit("TabNet requested but `pytorch-tabnet` is not installed (pip install -r requirements-optional.txt).")
    df = _load_hospital(args.data)
    print(f"Training on {len(df):,} records (readmission rate {df['readmitted'].mean():.1%}) ...")
    result = train_models(df, include_tabnet=args.tabnet)
    _print_table(result.metrics_table().round(3))
    print("\nTop features (permutation importance, best model):")
    _print_table(result.feature_importance.head(8).round(4))
    if args.save:
        import joblib

        path = Path(args.save)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(result.best.pipeline, path)
        print(f"\nSaved best model ({result.best_name}) to {path}")


def cmd_predict(args: argparse.Namespace) -> None:
    import joblib
    import pandas as pd

    from dmdw.hospital.models import FEATURES, predict_risk

    pipe = joblib.load(args.model)
    patients = pd.read_csv(args.input)
    missing = set(FEATURES) - set(patients.columns)
    if missing:
        sys.exit(f"Input is missing columns: {sorted(missing)}")
    scored = patients.join(predict_risk(pipe, patients))
    scored.to_csv(args.output, index=False)
    print(f"Scored {len(scored):,} patients -> {args.output}")
    print(scored["risk_band"].value_counts().to_string())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m dmdw", description="DMDW Analytics Platform CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("build-warehouse", help="generate OLTP data and run the ETL into the star schema")
    p.add_argument("--sales", type=int, default=config.WAREHOUSE_NUM_SALES)
    p.add_argument("--seed", type=int, default=config.RANDOM_SEED)
    p.set_defaults(func=cmd_build_warehouse)

    p = sub.add_parser("benchmark", help="time OLTP vs star schema queries and write docs/performance_report.md")
    p.add_argument("--product", type=int, default=1)
    p.add_argument("--location", type=int, default=1)
    p.add_argument("--runs", type=int, default=config.BENCHMARK_RUNS)
    p.set_defaults(func=cmd_benchmark)

    p = sub.add_parser("generate-hospital", help="write the synthetic hospital dataset to CSV")
    p.add_argument("--records", type=int, default=config.HOSPITAL_NUM_RECORDS)
    p.add_argument("--seed", type=int, default=config.RANDOM_SEED)
    p.add_argument("--out", default=str(config.DATA_DIR / "hospital_patients.csv"))
    p.set_defaults(func=cmd_generate_hospital)

    p = sub.add_parser("train", help="train and evaluate readmission models")
    p.add_argument("--data", help="hospital CSV (default: freshly generated data)")
    p.add_argument("--tabnet", action="store_true", help="also train the optional TabNet deep model")
    p.add_argument("--save", help="path to save the best model, e.g. models/readmission.joblib")
    p.set_defaults(func=cmd_train)

    p = sub.add_parser("predict", help="batch-score patients with a saved model")
    p.add_argument("--model", default=str(config.MODELS_DIR / "readmission.joblib"))
    p.add_argument("--input", required=True)
    p.add_argument("--output", default="predictions.csv")
    p.set_defaults(func=cmd_predict)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
