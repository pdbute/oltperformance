# Feature: web-pro-enhancements
# Property 24: Descripciones de endpoints en español
"""
Property test for OpenAPI endpoint descriptions.

- Property 24: Para cualquier endpoint registrado en la aplicación FastAPI,
  el esquema OpenAPI debe contener una descripción no vacía para ese endpoint.

Uses Hypothesis to sample from all registered endpoints and verify each has
a non-empty description or summary in the OpenAPI schema.

**Validates: Requirements 12.2**
"""

from __future__ import annotations

import os

from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

os.environ.setdefault("AUTH_DISABLED", "1")

from olt_perf_tester.web.app import app  # noqa: E402


# ---------------------------------------------------------------------------
# Extract all (path, method) pairs from the OpenAPI schema
# ---------------------------------------------------------------------------

_openapi_schema = app.openapi()
_paths = _openapi_schema.get("paths", {})

_all_operations: list[tuple[str, str]] = []
for path, methods in _paths.items():
    for method in methods:
        if method in ("get", "post", "put", "delete", "patch"):
            _all_operations.append((path, method))

# Ensure we actually have endpoints to test
assert len(_all_operations) > 0, "No se encontraron endpoints en el esquema OpenAPI"

_operation_st = st.sampled_from(_all_operations)


# ---------------------------------------------------------------------------
# Property 24 — Descripciones de endpoints en español
# ---------------------------------------------------------------------------


@settings(
    max_examples=max(len(_all_operations), 100),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(operation=_operation_st)
def test_property_24_endpoint_has_description(operation: tuple[str, str]) -> None:
    """Para cualquier endpoint registrado, el esquema OpenAPI debe contener
    una descripción o summary no vacía.

    **Validates: Requirements 12.2**
    """
    path, method = operation
    op_detail = _paths[path][method]

    description = (op_detail.get("description") or "").strip()
    summary = (op_detail.get("summary") or "").strip()

    assert description or summary, (
        f"El endpoint {method.upper()} {path} no tiene descripción ni summary "
        f"en el esquema OpenAPI. Requerimiento 12.2 exige descripciones en español."
    )
