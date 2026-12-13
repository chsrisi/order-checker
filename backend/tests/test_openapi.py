from src.config import SERVER_VERSION
from src.main import app


def test_openapi_has_product_metadata():
    schema = app.openapi()
    assert schema["info"]["title"] == "Bakingholic Order Checker API"
    assert schema["info"]["version"] == SERVER_VERSION
    assert len(schema["tags"]) >= 8


def test_regression_routes_are_exposed():
    paths = app.openapi()["paths"]
    assert "/auth/admin" in paths
    assert "/v2/orders/{order_sn}/picks/unassign" in paths
    assert "/admin/clear/outbound-items" in paths


def test_every_http_operation_has_summary_and_description():
    for path, path_item in app.openapi()["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            assert operation.get("summary"), f"missing summary: {method.upper()} {path}"
            assert operation.get("description"), f"missing description: {method.upper()} {path}"


def test_protected_operations_advertise_bearer_security():
    schema = app.openapi()
    assert schema["paths"]["/v2/outbound"]["post"]["security"]
    assert schema["paths"]["/admin/users"]["get"]["security"]
    assert "security" not in schema["paths"]["/meta"]["get"]


def test_user_schema_never_exposes_password_hash():
    operation = app.openapi()["paths"]["/admin/users"]["get"]
    schema_ref = operation["responses"]["200"]["content"]["application/json"]["schema"]
    item_ref = schema_ref["items"]["$ref"]
    component = app.openapi()["components"]["schemas"][item_ref.rsplit("/", 1)[-1]]
    assert "password_hash" not in component["properties"]
