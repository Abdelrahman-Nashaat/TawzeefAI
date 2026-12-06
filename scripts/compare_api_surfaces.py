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
    methods = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}
    return {
        (method.upper(), path)
        for path, item in schema["paths"].items()
        for method in item
        if method.lower() in methods
    }


def _expand_schema(value, document, seen=frozenset()):
    """Resolve local OpenAPI schema references for structural comparison."""
    if isinstance(value, list):
        return [_expand_schema(item, document, seen) for item in value]
    if not isinstance(value, dict):
        return value
    reference = value.get("$ref")
    if reference and reference.startswith("#/components/schemas/"):
        name = reference.rsplit("/", 1)[-1]
        if name in seen:
            return {"recursive": name}
        base = document.get("components", {}).get("schemas", {}).get(name, {})
        siblings = {key: item for key, item in value.items() if key != "$ref"}
        return _expand_schema({**base, **siblings}, document, seen | {name})
    expanded = {
        key: _expand_schema(item, document, seen)
        for key, item in sorted(value.items())
        if key not in {"description", "title", "examples"}
    }
    if isinstance(expanded.get("required"), list):
        expanded["required"] = sorted(expanded["required"])
    return expanded


def _operation_contract(path_item, operation, document):
    parameters = {}
    for parameter in [*path_item.get("parameters", []), *operation.get("parameters", [])]:
        key = (parameter.get("in"), parameter.get("name"))
        parameters[key] = {
            "required": parameter.get("required", False),
            "schema": _expand_schema(parameter.get("schema", {}), document),
        }
    request = operation.get("requestBody", {})
    request_content = {
        media_type: _expand_schema(media.get("schema", {}), document)
        for media_type, media in sorted(request.get("content", {}).items())
    }
    responses = {}
    for status, response in sorted(operation.get("responses", {}).items()):
        content = {
            media_type: _expand_schema(media.get("schema", {}), document)
            for media_type, media in sorted(response.get("content", {}).items())
        }
        responses[status] = content
    return {
        "parameters": [
            {"in": location, "name": name, **parameters[(location, name)]}
            for location, name in sorted(parameters)
        ],
        "request_required": request.get("required", False),
        "request_content": request_content,
        "responses": responses,
    }


def main():
    sqlite = create_app(seed_demo=False)
    postgres = create_postgres_app(seed_demo=True)
    sqlite_ops, postgres_ops = operations(sqlite), operations(postgres)
    sqlite_document, postgres_document = sqlite.openapi(), postgres.openapi()
    contract_differences = []
    for method, path in sorted(sqlite_ops & postgres_ops):
        sqlite_contract = _operation_contract(
            sqlite_document["paths"][path], sqlite_document["paths"][path][method.lower()], sqlite_document
        )
        postgres_contract = _operation_contract(
            postgres_document["paths"][path],
            postgres_document["paths"][path][method.lower()],
            postgres_document,
        )
        if sqlite_contract != postgres_contract:
            contract_differences.append({
                "method": method,
                "path": path,
                "different_sections": [
                    section for section in sqlite_contract if sqlite_contract[section] != postgres_contract[section]
                ],
            })
    result = {
        "sqlite_operation_count": len(sqlite_ops),
        "postgres_demo_operation_count": len(postgres_ops),
        "exact_path_overlap_count": len(sqlite_ops & postgres_ops),
        "overlap_contract_match_count": len(sqlite_ops & postgres_ops) - len(contract_differences),
        "overlap_contract_difference_count": len(contract_differences),
        "overlap_contract_differences": contract_differences,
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
            "authorization, or runtime-equivalence assessment. Contract comparison "
            "covers OpenAPI parameters, request bodies, and response schemas only. "
            "Manually map renamed routes and verify behavior before treating a "
            "difference as a missing capability."
        ),
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
