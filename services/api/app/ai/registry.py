from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    model: str
    capabilities: frozenset[str]
    dimensions: tuple[int, ...] = ()
    reasoning_efforts: tuple[str, ...] = ()
    context_window: int | None = None


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    capabilities: frozenset[str]
    models: tuple[ModelSpec, ...]
    default_models: dict[str, str]

    def model(self, model_id: str) -> ModelSpec:
        for item in self.models:
            if item.model == model_id:
                return item
        raise ValueError(f"Unknown model {model_id!r} for provider {self.id!r}")


REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high")

PROVIDERS: dict[str, ProviderSpec] = {
    "openai": ProviderSpec(
        id="openai",
        label="OpenAI",
        capabilities=frozenset({"chat", "embeddings", "reasoning"}),
        models=(
            ModelSpec(
                model="gpt-4.1",
                capabilities=frozenset({"chat"}),
                context_window=1_047_576,
            ),
            ModelSpec(
                model="o4-mini",
                capabilities=frozenset({"chat", "reasoning"}),
                reasoning_efforts=REASONING_EFFORTS,
                context_window=200_000,
            ),
            ModelSpec(
                model="text-embedding-3-small",
                capabilities=frozenset({"embeddings"}),
                dimensions=(1536,),
            ),
            ModelSpec(
                model="text-embedding-3-large",
                capabilities=frozenset({"embeddings"}),
                dimensions=(1024, 1536, 3072),
            ),
        ),
        default_models={"chat": "gpt-4.1", "embeddings": "text-embedding-3-small"},
    ),
    "anthropic": ProviderSpec(
        id="anthropic",
        label="Anthropic",
        capabilities=frozenset({"chat", "reasoning"}),
        models=(
            ModelSpec(
                model="claude-sonnet-4-5",
                capabilities=frozenset({"chat", "reasoning"}),
                reasoning_efforts=REASONING_EFFORTS,
                context_window=200_000,
            ),
            ModelSpec(
                model="claude-haiku-4-5",
                capabilities=frozenset({"chat", "reasoning"}),
                reasoning_efforts=REASONING_EFFORTS,
                context_window=200_000,
            ),
        ),
        default_models={"chat": "claude-sonnet-4-5"},
    ),
    "deepseek": ProviderSpec(
        id="deepseek",
        label="DeepSeek",
        capabilities=frozenset({"chat", "reasoning"}),
        models=(
            ModelSpec(
                model="deepseek-chat",
                capabilities=frozenset({"chat"}),
                context_window=128_000,
            ),
            ModelSpec(
                model="deepseek-reasoner",
                capabilities=frozenset({"chat", "reasoning"}),
                reasoning_efforts=("low", "medium", "high"),
                context_window=128_000,
            ),
        ),
        default_models={"chat": "deepseek-chat"},
    ),
    "cohere": ProviderSpec(
        id="cohere",
        label="Cohere",
        capabilities=frozenset({"rerank"}),
        models=(
            ModelSpec(
                model="rerank-v3.5",
                capabilities=frozenset({"rerank"}),
            ),
        ),
        default_models={"rerank": "rerank-v3.5"},
    ),
    "voyage": ProviderSpec(
        id="voyage",
        label="Voyage AI",
        capabilities=frozenset({"rerank"}),
        models=(
            ModelSpec(model="rerank-2.5", capabilities=frozenset({"rerank"})),
            ModelSpec(model="rerank-2.5-lite", capabilities=frozenset({"rerank"})),
        ),
        default_models={"rerank": "rerank-2.5"},
    ),
}

#: Fixed storage dimension for Phase 4 pgvector chunks. Models that support other
#: dimensions can be requested at this dimension (OpenAI embeddings `dimensions`).
STORAGE_EMBEDDING_DIMENSIONS = 1536


def get_provider(provider_id: str) -> ProviderSpec:
    spec = PROVIDERS.get(provider_id)
    if spec is None:
        raise ValueError(f"Unknown provider {provider_id!r}")
    return spec


def models_for_capability(capability: str) -> list[ModelSpec]:
    result: list[ModelSpec] = []
    for spec in PROVIDERS.values():
        if capability not in spec.capabilities:
            continue
        for model in spec.models:
            if capability in model.capabilities:
                result.append(model)
    return result


def validate_model_selection(
    provider_id: str, model_id: str, reasoning_effort: str | None
) -> ModelSpec:
    spec = get_provider(provider_id)
    model = spec.model(model_id)
    if reasoning_effort is None:
        return model
    if reasoning_effort not in REASONING_EFFORTS:
        raise ValueError(f"Unsupported reasoning effort {reasoning_effort!r}")
    if not model.reasoning_efforts or reasoning_effort not in model.reasoning_efforts:
        raise ValueError(
            f"Model {model_id!r} for provider {provider_id!r} does not support "
            f"reasoning effort {reasoning_effort!r}"
        )
    return model


def provider_catalog() -> list[dict]:
    result = []
    for spec in PROVIDERS.values():
        result.append(
            {
                "id": spec.id,
                "label": spec.label,
                "capabilities": sorted(spec.capabilities),
                "default_models": dict(spec.default_models),
                "models": [
                    {
                        "model": model.model,
                        "capabilities": sorted(model.capabilities),
                        "dimensions": list(model.dimensions),
                        "reasoning_efforts": list(model.reasoning_efforts),
                        "context_window": model.context_window,
                    }
                    for model in spec.models
                ],
            }
        )
    return result
