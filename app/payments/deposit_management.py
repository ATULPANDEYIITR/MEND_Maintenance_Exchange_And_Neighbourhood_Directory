"""deposit_management module for MEND_Maintenance_Exchange_And_Neighbourhood_Directory.

Project purpose: Connects households with local repair professionals for appliances, clothing, furniture and bicycles. Supports repair requests, quotations, service records and customer feedback.

This module is an extension point for the domain capability represented by
its filename. Keep business rules here and expose stable functions to the
service layer. Validate inputs at module boundaries.
"""
from __future__ import annotations

def validate_payload(payload: dict) -> dict:
    """Return a defensive copy of a non-empty mapping."""
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)

def health_check() -> dict:
    """Return a minimal status response."""
    return {"module": "deposit_management", "status": "ok"}
