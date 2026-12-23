# Pricing cost model — paid plans at 50 and 100 users

**Status:** analysis, 2026-12-23. No plan price, quota or configuration was
changed by this analysis; the current catalog is recorded for comparison.

## Inputs and sources

- **Hetzner Object Storage** (`https://www.hetzner.com/storage/object-storage/`,
  retrieved 2026-12-23, prices exclude VAT):
  - base price **€6.49/month** including **1 TB storage** and **1 TB egress**
    traffic;
  - additional storage **€6.26/TB**;
  - additional egress **€1.00/TB**.
- **Server cost:** **€20.00/month** (given by the owner), treated as a single
  shared server for the whole deployment.
- **Currency conversion:** €1 = **$1.0678** (ECB reference rate via
  Frankfurter, 2026-12-23). Hetzner also displays USD list prices using its
  own conversion; all USD figures below are EUR costs converted at this ECB
  rate so the model is consistent.
- **Current paid plans** (live catalog, unchanged):
  - **Pro:** 5 GiB storage, 10,000 documents, 1 member, **$8/month or
    $80/year** (effective $6.67/month yearly).
  - **Team:** 50 GiB storage, 50,000 documents, 25 members, **$20/month or
    $200/year** (effective $16.67/month yearly).
  - Free, Free Large (admin-assigned) and Socios ASPATHI are zero-price and
    are not part of this calculation.
- **Projection:** 50 paying users in 3 months and 100 paying users in 6
  months. If the projection means total accounts including free sign-ups,
  replace the user count with the number of paying users (see the scaling
  note below).
- **Base-case assumptions:** 80% Pro / 20% Team mix; every paid user stores
  the full plan quota (conservative storage upper bound); one shared bucket
  per environment (the actual architecture, not one bucket per user);
  egress stays within the included 1 TB/month. Plan quotas are GiB; Hetzner
  bills storage in decimal TB, so 5 GiB = 0.0053687 TB and 50 GiB =
  0.0536871 TB per user.

### Storage bottleneck check

The cost model assumes Hetzner Object Storage is sized by storage and egress,
not by request or bandwidth limits. The published limits and the headroom at
these projections (750 req/s per bucket, 10 Gbit/s per bucket, 100 TB and 50M
objects per bucket) are assessed in
[object-storage-bottleneck.md](object-storage-bottleneck.md); at 50–100 users
the storage, request and session limits are far from binding.

## Formula

```text
storage_TB = (Pro_users × 5 GiB + Team_users × 50 GiB) ÷ 1,000,000,000,000
COGS_EUR   = €20.00 + €6.49 + max(0, storage_TB − 1) × €6.26
           + max(0, egress_TB − 1) × €1.00
COGS_USD   = COGS_EUR × 1.0678
Revenue for 50% gross margin = COGS ÷ (1 − 0.50) = 2 × COGS
```

Gross margin is `(revenue − COGS) ÷ revenue`; 50% gross margin therefore
means revenue equals twice the infrastructure COGS.

## Base case: 80% Pro / 20% Team, full plan storage

| | Month 3 | Month 6 |
|---|---:|---:|
| Paying users | 50 (40 Pro, 10 Team) | 100 (80 Pro, 20 Team) |
| Storage used | 700 GiB = 751.6 GB = 0.752 TB | 1,400 GiB = 1,503.2 GB = 1.503 TB |
| Extra storage cost | €0.00 (inside 1 TB) | 0.503 TB × €6.26 = €3.15 |
| Monthly COGS (EUR) | €26.49 | €29.64 |
| Monthly COGS (USD) | $28.29 | $31.65 |
| Revenue at 50% gross margin | €52.98 / $56.57 | €59.28 / $63.30 |
| Average revenue per paying user | $1.13 | $0.63 |

### Sensitivities (same full-quota assumption)

- **All Pro:** 50 users use 0.268 TB and 100 users use 0.537 TB; both stay
  inside the included 1 TB. COGS is $28.29/month in both months; revenue
  required for 50% margin is $56.57/month, or **$1.13/user at 50 users** and
  **$0.57/user at 100 users**.
- **All Team:** 50 users use 2.684 TB (extra €10.54), COGS €37.03 = $39.54;
  revenue required $79.09/month, or **$1.58/user**. 100 users use 5.369 TB
  (extra €27.35), COGS €53.84 = $57.49; revenue required $114.98/month, or
  **$1.15/user**.
- **Extra egress:** each TB above the included 1 TB adds €1.00 ≈ $1.07/month,
  negligible at these projections.
- **VAT:** all figures exclude VAT. If VAT cannot be reclaimed, add the
  applicable rate to the cost side.

## Current prices against the 50% margin target

