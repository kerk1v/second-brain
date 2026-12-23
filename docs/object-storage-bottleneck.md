# Hetzner Object Storage — bottleneck assessment

**Status:** analysis, 2026-12-23; verdict accepted in ADR
[0063](decisions/0063-object-storage-not-a-bottleneck.md). No code, storage
configuration or plan quota was changed. Sources: Hetzner Docs "Object Storage Overview" (last change
2024-09-23), "Limits" section of that page, the Hetzner Object Storage
pricing page, and the current `secondbrain-test` deployment manifests. Network
latency was measured from the `spainip-k3s` node to
`https://hel1.your-objectstorage.com/`.

## Short answer

At the projected **50–100 paying users** with the current plans (5 GiB Pro,
50 GiB Team, 100 MB attachment limit) and normal note/image usage, Hetzner
Object Storage is **not the bottleneck — not even close**. The published hard
limits are one to two orders of magnitude above expected use:

- storage: 1.5–5.4 TB used against a **100 TB/bucket** limit (1.5–5.4%);
- requests: typical aggregate usage well under 10 req/s against **750 req/s
  per bucket and per source IP** (<1.5%; even a 100-user burst of 20 images
  each reaches 750/s only briefly);
- parallel sessions: about 20 active boto3 connections (API + worker) against
  **256 TCP sessions per source IP** (~8%);
- bandwidth: normal average is well under 1 MB/s against **10 Gbit/s per
  bucket**; only a pathological "all 100 Team users download their full 50 GiB
  quota in the same hour" (~11.9 Gbit/s) would exceed it.

The practical limits will be hit **inside the application first**:
the API and Next.js BFF buffer whole attachments and ZIP imports/exports in
memory on single replicas (API 2 GiB, web 512 MiB limits), and the boto3
client uses its default 10-connection pool per process. Those are the items
to watch; Hetzner's limits only become relevant far beyond 100 users or with
media-heavy usage.

## Published Hetzner Object Storage limits (retrieved 2026-12-23)

Source: Hetzner Docs, Object Storage Overview — Limits section.

| Limit | Value |
|---|---:|
| Requests per second per source IP | 750 |
| Requests per second per bucket | 750 |
| Bandwidth per bucket (read or write) | 10 Gbit/s |
| Active parallel TCP sessions per source IP | 256 |
| Storage per bucket | 100 TB |
| Objects per bucket | 50,000,000 |
| Object size | 5 TB max |
| Single PUT | 5 GB max |
| Multipart upload | 5 GB per part, 10,000 parts max |
| Metadata per object | 8 kB max |
| Minimum billable object size | 64 kB |

Billing-relevant limits (Hetzner pricing page, retrieved 2026-12-23):

- base price €6.49/month per account includes 1 TB storage and 1 TB outgoing
  (egress) traffic per month (hourly quotas; 1.008–1.116 TB egress depending
  on month length);
- additional storage €6.26/TB/month; additional egress €1.00/TB;
- the actual S3 operations (PUT/GET/DELETE) are free of charge; ingress and
  traffic internal to the Hetzner `eu-central` network zone are free;
- objects under 64 kB are billed as 64 kB.

## Deployment facts that shape the assessment

- Test deployment uses bucket `spainip-secondbrain-test` at
  `https://hel1.your-objectstorage.com` (Helsinki), one bucket per environment
  (not per user), shared by all tenants (ADR 0016/0058).
- The k3s node `spainip-k3s` is in Hetzner's Helsinki range; measured from
  that node to the HEL1 Object Storage endpoint: TCP connect ~1.2 ms, TLS
  handshake ~23–27 ms, TTFB ~25–29 ms. Low latency, close network proximity.
- One API replica (2 GiB memory limit), one worker replica (2 GiB), one web
  replica (512 MiB). All browser attachment traffic is proxied
  browser → Next.js BFF → API → object storage (ADR 0058); the browser never
  talks to the bucket.
- Per-request S3 operations in the application:
  - image upload: 1 PUT original + 1 PUT 512 px PNG preview (2 S3 ops);
  - non-image upload: 1 PUT (1 S3 op);
  - panel thumbnail: 1 GET `/preview`; editor image: 1 GET `/content` of the
    original bytes; download: 1 GET;
  - ZIP export: 1 GET per attachment, read sequentially, everything held in
    memory before the ZIP is returned;
  - ZIP import: 1 PUT per attachment + 1 PUT per image preview, sequential;
  - worker preview activity: no S3 GET when the upload-time thumbnail exists
    (returns `exists` early); backfill of old rows does 1 GET + 1 PUT.

