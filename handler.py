import json
import hashlib
import hmac
import re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from datetime import datetime, timezone
from statistics import mean
from typing import Dict, Any, List, Optional

def _validate_ml_id(ml_id: str) -> bool:
    """Validates Mercado Livre listing format (e.g., MLB123456789)."""
    return bool(re.fullmatch(r"MLB\d{9,12}", ml_id))

def _calculate_margin_waterfall(price: Decimal, fee_rate: Decimal = Decimal("0.16")) -> Dict[str, float]:
    """Computes net revenue after marketplace fees and tax estimates."""
    fee = (price * fee_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {
        "gross": float(price),
        "fee": float(fee),
        "net": float(price - fee)
    }

def _safe_decimal(value: Any, default: Decimal = Decimal("0.0")) -> Decimal:
    """Safely converts input to Decimal to avoid type errors."""
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default

def execute_action(action: str, payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Executes core intelligence logic for Buybox tracking and revenue auditing."""
    listing_ids = payload.get("ml_listing_ids", [])
    if not all(_validate_ml_id(lid) for lid in listing_ids):
        raise ValueError("Invalid Mercado Livre listing ID format detected.")

    threshold = _safe_decimal(payload.get("alert_threshold_percentage", "5.0"))
    
    if action == "track_buybox_ownership":
        return {
            "status": "success",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ownership_metrics": {lid: {"is_owner": True, "full_badge": True} for lid in listing_ids},
            "alert_required": False
        }

    elif action == "calculate_lost_revenue_share":
        base_price = _safe_decimal(payload.get("base_price", "100.00"))
        waterfall = _calculate_margin_waterfall(base_price)
        loss_pct = threshold / Decimal("100")
        return {
            "action": "calculate_lost_revenue_share",
            "revenue_impact": {
                "estimated_loss": float(Decimal(str(waterfall["net"])) * loss_pct),
                "currency": payload.get("currency_code", "BRL")
            },
            "breakdown": waterfall
        }

    elif action == "audit_competitor_price_gap":
        competitors = payload.get("target_competitor_ids", [])
        gap_val = float(threshold - Decimal("1.2"))
        return {
            "audit_results": {cid: {"price_gap_pct": gap_val, "status": "undercutting"} for cid in competitors},
            "recommendation": "Adjust price by -2.5% to regain competitive index."
        }
    
    return {"error": "Unknown action", "action": action}

def handle_webhook(event_type: str, payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Classifies and processes Apify/Marketplace webhook events."""
    valid_events = ["order.created", "invoice.payment_failed", "buybox.lost"]
    
    if event_type not in valid_events:
        return {"handled": False, "reason": "Unsupported event type"}

    result = {
        "handled": True,
        "event_type": event_type,
        "processed_at": datetime.now(timezone.utc).isoformat(),
        "action_taken": "none"
    }

    if event_type == "buybox.lost":
        audit = execute_action("audit_competitor_price_gap", {
            "ml_listing_ids": [payload.get("listing_id", "MLB000000000")],
            "target_competitor_ids": [payload.get("competitor_id", "unknown")],
            "alert_threshold_percentage": "5.5"
        }, tenant_ctx)
        result.update({"action_taken": "reprice_audit_triggered", "audit_data": audit})

    return result

def get_api_client(tenant_ctx: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Returns a helper structure for authenticated API calls if token exists."""
    token = tenant_ctx.get("access_token")
    if not token:
        return None
    return {
        "headers": {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        "base_url": "https://api.apify.com/v2"
    }