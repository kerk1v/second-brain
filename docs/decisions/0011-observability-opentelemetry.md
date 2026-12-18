# 0011 — Observability: OpenTelemetry with self-hosted OTLP backend

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 1 includes the OpenTelemetry bootstrap. Open question: Q17.

## Options considered

1. Vendor SaaS telemetry backend.
2. Self-hosted OpenTelemetry collector in the cluster, exporting to the
   cluster's existing Prometheus/Loki/Grafana stack.

## Decision

Instrument the API (and later web/workers) with **OpenTelemetry SDKs**. Export
uses OTLP/HTTP only when `OTEL_EXPORTER_OTLP_ENDPOINT` is configured; otherwise
instrumentation is a no-op. The target backend is a **self-hosted OpenTelemetry
collector in the cluster** wired to the existing monitoring/logging stack when
telemetry export is enabled (phase 2+). `tenant_id` and `user_id` may appear as
internal UUID attributes with restricted backend access; note content, search
queries, prompts, credentials and tokens must never appear.

## Consequences

- Phase 1 has no vendor dependency and no telemetry leaves the cluster by
  default.
- Redaction tests and allowed-attribute rules from
  [observability.md](../observability.md) remain binding as instrumentation is
  extended.
- `OTEL_SERVICE_NAME` identifies `second-brain-api` and `second-brain-web`.

## Verification

- Tests assert the app starts with and without an OTLP endpoint configured and
  that health requests do not emit content attributes.