## Headroom at 50 and 100 users

Base case throughout: 50 users = 40 Pro + 10 Team, 100 users = 80 Pro + 20
Team (same mix as [pricing-cost-model.md](pricing-cost-model.md)), and every
paid user at full plan quota. Quotas are GiB and Hetzner bills decimal TB.

### Storage and object count

| Measure | 50 users, base case | 100 users, base case | 100 users, all Team (worst case) | Hetzner limit |
|---|---:|---:|---:|---:|
| Storage | 0.752 TB | 1.503 TB | 5.369 TB | 100 TB |
| Share of limit | 0.8% | 1.5% | 5.4% | 100% |
| Objects if average file is 2 MB | ~376k | ~752k | ~2.68M | 50M (5.4%) |
| Objects if average file is 100 MB | ~7.5k | ~15k | ~53.7k | 50M (0.1%) |

The 50M-object cap is only reachable with tiny files: at the worst-case
5.369 TB full quota, hitting 50M objects requires an average object of about
107 kB (e.g. every user storing ~500k–820k tiny files). Normal notes with
occasional attachments are orders of magnitude below this. Many tiny files
do matter for **billing** (64 kB minimum billable size): 100,000 1 kB text
attachments are ~100 MB actual but ~6.4 GB billable; the app quota counts
actual bytes, so plan quota understates Hetzner storage cost for tiny-file
workloads.

### Request rate

The bucket allows 750 requests/s (both per bucket and per source IP; all pods
on this single node share the node's egress source IP). That is 45,000
requests/minute and 64.8M/day.

| Pattern | Requests/s | % of 750/s |
|---|---:|---:|
| 100 users each loading 20 thumbnails once every 5 minutes | 6.7 | 0.9% |
| 100 users each loading 20 thumbnails once per minute | 33 | 4.4% |
| 100 users each loading 10 full-size editor images every 30 s | 33 | 4.4% |
| Sustained limit to hit 750/s with 100 users | 7.5 per user continuously | 100% |

Bursts are small too: 100 users opening a 20-thumbnail view simultaneously
is 2,000 GETs, which clears in ~2.7 s at 750/s; browser caching
(`Cache-Control: private, max-age=300` on previews/content/downloads) removes
repeat views from the API within five minutes. At 50 users the per-user load
needed to saturate the bucket doubles again. ZIP exports/imports are
sequential per attachment, so they cannot burst the request limit.

### Parallel sessions and bandwidth

- **TCP sessions:** boto3's default connection pool is **10 connections** per
  process (`max_pool_connections=10`); with one API and one worker pod that is
  at most ~20 active sessions, ~7.8% of the 256-session per-source-IP limit.
  Scaling to more than ~25 API/worker processes with full pools on the same
  node would approach the session cap; the API pod count would be the trigger
  to watch.
- **Bandwidth:** 10 Gbit/s = 1.25 GB/s per bucket, shared by reads and writes.
  The base case total dataset (1.503 TB at 100 users) read in full over a day
  averages 17 MB/s (~0.14 Gbit/s); read in one hour it is 417 MB/s
  (~3.3 Gbit/s, 33% of the cap). The extreme all-Team 5.369 TB dataset read
  in one hour is 1.49 GB/s (~11.9 Gbit/s, 119%) — the only scenario in this
  analysis that exceeds the bucket bandwidth limit, and it requires every
  Team user to download their entire quota within the same hour. Under
  normal use the €20 server's own uplink is the smaller pipe (not measured
  here; S3 is not the limit).
- **Object size:** the 100 MB application attachment cap is 2% of the 5 GB
  single-PUT limit, so multipart uploads are unnecessary; the 5 TB object and
  8 kB metadata limits are irrelevant.

### Egress/cost

Included 1 TB/month egress supports, for example, 10,000 × 100 MB downloads
or 500,000 × 2 MB image reads per month. At 100 users that is 100 full-size
downloads per user per month before overage; extra egress is €1/TB (10 TB
extra = €9). If the API node and bucket qualify as internal `eu-central`
traffic, S3→API pulls are free and only the browser-facing part is metered;
either way egress is a small cost, not a performance bottleneck.

## What will actually bottleneck before Hetzner

These are application limits, documented here because they interact with
object-storage volume and are the real constraints at 100 users:

1. **Whole-file buffering on single replicas.** Uploads call
   `await request.body()` in the API and `request.arrayBuffer()` in the Next
   BFF; downloads call `storage.get_object()` (which reads the whole object
   into `bytes`) and `upstream.arrayBuffer()` in the BFF. At the 100 MB
   attachment cap, the 512 MiB web pod can only hold a handful of concurrent
   max-size transfers before OOM restart, and the 2 GiB API pod slightly more.
   Typical 2 MB images allow ~100+ concurrent transfers, so this only bites
   on large files or bursts.
