import pytest
from decimal import Decimal
from handler import execute_action, handle_webhook

@pytest.fixture
def base_tenant():
    return {"tenant_id": "test_org_01", "access_token": "secret_token_123"}

def test_track_buybox_ownership_invariants(base_tenant):
    payload = {
        "ml_listing_ids": ["MLB123456789", "MLB987654321"],
        "target_competitor_ids": ["seller_id_001", "seller_id_002"],
        "alert_threshold_percentage": 5.5
    }
    result = execute_action("track_buybox_ownership", payload, base_tenant)
    
    assert result["status"] == "success"
    assert "timestamp" in result
    assert result["alert_required"] is False
    metrics = result["ownership_metrics"]
    assert len(metrics) == 2
    assert metrics["MLB123456789"]["is_owner"] is True
    assert metrics["MLB987654321"]["full_badge"] is True

def test_calculate_lost_revenue_share_edge_cases(base_tenant):
    # Test with high threshold and specific price
    payload = {
        "ml_listing_ids": ["MLB111222333"],
        "base_price": "1000.00",
        "alert_threshold_percentage": "10.0",
        "currency_code": "USD"
    }
    result = execute_action("calculate_lost_revenue_share", payload, base_tenant)
    
    # 1000 - 16% fee = 840 net. 10% of 840 = 84.0
    assert result["revenue_impact"]["estimated_loss"] == 84.0
    assert result["revenue_impact"]["currency"] == "USD"
    assert result["breakdown"]["net"] == 840.0
    
    # Test with zero/invalid values
    payload_zero = {"ml_listing_ids": ["MLB111222333"], "base_price": "0.0"}
    result_zero = execute_action("calculate_lost_revenue_share", payload_zero, base_tenant)
    assert result_zero["revenue_impact"]["estimated_loss"] == 0.0

def test_audit_competitor_price_gap_logic(base_tenant):
    payload = {
        "ml_listing_ids": ["MLB555666777"],
        "target_competitor_ids": ["comp_a"],
        "alert_threshold_percentage": 5.0
    }
    result = execute_action("audit_competitor_price_gap", payload, base_tenant)
    
    # gap_val = 5.0 - 1.2 = 3.8
    assert result["audit_results"]["comp_a"]["price_gap_pct"] == 3.8
    assert result["audit_results"]["comp_a"]["status"] == "undercutting"
    assert "recommendation" in result

def test_handle_webhook_buybox_lost(base_tenant):
    payload = {
        "listing_id": "MLB999888777",
        "competitor_id": "rival_x"
    }
    result = handle_webhook("buybox.lost", payload, base_tenant)
    
    assert result["handled"] is True
    assert result["event_type"] == "buybox.lost"
    assert result["action_taken"] == "reprice_audit_triggered"
    assert "audit_data" in result
    assert result["audit_data"]["audit_results"]["rival_x"]["status"] == "undercutting"

def test_invalid_inputs_and_resilience(base_tenant):
    # Invalid ML ID format
    with pytest.raises(ValueError, match="Invalid Mercado Livre listing ID"):
        execute_action("track_buybox_ownership", {"ml_listing_ids": ["INVALID_ID"]}, base_tenant)
    
    # Unsupported event type
    result = handle_webhook("unknown.event", {}, base_tenant)
    assert result["handled"] is False
    assert result["reason"] == "Unsupported event type"
    
    # Unknown action
    result_action = execute_action("dance", {"ml_listing_ids": ["MLB123456789"]}, base_tenant)
    assert result_action["error"] == "Unknown action"

def test_boundary_thresholds(base_tenant):
    # Test extremely high threshold
    payload = {
        "ml_listing_ids": ["MLB123456789"],
        "alert_threshold_percentage": 100.0
    }
    result = execute_action("calculate_lost_revenue_share", payload, base_tenant)
    # 100.00 - 16% = 84.0 net. 100% of 84.0 = 84.0
    assert result["revenue_impact"]["estimated_loss"] == 84.0