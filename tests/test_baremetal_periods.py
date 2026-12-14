from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from cubepath import CubePathClient
from cubepath.models import CreateBaremetalRequest
from cubepath.models.pricing import PricingResponse

PRICES = [
    {
        "period": "monthly",
        "months": 1,
        "price": 129.0,
        "setup_fee": 0.0,
        "monthly_equivalent": 129.0,
        "discount_percent": 0.0,
    },
    {
        "period": "quarterly",
        "months": 3,
        "price": 375.39,
        "setup_fee": 0.0,
        "monthly_equivalent": 125.13,
        "discount_percent": 3.0,
    },
]

BANK = {
    "detail": "Awaiting payment",
    "status": "awaiting_payment",
    "payment_method": "bank_transfer",
    "task_id": 77,
    "hostname": "db",
    "model": "E-2388G",
    "location": "us-mia-1",
    "billing_period": "quarterly",
    "period_months": 3,
    "setup_fee": 0.0,
    "period_price": 375.39,
    "monthly_price": 129.0,
    "addons_period": 0.0,
    "addons_setup": 0.0,
    "total": 375.39,
    "currency": "USD",
    "invoice_number": "INV-1",
    "due_date": "2026-12-17",
    "bank_info": {"iban": "ES00"},
}


def make_client(responses: dict[str, Any]) -> tuple[CubePathClient, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=responses.get(f"{request.method} {request.url.path}", {}))

    client = CubePathClient(
        "t",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
        max_retries=0,
    )
    return client, calls


def req(**kw: Any) -> CreateBaremetalRequest:
    return CreateBaremetalRequest(model_name="E-2388G", location_name="us-mia-1", hostname="db", password="x", **kw)


def test_catalog_prices_parsed() -> None:
    client, _ = make_client(
        {
            "GET /baremetal/models": {
                "locations": [
                    {"location_name": "MIA", "models": [{"model_name": "E-2388G", "price": 129.0, "prices": PRICES}]}
                ]
            }
        }
    )
    model = client.baremetal.list_models()[0].models[0]
    assert [p.period for p in model.prices] == ["monthly", "quarterly"]
    assert model.prices[1].months == 3 and model.prices[1].price == 375.39
    assert model.prices[1].monthly_equivalent == 125.13 and model.prices[1].discount_percent == 3.0
    assert model.prices[1].setup_fee == 0.0


def test_catalog_without_prices_is_empty() -> None:
    client, _ = make_client(
        {"GET /baremetal/models": {"locations": [{"location_name": "MIA", "models": [{"model_name": "x"}]}]}}
    )
    assert client.baremetal.list_models()[0].models[0].prices == []


def test_public_pricing_prices_parsed() -> None:
    res = PricingResponse.from_dict(
        {
            "baremetal": {
                "locations": [{"location_name": "MIA", "baremetal_models": [{"model_name": "x", "prices": PRICES}]}]
            }
        }
    )
    assert res.baremetal is not None
    assert res.baremetal.locations[0].baremetal_models[0].prices[1].period == "quarterly"


def test_deploy_sends_period_and_method_and_card_has_no_key() -> None:
    client, calls = make_client({"POST /baremetal/deploy/p1": {"task_id": "9", "message": "ok"}})
    client.baremetal.deploy("p1", req(billing_period="yearly", payment_method="card"))
    assert json.loads(calls[0].content)["billing_period"] == "yearly"
    assert json.loads(calls[0].content)["payment_method"] == "card"
    assert "idempotency-key" not in calls[0].headers


def test_deploy_default_body_unchanged() -> None:
    body = req().to_dict()
    assert "billing_period" not in body and "payment_method" not in body


def test_bank_transfer_given_key() -> None:
    client, calls = make_client({"POST /baremetal/deploy/p1": BANK})
    res = client.baremetal.deploy(
        "p1", req(billing_period="quarterly", payment_method="bank_transfer"), idempotency_key="k-1"
    )
    assert calls[0].headers["Idempotency-Key"] == "k-1"
    assert json.loads(calls[0].content)["payment_method"] == "bank_transfer"
    assert res.status == "awaiting_payment" and res.task_id == "77"
    assert res.invoice_number == "INV-1" and res.due_date == "2026-12-17"
    assert res.total == 375.39 and res.currency == "USD" and res.bank_info == {"iban": "ES00"}
    assert res.period_months == 3 and res.period_price == 375.39 and res.monthly_price == 129.0
    assert res.model == "E-2388G" and res.location == "us-mia-1" and res.billing_period == "quarterly"


def test_bank_transfer_generated_key() -> None:
    client, calls = make_client({"POST /baremetal/deploy/p1": {**BANK, "bank_info": None}})
    res = client.baremetal.deploy("p1", req(payment_method="bank_transfer"))
    uuid.UUID(calls[0].headers["Idempotency-Key"])
    assert res.bank_info is None
