"""Compare the raw OpenAPI operations of the SQLite app and PostgreSQL demo.

This reports route-level differences only. Different paths can implement the
same capability, and matching routes do not prove equivalent behavior.
Creating the PostgreSQL app does not open a database connection; OpenAPI is
generated without running either app's lifespan.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

# The PostgreSQL app factory validates these values but keeps its pool closed
# until lifespan startup. Use a dummy endpoint so this audit cannot connect to
# an external or user database.
os.environ["TAWZEEF_POSTGRES_DSN"] = "postgresql://audit:audit@127.0.0.1:1/audit"
os.environ["TAWZEEF_POSTGRES_SCHEMA"] = "tawzeef_exp_12345678"
os.environ["TAWZEEF_DATABASE_ENGINE"] = "sqlite"
os.environ["TAWZEEF_ENABLE_GOOGLE"] = "0"

from app.main import create_app
from app.postgres_experimental import create_postgres_app


def operations(application):
    schema = application.openapi()
    return {
        (method.upper(), path)
        for path, item in schema["paths"].items()
        for method in item
    }


def main():
    sqlite = create_app(seed_demo=False)
    postgres = create_postgres_app(seed_demo=True)
    sqlite_ops, postgres_ops = operations(sqlite), operations(postgres)
    result = {
        "sqlite_operation_count": len(sqlite_ops),
        "postgres_demo_operation_count": len(postgres_ops),
        "exact_path_overlap_count": len(sqlite_ops & postgres_ops),
        "sqlite_only_operations": [
            {"method": method, "path": path}
            for method, path in sorted(sqlite_ops - postgres_ops)
        ],
        "postgres_demo_only_operations": [
            {"method": method, "path": path}
            for method, path in sorted(postgres_ops - sqlite_ops)
        ],
        "notice": (
            "Raw OpenAPI path comparison only. It is not a feature-parity, "
            "authorization, or runtime-equivalence assessment. Manually map "
            "renamed routes and verify behavior before treating a difference "
            "as a missing capability."
        ),
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