2. **ZIP export/import are in-memory.** `gather_workspace_export` collects
   every attachment's bytes and `build_export_zip` builds the entire ZIP in
   memory; import parses the whole archive and holds all attachment payloads.
   A 50 GiB Team workspace cannot be exported by a 2 GiB API pod at all, and
   the 500 MB request / 2 GB uncompressed import limits already exceed
   comfortable pod memory. This is the first volume-related ceiling, long
   before Hetzner's 100 TB or 10 Gbit/s limits.
3. **boto3 pool of 10 per process.** Synchronous boto3 calls run in worker
   threads; 10 connections per process cap concurrent S3 operations at 10
   (per API pod) regardless of Hetzner's 256-session allowance. At ~25–100 ms
   per request that is roughly 100–400 small operations/s — still far above
   expected load at 100 users, but large transfers hold connections and a
   sequential ZIP export does one GET at a time. Tune the pool only if
   monitoring shows S3 wait time.
4. **Editor loads originals, not thumbnails.** The Attachments panel uses the
   512 px preview; the editor image node loads the original through
   `/content`. A note with many 10 MB images pulls 100 MB through S3 → API →
   BFF → browser per view. At 100 users this is still small for S3, but it
   multiplies egress, latency and pod memory; using resized/preview images in
   the editor (or streaming responses) would reduce it substantially.
5. **Single bucket and single node.** All tenants and both API/worker pods
   share the bucket's 750 req/s and 10 Gbit/s and (through the node) the
   256-session/750-req/s-per-source-IP limits. This is ample at 100 users; if
   the deployment grows to thousands of active users, media-heavy usage, or
   many API replicas, split buckets per environment/region and re-check
   per-source-IP limits.

## Verdict and thresholds

| Scenario | Bottleneck? |
|---|---|
| 50–100 users, normal notes/images, current plans | **No.** 0.8–5.4% storage, ~1–5% request rate, ~8% TCP sessions, normal bandwidth <1%. |
| 100 users all Team at full quota, normal usage | **No.** 5.4% storage; request and session limits still dominate margin. |
| 100 users all loading 20 images every minute | **No.** ~33 req/s = 4.4% of request cap; bandwidth still small for 2 MB images. |
| 100 Team users each downloading their full 50 GiB quota in one hour | **Yes, bandwidth.** ~11.9 Gbit/s vs 10 Gbit/s cap. |
| Tens of millions of tiny files | **Object-count cap** at 50M/bucket and 64 kB minimum billing; not realistic for normal notes. |
| Large-file bursts or large ZIP exports/imports | **Application memory** (API 2 GiB / web 512 MiB), well before Hetzner limits. |
| Thousands of active users on one bucket | Re-evaluate: per-bucket 750 req/s and 10 Gbit/s, per-source-IP 750 req/s/256 sessions become realistic planning limits. |

**Recommendation (recorded as ADR
[0063](decisions/0063-object-storage-not-a-bottleneck.md)):** do not change
storage provider or plan quotas for bottleneck reasons at 50–100 users. If usage grows, measure S3 request rate,
latency and pod memory; the first engineering work would be streaming
attachment/ZIP I/O, using previews in the editor, and tuning the boto3 pool —
not moving off Hetzner Object Storage.

## Sources

- Hetzner Docs — Object Storage Overview (Limits section), last change
  2024-09-23: https://docs.hetzner.com/storage/object-storage/overview/
- Hetzner Docs — Bandwidth or latency issues:
  https://docs.hetzner.com/storage/object-storage/troubleshooting/bandwidth-latency-issues/
- Hetzner Object Storage pricing: https://www.hetzner.com/storage/object-storage/
  (retrieved 2026-12-23: €6.49/month base incl. 1 TB storage + 1 TB egress,
  €6.26/TB extra storage, €1.00/TB extra egress, 64 kB minimum billable
  object)
- Current deployment and code: `fleet/secondbrain-test/api.yaml`
  (`S3_ENDPOINT=https://hel1.your-objectstorage.com`, 1 replica, 2 GiB
  memory), `web.yaml` (1 replica, 512 MiB), `worker.yaml` (1 replica),
  `services/api/app/attachments/storage.py` (boto3 default connection pool),
  `services/api/app/attachments/router.py`,
  `services/api/app/exports/bundle.py`, `services/api/app/exports/importer.py`.
