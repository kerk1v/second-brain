# 0041 — Stripe Billing integration: Checkout, Customer Portal and signed webhooks

- Status: Accepted; implemented and activated in Stripe test mode on `secondbrain-test`
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context

ADR [0038](0038-saas-account-layer.md) chose Stripe Billing and ADR
[0040](0040-operator-plan-catalog-pricing.md) gave operators a plan catalog
with monthly and yearly prices. The owner asked to implement the Stripe
integration for the active Stripe account. Until API keys and a webhook
signing secret are provided, the deployment reports billing as not configured
and the existing app keeps working.

## Decision

- **Prices come from the plan catalog.** No Stripe Products/Prices are
  required: Checkout Sessions use inline `price_data` built from the active
  plan's `monthly_price_usd` or `yearly_price_usd` (converted to cents,
  recurring interval `month` or `year`), with plan, interval and tenant id in
  session and subscription metadata. Editing a plan price changes new
  checkouts immediately.
- **Checkout:** workspace owners/admins call `POST
  /v1/workspaces/{tenant}/billing/checkout {plan, interval}`; the API creates
  a Stripe Checkout Session in subscription mode (reusing the stored
  `stripe_customer_id` or passing `customer_email`), adds
  `trial_period_days` from the plan's `trial_days` only for a first
  subscription without a stored subscription and without `trial_used`, and
  returns the hosted checkout URL. Free plans and inactive/unknown plans are
  rejected with 422. Success/cancel URLs point to the workspace settings page.
- **Customer Portal:** `POST /v1/workspaces/{tenant}/billing/portal` creates a
  Billing Portal session for the stored customer (409 when there is none), so
  owners/admins can change payment methods, switch plans and cancel.
- **Webhook:** public `POST /v1/webhooks/stripe` verifies the Stripe-Signature
  HMAC-SHA256 header with a tolerance window, deduplicates by event id in
  `stripe_events`, and handles `checkout.session.completed`,
  `customer.subscription.created|updated|deleted`, `invoice.paid` and
  `invoice.payment_failed`. Subscription state (plan from metadata, status
  active/trialing/past_due/canceled, interval, current period end, trial end)
  is written to `tenants` and `tenants.settings`; cancellation downgrades the
  workspace to Free and clears the subscription id while keeping the customer
  id. Late checkout events and $0 trial invoices do not overwrite a trialing
  status. Every change writes an audit event with no actor. The public web
  route `/api/webhooks/stripe` forwards the raw body and signature to the API
  without user auth.
- **Schema (migration `0011_stripe_billing`):** `tenants.stripe_customer_id`,
  `stripe_subscription_id`, `billing_interval`, `current_period_end` (unique
  indexes on customer/subscription ids) and the `stripe_events` table.
- **Read APIs:** `GET /v1/billing/plans` (authenticated; active plans with
  limits, monthly/yearly prices, savings percentage and trial days) and
  `GET /v1/workspaces/{tenant}/billing` (plan, status, interval, trial and
  period end, limits, whether billing is configured, whether the caller can
  manage billing).
- **UI:** Settings gains a **Plan and billing** card showing the current plan,
  status, limits and price line, purchasable plans with Monthly/Yearly buttons
  and yearly savings badges, Manage subscription (portal), checkout return
  notices, and clear disabled/error states; only owner/admin can act.
- **Configuration:** `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`; optional
  `STRIPE_API_BASE_URL` (tests), `STRIPE_PORTAL_RETURN_URL`,
  `STRIPE_TIMEOUT_SECONDS`, `STRIPE_WEBHOOK_TOLERANCE_SECONDS`. Missing keys
  disable billing gracefully (`billing-not-configured` 503 on checkout/portal,
  no-op webhook refusal) without affecting the rest of the app. In the test
  deployment the keys are read from a `secondbrain-stripe` Secret
  (`secretKeyRef`, optional) sealed from the owner's local values; webhook URL
  is `https://sb-test.kerkhoff.es/api/webhooks/stripe`.

## Consequences

- No Stripe products/prices or Stripe Tax configuration are managed in code;
  tax settings, receipts and invoices come from the Stripe dashboard/account.
- Price changes in the catalog are not versioned; existing subscriptions keep
  their Stripe subscription/price behaviour (the catalog stores only the plan
  definition, not a history).
- Webhook processing is synchronous in the API request; Stripe retries failed
  deliveries and duplicates are ignored via `stripe_events`.
- Live checkout/webhook flows require the owner's Stripe keys and a webhook
  endpoint created in the Stripe dashboard. In `secondbrain-test` this is now
  active in Stripe **test mode**: the optional `secondbrain-stripe` Secret is
  sealed with a restricted test key and the webhook signing secret for
  `https://sb-test.kerkhoff.es/api/webhooks/stripe` (six events confirmed via
  the Stripe API). A Checkout Session was created against the live Stripe API
  and returned a hosted checkout URL; a Billing Portal session for a real test
  customer returned a portal URL; signature-valid subscription events were
  delivered to the public webhook endpoint and moved the workspace to Pro
  (trialing), ignored a duplicate event and downgraded it to Free on
  deletion. Completing the hosted card form in a browser and switching to
  live-mode keys were not performed here (live mode needs the owner's live
  key and live webhook endpoint).

## Verification

- Backend: ruff clean; `tests/test_phase6_stripe.py` (6 tests) covers public
  plans and billing status, role checks, unconfigured state, checkout/portal
  request payloads (prices, interval, metadata, trial, customer reuse), Stripe
  error mapping, webhook signature/expiry/duplicates, subscription lifecycle
  (checkout → trial → past due → paid → deleted), event ordering and audit
  rows. Full backend suite passed (145 tests).
- Web: tsc/eslint clean; vitest 31 files / 142 tests including billing panel
  and webhook BFF route tests; production build includes
  `/api/webhooks/stripe`.