| Scenario | Monthly revenue | Monthly COGS | Gross margin |
|---|---:|---:|---:|
| 50 users, 80/20, monthly prices | $520.00 | $28.29 | **94.6%** |
| 50 users, 80/20, yearly prices (monthly equivalent) | $433.33 | $28.29 | **93.5%** |
| 100 users, 80/20, monthly prices | $1,040.00 | $31.65 | **97.0%** |
| 100 users, 80/20, yearly prices (monthly equivalent) | $866.67 | $31.65 | **96.3%** |
| 100 all-Team users, monthly prices (worst storage case) | $2,000.00 | $57.49 | **97.1%** |

The current $8/$20 prices already exceed a 50% gross margin by a wide
margin: infrastructure COGS is roughly 3–6% of monthly revenue at the
projected scale. There is no cost-based need to raise prices. The figures
below show what cost-plus 50% pricing would look like if the owner chooses
to lower prices or add plan variants.

## Cost-plus pricing at 50% gross margin

Splitting revenue between plans at the current **Team = 2.5 × Pro** ratio
(keeping the same relative pricing as $8/$20 and $80/$200):

| Projection | Pro/month | Team/month | Required total revenue |
|---|---:|---:|---:|
| 50 users (40 Pro, 10 Team) | **$0.87** | **$2.18** | $56.57/month |
| 100 users (80 Pro, 20 Team) | **$0.49** | **$1.22** | $63.30/month |

The month-6 prices are lower only because the fixed server and base storage
cost is spread over twice as many users; setting the lower month-6 prices as
a fixed catalog price would give only ~11% gross margin at month 3. To keep
at least 50% margin from launch, use the month-3 cost-plus level or higher;
at 100 users that month-3 price produces ~72% gross margin.

### Payment-fee adjustment and a sensible rounded floor

The calculation above is infrastructure-only. Stripe charges approximately
2.9% + $0.30 per successful transaction (monthly subscriptions = one
transaction per user per month). At sub-$1 prices the fixed fee dominates:
the month-3 cost-plus prices above would fall well below 50% margin after
Stripe fees.

Including the estimated Stripe fee and solving for 50% gross margin at 50
users gives Pro ≈ **$1.41/month** and Team ≈ **$3.53/month** (80/20 mix,
2.5× ratio). A sensible rounded catalog floor that preserves ≥50% margin at
both projections and keeps the 2.5× ratio is:

- **Pro: $2/month or $20/year** (2 months free yearly).
- **Team: $5/month or $50/year** (2 months free yearly).

Resulting margins:

| Scenario | Revenue | Infra COGS | Stripe fees | Gross margin after Stripe |
|---|---:|---:|---:|---:|
| 50 users, 80/20, $2/$5 monthly | $130.00 | $28.29 | $18.77 | **63.8%** |
| 100 users, 80/20, $2/$5 monthly | $260.00 | $31.65 | $37.54 | **73.4%** |
| 50 users, 80/20, $20/$50 yearly | $108.33/mo eq. | $28.29 | $4.39/mo eq. | **69.8%** |
| 100 users, 80/20, $20/$50 yearly | $216.67/mo eq. | $31.65 | $8.78/mo eq. | **81.3%** |

Infrastructure-only margins for the $2/$5 monthly floor are 78.2% at 50
users and 87.8% at 100 users, so there is headroom if Stripe fees, partial
plan mix, or extra egress differ from the assumptions.

## Recommendation

1. **Current prices ($8/month Pro, $20/month Team; $80/$200 yearly) are
   already comfortably above the 50% gross-margin target** (~94–97% on
   infrastructure COGS). No price increase is needed on this model.
2. If the goal is to price at **cost-plus 50%** and grow adoption, the
   infrastructure-only floor is roughly **$0.87 Pro / $2.18 Team at 50 users**
   (or $1/$2.50 rounded). Because of Stripe's fixed fee, a practical rounded
   floor is **$2/month Pro and $5/month Team** ($20/$50 yearly), which yields
   about **64–73% gross margin after payment fees** at 50–100 users.
3. Keep prices above the $2/$5 floor unless payment processing moves to a
   flat/low-fee channel; below that, transaction fees consume the target
   margin.
4. **Scaling note if 50/100 are total accounts, not paying users:** divide
   by the paying-user count instead. For example with 25 paying users at
   month 3 (50 total accounts at 50% paid conversion), fixed cost per paying
   user doubles: the infrastructure-only 50% prices are Pro $1.74 and Team
   $4.35; a practical rounded floor with Stripe is about **$2.50 Pro /
   $6.25 Team** per month.
5. Not included in this COGS model: support, development, backups/PITR,
   monitoring, domain/e-mail, VAT, and AI provider costs (AI is
   bring-your-own and metered to the user in the app). Adding those business
   costs would raise the required price above the infrastructure-only floor.

## Verification of the numbers

All figures were computed with the formula above from the plan quotas in
`services/api/app/billing/plans.py` (5 GiB Pro, 50 GiB Team), the Hetzner
Object Storage calculator values retrieved on 2026-12-23, the €20/month
server assumption, and the ECB EUR/USD rate of 1.0678. Recalculate if
Hetzner's prices, the FX rate, plan mix, or paid conversion change.
