from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

CATALOG_PATH = Path(__file__).with_name("model_pricing.json")


class PricingError(ValueError):
    pass


@dataclass(frozen=True)
class PriceSnapshot:
    version: str
    currency: str
    provider: str
    model: str
    capability: str
    input_price_per_million: Decimal
    output_price_per_million: Decimal
    cached_input_price_per_million: Decimal
    reasoning_price_per_million: Decimal
    request_price_usd: Decimal


@lru_cache
def load_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def get_price(provider: str, model: str, capability: str = "embeddings") -> PriceSnapshot:
    catalog = load_catalog()
    for entry in catalog.get("models", []):
        if (
            entry.get("provider") == provider
            and entry.get("model") == model
            and entry.get("capability") == capability
        ):
            return PriceSnapshot(
                version=str(catalog.get("version", "")),
                currency=str(catalog.get("currency", "USD")),
                provider=provider,
                model=model,
                capability=capability,
                input_price_per_million=Decimal(str(entry.get("input_price_per_million", 0))),
                output_price_per_million=Decimal(str(entry.get("output_price_per_million", 0))),
                cached_input_price_per_million=Decimal(
                    str(entry.get("cached_input_price_per_million", 0))
                ),
                reasoning_price_per_million=Decimal(
                    str(entry.get("reasoning_price_per_million", 0))
                ),
                request_price_usd=Decimal(str(entry.get("request_price_usd", 0))),
            )
    raise PricingError(f"No price catalog entry for {provider}/{model} ({capability})")


def compute_cost(
    price: PriceSnapshot,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cached_input_tokens: int = 0,
    reasoning_tokens: int = 0,
    request_units: int = 1,
) -> Decimal:
    million = Decimal(1_000_000)
    cost = (
        Decimal(input_tokens) * price.input_price_per_million
        + Decimal(output_tokens) * price.output_price_per_million
        + Decimal(cached_input_tokens) * price.cached_input_price_per_million
        + Decimal(reasoning_tokens) * price.reasoning_price_per_million
    ) / million
    cost += Decimal(request_units) * price.request_price_usd
    return cost.quantize(Decimal("0.000000001"), rounding=ROUND_HALF_UP)
