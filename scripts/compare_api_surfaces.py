"""Compare the raw OpenAPI operations of the SQLite app and PostgreSQL demo.

This reports route-level differences only. Different paths can implement the
same capability, and matching routes do not prove equivalent behavior.
Creating the PostgreSQL app does not open a database connection; OpenAPI is
generated without running either app's lifespan.
"""

import json
import os
import re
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


_PATH_PARAMETER = re.compile(r"\{([^{}]+)\}")


def _path_shape(path):
    """Normalize path parameter names while preserving their positions."""
    return _PATH_PARAMETER.sub("{}", path)


def _path_parameter_names(path):
    return _PATH_PARAMETER.findall(path)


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


def _operation_contract(path_item, operation, document, path):
    path_names = _path_parameter_names(path)
    parameters = {}
    for parameter in [*path_item.get("parameters", []), *operation.get("parameters", [])]:
        location, name = parameter.get("in"), parameter.get("name")
        if location == "path":
            if name not in path_names:
                normalized_name = "<unmatched-path-parameter>"
            else:
                normalized_name = f"<path-parameter-{path_names.index(name)}>"
            key = (location, normalized_name)
        else:
            key = (location, name)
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
    sqlite_by_shape = {}
    postgres_by_shape = {}
    for method, path in sqlite_ops:
        sqlite_by_shape.setdefault((method, _path_shape(path)), []).append(path)
    for method, path in postgres_ops:
        postgres_by_shape.setdefault((method, _path_shape(path)), []).append(path)

    common_shapes = sqlite_by_shape.keys() & postgres_by_shape.keys()
    ambiguous_shapes = sorted(
        shape for shape in common_shapes
        if len(sqlite_by_shape[shape]) != 1 or len(postgres_by_shape[shape]) != 1
    )
    paired_shapes = sorted(common_shapes - set(ambiguous_shapes))
    route_pairs = []
    contract_differences = []
    for method, shape in paired_shapes:
        sqlite_path = sqlite_by_shape[(method, shape)][0]
        postgres_path = postgres_by_shape[(method, shape)][0]
        sqlite_contract = _operation_contract(
            sqlite_document["paths"][sqlite_path],
            sqlite_document["paths"][sqlite_path][method.lower()],
            sqlite_document,
            sqlite_path,
        )
        postgres_contract = _operation_contract(
            postgres_document["paths"][postgres_path],
            postgres_document["paths"][postgres_path][method.lower()],
            postgres_document,
            postgres_path,
        )
        differences = [
            section for section in sqlite_contract
            if sqlite_contract[section] != postgres_contract[section]
        ]
        route_pairs.append({
            "method": method,
            "sqlite_path": sqlite_path,
            "postgres_demo_path": postgres_path,
            "path_exact": sqlite_path == postgres_path,
            "contract_differences": differences,
        })
        if differences:
            contract_differences.append({
                "method": method,
                "sqlite_path": sqlite_path,
                "postgres_demo_path": postgres_path,
                "different_sections": differences,
            })
    paired_sqlite_ops = {
        (item["method"], item["sqlite_path"]) for item in route_pairs
    }
    paired_postgres_ops = {
        (item["method"], item["postgres_demo_path"]) for item in route_pairs
    }
    exact_contract_differences = [
        item for item in contract_differences if item["sqlite_path"] == item["postgres_demo_path"]
    ]
    result = {
        "sqlite_operation_count": len(sqlite_ops),
        "postgres_demo_operation_count": len(postgres_ops),
        "exact_path_overlap_count": len(sqlite_ops & postgres_ops),
        "path_shape_pair_count": len(route_pairs),
        "renamed_path_pair_count": sum(not item["path_exact"] for item in route_pairs),
        "path_shape_contract_match_count": len(route_pairs) - len(contract_differences),
        "path_shape_contract_difference_count": len(contract_differences),
        "path_shape_contract_differences": contract_differences,
        "route_pairs": route_pairs,
        "ambiguous_path_shapes": [
            {
                "method": method,
                "shape": shape,
                "sqlite_paths": sorted(sqlite_by_shape[(method, shape)]),
                "postgres_demo_paths": sorted(postgres_by_shape[(method, shape)]),
            }
            for method, shape in ambiguous_shapes
        ],
        "overlap_contract_match_count": len(sqlite_ops & postgres_ops) - len(exact_contract_differences),
        "overlap_contract_difference_count": len(exact_contract_differences),
        "overlap_contract_differences": exact_contract_differences,
        "sqlite_only_operations": [
            {"method": method, "path": path}
            for method, path in sorted(sqlite_ops - postgres_ops)
        ],
        "sqlite_operations_without_path_shape_match": [
            {"method": method, "path": path}
            for method, path in sorted(sqlite_ops - paired_sqlite_ops)
        ],
        "postgres_demo_only_operations": [
            {"method": method, "path": path}
            for method, path in sorted(postgres_ops - sqlite_ops)
        ],
        "postgres_demo_operations_without_path_shape_match": [
            {"method": method, "path": path}
            for method, path in sorted(postgres_ops - paired_postgres_ops)
        ],
        "notice": (
            "OpenAPI operation and path-shape comparison only. Path parameters are paired by position, "
            "not by name. Renamed paths are candidate structural matches, not proof of a shared capability. "
            "This is not a feature-parity, "
            "authorization, or runtime-equivalence assessment. Contract comparison "
            "covers OpenAPI parameters, request bodies, and response schemas only. "
            "Manually map renamed routes and verify behavior before treating a "
            "difference as a missing capability."
        ),
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
