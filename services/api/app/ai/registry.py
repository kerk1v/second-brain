from __future__ import annotations

from dataclasses import dataclass

LOCAL_PROVIDER_ID = "local"
LOCAL_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
LOCAL_EMBEDDING_DIMENSIONS = 384
LOCAL_RERANK_MODEL = "ms-marco-MiniLM-L-6-v2"
LOCAL_RERANK_SOURCE = "Xenova/ms-marco-MiniLM-L-6-v2"
#: Backwards-compatible alias; local embeddings are 384-dimensional.
STORAGE_EMBEDDING_DIMENSIONS = LOCAL_EMBEDDING_DIMENSIONS

REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high")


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
    requires_credentials: bool = True

    def model(self, model_id: str) -> ModelSpec:
        for item in self.models:
            if item.model == model_id:
                return item
        raise ValueError(f"Unknown model {model_id!r} for provider {self.id!r}")


PROVIDERS: dict[str, ProviderSpec] = {
    "openai": ProviderSpec(
        id="openai",
        label="OpenAI",
        capabilities=frozenset({"chat", "reasoning"}),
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
        ),
        default_models={"chat": "gpt-4.1"},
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
    "google": ProviderSpec(
        id="google",
        label="Google (Gemini)",
        capabilities=frozenset({"chat", "reasoning"}),
        models=(
            ModelSpec(
                model="gemini-2.5-pro",
                capabilities=frozenset({"chat", "reasoning"}),
                reasoning_efforts=("low", "medium", "high"),
                context_window=1_048_576,
            ),
            ModelSpec(
                model="gemini-2.5-flash",
                capabilities=frozenset({"chat", "reasoning"}),
                reasoning_efforts=("minimal", "low", "medium", "high"),
                context_window=1_048_576,
            ),
        ),
        default_models={"chat": "gemini-2.5-flash"},
    ),
    "mistral": ProviderSpec(
        id="mistral",
        label="Mistral",
        capabilities=frozenset({"chat", "reasoning"}),
        models=(
            ModelSpec(
                model="mistral-large-latest",
                capabilities=frozenset({"chat"}),
                context_window=131_072,
            ),
            ModelSpec(
                model="mistral-medium-latest",
                capabilities=frozenset({"chat"}),
                context_window=131_072,
            ),
            ModelSpec(
                model="magistral-medium-latest",
                capabilities=frozenset({"chat", "reasoning"}),
                reasoning_efforts=("low", "medium", "high"),
                context_window=131_072,
            ),
        ),
        default_models={"chat": "mistral-large-latest"},
    ),
    "openrouter": ProviderSpec(
        id="openrouter",
        label="OpenRouter",
        capabilities=frozenset({"chat", "reasoning"}),
        models=(
            ModelSpec(
                model="openrouter/auto",
                capabilities=frozenset({"chat"}),
                context_window=128_000,
            ),
            ModelSpec(
                model="openai/gpt-4.1",
                capabilities=frozenset({"chat"}),
                context_window=1_047_576,
            ),
            ModelSpec(
                model="anthropic/claude-sonnet-4.5",
                capabilities=frozenset({"chat", "reasoning"}),
                reasoning_efforts=REASONING_EFFORTS,
                context_window=200_000,
            ),
        ),
        default_models={"chat": "openrouter/auto"},
    ),
    LOCAL_PROVIDER_ID: ProviderSpec(
        id=LOCAL_PROVIDER_ID,
        label="Local (CPU)",
        capabilities=frozenset({"embeddings", "rerank"}),
        models=(
            ModelSpec(
                model=LOCAL_EMBEDDING_MODEL,
                capabilities=frozenset({"embeddings"}),
                dimensions=(LOCAL_EMBEDDING_DIMENSIONS,),
            ),
            ModelSpec(
                model=LOCAL_RERANK_MODEL,
                capabilities=frozenset({"rerank"}),
            ),
        ),
        default_models={
            "embeddings": LOCAL_EMBEDDING_MODEL,
            "rerank": LOCAL_RERANK_MODEL,
        },
        requires_credentials=False,
    ),
}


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
                "requires_credentials": spec.requires_credentials,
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
