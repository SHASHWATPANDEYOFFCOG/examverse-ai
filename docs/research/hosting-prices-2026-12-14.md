# Hosting cost research: India-facing MVP (list prices fetched 14 Dec 2026)

**All totals below are estimates from list prices on 14 Dec 2026. They exclude taxes (18% GST) unless noted.** On-demand pricing, no reserved instances or savings plans, 730 h/month, USD.

**Exchange rate:** 1 USD = ₹92.7024. This is the RBI reference rate for 11 Dec 2026, the latest published before 14 Dec (a Monday). Source: MSE RBI reference rate archive, https://www.msei.in/markets/currency/historical-data/rbireferenceratearchives (CEIC shows the same 92.702 figure).

## Workload assumption (MVP)

| Component | Sizing used in the estimate |
|---|---|
| Next.js web | 2 containers × 0.5 vCPU / 1 GB |
| FastAPI API | 2 × 1 vCPU / 2 GB |
| Exam-API pool | 2 × 0.5 vCPU / 1 GB |
| Celery workers (OCR, docs, embeddings; CPU only) | 4 vCPU / 16 GB total, bursty (base case: always on) |
| ClamAV | 1 × 0.5 vCPU / 3 GB (ClamAV needs about 2–3 GB RAM) |
| **Compute total** | **8.5 vCPU / 27 GB** |
| PostgreSQL 17 + pgvector | ~2 vCPU / 8 GB, 100 GB storage, automated backups + PITR, HA preferred |
| Valkey / Redis cache | ~1–2 GB |
| Object storage | 200 GB stored; ~500 GB/month egress through a CDN |
| Other | CDN, load balancer, Sentry (Team), Grafana Cloud (Free) |

---

## Option A: AWS ap-south-1 (Mumbai)

Sources: the AWS Price List API, the official machine-readable price files behind aws.amazon.com/pricing, region `ap-south-1` (usage-type prefix `APS3`):
- ECS/Fargate: https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonECS/current/ap-south-1/index.csv (publication 2026-12-10)
- RDS: …/AmazonRDS/current/ap-south-1/index.csv (prices effective 2026-12-01)
- ElastiCache: …/AmazonElastiCache/current/ap-south-1/index.csv
- ELB: …/AWSELB/current/ap-south-1/index.csv
- S3: …/AmazonS3/current/ap-south-1/index.csv
- NAT Gateway: …/AmazonEC2/current/ap-south-1/index.csv
- Public IPv4: …/AmazonVPC/current/ap-south-1/index.csv
- CloudFront (global file): …/AmazonCloudFront/current/index.csv

### AWS price table

| Item | Unit price | Source URL | Notes |
|---|---|---|---|
| Fargate Linux **ARM** vCPU | $0.02383 / vCPU-hr | AmazonECS ap-south-1 price file | Effective 2026-11-01. ARM is now much cheaper than x86 (about 44% less per vCPU). |
| Fargate Linux ARM memory | $0.00261 / GB-hr | same | |
| Fargate Linux **x86** vCPU | $0.04256 / vCPU-hr | same | |
| Fargate Linux x86 memory | $0.004655 / GB-hr | same | |
| Fargate ephemeral storage | $0.000127 / GB-hr | same | First 20 GB per task is normally free (not re-verified) |
| RDS PostgreSQL db.t4g.large, Single-AZ | $0.167 / hr | AmazonRDS ap-south-1 price file | 2 vCPU / 8 GB, burstable |
| RDS PostgreSQL db.t4g.large, Multi-AZ | $0.334 / hr | same | |
| RDS PostgreSQL db.m7g.large, Single-AZ | $0.240 / hr | same | 2 vCPU / 8 GB, non-burstable (db.m8g.large is the same price) |
| RDS PostgreSQL db.m7g.large, Multi-AZ | $0.479 / hr | same | (db.m8g.large Multi-AZ: $0.48) |
| RDS gp3 storage, Single-AZ | $0.131 / GB-month | same | |
| RDS gp3 storage, Multi-AZ | $0.262 / GB-month | same | Multi-AZ cluster with readable standbys: $0.393 |
| RDS gp3 extra IOPS / throughput | $0.023 / IOPS-mo; $0.091 / MiBps-mo (Single-AZ); ×2 for Multi-AZ | same | Not needed at 100 GB baseline |
| RDS backup storage beyond free allocation | $0.095 / GB-month | same | |
| RDS T4g CPU credits (Unlimited mode) | $0.075 or $0.09 / vCPU-hr | same | Both rates appear in the file; which applies to PostgreSQL is not clear |
| **pgvector on RDS PostgreSQL** | n/a | https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-extensions.html | PG 17: pgvector 0.8.0 from 17.3 onward, **0.8.6 on 17.12**. PG 18 is supported since Nov 2025 (pgvector 0.8.1+). https://aws.amazon.com/about-aws/whats-new/2025/11/amazon-rds-postgresql-major-version-18/ |
| ElastiCache **Valkey** cache.t4g.micro (0.5 GiB) | $0.0160 / hr | AmazonElastiCache ap-south-1 price file | Valkey nodes are about 20% cheaper than Redis OSS nodes |
| ElastiCache Valkey cache.t4g.small (1.37 GiB) | $0.0328 / hr | same | |
| ElastiCache Valkey cache.t4g.medium (3.09 GiB) | $0.0648 / hr | same | |
| ElastiCache Valkey cache.m7g.large (6.38 GiB) | $0.1312 / hr | same | |
| ElastiCache Serverless Valkey: data storage | $0.054 / GB-hour | same | 1.5 GB average ≈ $59/month before ECPUs |
| ElastiCache Serverless Valkey: ECPU | $0.0015 / million ECPUs | same | |
| Application Load Balancer, hourly | $0.0239 / hr | AWSELB ap-south-1 price file | |
| ALB LCU | $0.008 / LCU-hr | same | |
| NAT Gateway, hourly | $0.056 / hr | AmazonEC2 ap-south-1 price file | One per AZ if you want AZ redundancy |
| NAT Gateway, data processed | $0.056 / GB | same | A common hidden cost: image pulls and outbound API calls from private subnets |
| Public IPv4 address (in-use or idle) | $0.005 / hr | AmazonVPC ap-south-1 price file | ALB (1 per AZ) + NAT EIP |
| S3 Standard, first 50 TB | $0.025 / GB-month | AmazonS3 ap-south-1 price file | |
| S3 PUT/COPY/POST/LIST | $0.005 / 1,000 | same | |
| S3 GET | $0.0004 / 1,000 ($0.004 / 10k) | same | |
| CloudFront data transfer out to **India**, first 10 TB | $0.109 / GB | AmazonCloudFront price file; https://aws.amazon.com/cloudfront/pricing/pay-as-you-go/ | Next 40 TB: $0.085/GB |
| CloudFront HTTPS requests (India) | $0.012 / 10,000 | same | |
| CloudFront **Always Free tier** | 1 TB DTO + 10M HTTP(S) requests + 2M CloudFront Function invocations / month | https://aws.amazon.com/cloudfront/pricing/pay-as-you-go/ | Covers the 500 GB/month assumption |
| CloudFront flat-rate plans | Free $0 (100 GB, 1M req); **Pro $15/mo** (50 TB, 10M req, WAF, 50 GB S3 credit); Business $200/mo | https://aws.amazon.com/cloudfront/pricing/ | No overage charges; per distribution |

### Option A monthly estimate (base case: HA everywhere)

| Line | Arithmetic | USD/month |
|---|---|---|
| Fargate ARM (all 9 tasks always on) | 8.5 vCPU × 0.02383 × 730 = 147.87; 27 GB × 0.00261 × 730 = 51.44 | 199.31 |
| RDS PostgreSQL db.m7g.large **Multi-AZ** + 100 GB gp3 | 0.479 × 730 = 349.67; 100 × 0.262 = 26.20; backups assumed within free allocation | 375.87 |
| ElastiCache Valkey 2 × cache.t4g.medium (primary + replica) | 2 × 0.0648 × 730 | 94.61 |
| ALB | 0.0239 × 730 = 17.45; 1 LCU avg × 0.008 × 730 = 5.84 | 23.29 |
| NAT Gateway (1, single AZ) | 0.056 × 730 = 40.88; 100 GB × 0.056 = 5.60 | 46.48 |
| Public IPv4 (2 for ALB + 1 NAT EIP) | 3 × 0.005 × 730 | 10.95 |
| S3 Standard | 200 × 0.025 = 5.00; 200k PUT = 1.00; 2M GET = 0.80 | 6.80 |
| CloudFront (500 GB to India) | within the 1 TB / 10M-request Always Free tier | 0.00 |
| Sentry Team (monthly billing) | | 29.00 |
| Grafana Cloud Free | | 0.00 |
| **Option A total** | | **≈ $786 / month ≈ ₹72,892 / month** (786.30 × 92.7024) |

**Option A lean variant: $559.76 ≈ ₹51,891 / month.** It changes three lines from the base case:
- Celery workers run 50% of the time: −$50.03, so Fargate becomes $149.27.
- RDS uses db.t4g.large Multi-AZ: 0.334 × 730 + 26.20 = $270.02. Add T4g CPU-credit charges if it bursts.
- Valkey is a single cache.t4g.small: $23.94.

Other RDS configurations (instance + 100 GB storage):

| Configuration | USD/month |
|---|---|
| t4g.large Single-AZ | 135.01 |
| t4g.large Multi-AZ | 270.02 |
| m7g.large Single-AZ | 188.30 |
| m7g.large Multi-AZ | 375.87 |

If you run Fargate on **x86** instead of ARM, compute rises from $199.31 to $355.83 (+$156.52).

Not included in Option A:
- CloudWatch Logs and metrics
- ECR image storage
- Route 53
- Secrets Manager / SSM
- AWS WAF
- A second NAT for AZ redundancy: +$40.88
- Internet egress served directly from the ALB, if the API is not fronted by CloudFront

---

## Option B: low-cost VPS / managed

### B1. DigitalOcean, Bangalore (BLR1)

| Item | Unit price | Source URL | Notes |
|---|---|---|---|
| Basic droplet 4 vCPU / 8 GiB (shared CPU) | $48/mo ($0.07143/hr) | https://www.digitalocean.com/pricing/droplets | 5,000 GiB transfer included. Per-second billing since 1 Jan 2026. |
| Basic droplet 8 vCPU / 16 GiB | $96/mo | same | 6,000 GiB transfer |
| **CPU-Optimized** 4 vCPU / 8 GiB (dedicated) | $84/mo ($0.125/hr) | same | |
| **CPU-Optimized** 8 vCPU / 16 GiB | $168/mo | same | |
| General Purpose 4 vCPU / 8 GiB | Does not exist. GP plans are 4 GiB per vCPU: 2 vCPU/8 GiB $63, 4 vCPU/16 GiB $126 | same | 4 vCPU/16 GiB matches the Celery sizing exactly |
| Droplet availability in BLR1 | ✓ | https://docs.digitalocean.com/platform/regional-availability/ | |
| **Managed PostgreSQL: important plan change** | Since **30 Nov 2026**, new Standard Edition clusters are limited to ≤4 GiB RAM and **cannot add standby (HA) nodes** | https://docs.digitalocean.com/release-notes/upcoming/dbaas-plan-changes/ | HA or 8 GB therefore requires **Advanced Edition** |
| Managed PostgreSQL **Advanced** GP 2 vCPU / 8 GiB | $130/mo per node (primary); **standby node billed at the same $130** | https://www.digitalocean.com/pricing/managed-databases (plan data `a-g-2-8-50-dd`); https://docs.digitalocean.com/products/databases/postgresql/details/pricing/ | Includes 50 GiB disk |
| Advanced Edition extra storage | $0.115 / GiB-month per node | same | Standard Edition extra storage is $0.215/GiB |
| Standard Edition (for reference) | 2 vCPU / 4 GiB $60.90; 1 GiB $15.15 | same | Single node only for new clusters |
| PITR / backups | Daily backups + WAL; PITR within the last **7 days**, included | https://docs.digitalocean.com/products/databases/postgresql/details/features/ | |
| **pgvector on DO PG** | `vector` extension available on PG 14–18 (Standard) and pre-installed on PG 16–18 (Advanced); pgvectorscale also available | https://docs.digitalocean.com/products/databases/postgresql/details/supported-extensions/ | **pgvector version number not published on that page** |
| Managed PG in BLR1 | ✓ Shared, General Purpose and Storage-Optimized | regional-availability page | |
| Managed Valkey 1 GiB / 2 GiB | $15 / $30 per month; standby node same price | managed-databases pricing page | ✓ BLR1 |
| Spaces Standard Storage | $5/mo, includes 250 GiB storage + 1,024 GiB outbound transfer; extra storage $0.02/GiB; extra transfer $0.01/GiB | https://docs.digitalocean.com/products/spaces/details/pricing/ | **Built-in CDN at no extra cost** (CDN traffic counts toward the allowance). ✓ BLR1. Spaces→Droplet traffic within BLR1 is free. |
| Regional HTTP Load Balancer | $12/mo per node | https://docs.digitalocean.com/products/networking/load-balancers/details/pricing/ | Global LB $15/mo. ✓ BLR1. |
| Droplet backups | 20% (weekly) / 30% (daily) of droplet price | droplets pricing page | Not used for stateless app droplets |

### B2. Hetzner Cloud

| Item | Unit price | Source URL | Notes |
|---|---|---|---|
| Region | **No India region.** **Singapore (SIN)** exists (since 2024), plus DE, FI and US | https://www.hetzner.com/cloud | |
| CPX32 (4 vCPU / 8 GB, shared) | **SIN: $57.99/mo** (€30.49 in EU) | https://www.hetzner.com/_resources/app/data/bench/cloud_data.json (Hetzner's own price data, modified 7 Dec 2026); specs from https://www.hetzner.com/cloud/regular-performance/ | Singapore is about 2× EU pricing |
| CPX42 (8 vCPU / 16 GB) | SIN: $109.99/mo | same | |
| CCX13 (2 dedicated vCPU / 8 GB) | SIN: $63.49/mo | same + https://www.hetzner.com/cloud/general-purpose/ | |
| CCX23 (4 dedicated vCPU / 16 GB) | SIN: $127.99/mo | same | |
| CCX33 (8 dedicated vCPU / 32 GB) | SIN: $205.99/mo | same | |
| SIN included traffic | 0.5–5 TB per server by size; overage **$8.49/TB** (EU: 20 TB included, ~$1.20/TB) | same | |
| Primary IPv4 | $0.60/mo | same | |
| Managed PostgreSQL / managed Redis | **Not offered.** You self-manage PG, backups, PITR and HA | | |

### B3. E2E Networks (India)

| Item | Unit price | Source URL | Notes |
|---|---|---|---|
| C3.8GB (4 vCPU / 8 GB, 100 GB NVMe) | ₹3,422/mo ($35.64) | https://www.e2enetworks.com/pricing | Excl. taxes |
| C3.16GB (8 vCPU / 16 GB, 150 GB NVMe) | ₹6,733/mo ($70.13) | same | |
| CDN committed 250 GB | ₹750/mo; overage ₹3/GB | same | |
| DBaaS (PostgreSQL), Object Storage (EOS), Load Balancer | **Prices did not render on the page.** See "Not verified" | same | |

### Object-storage alternatives

| Item | Unit price | Source URL | Notes |
|---|---|---|---|
| Cloudflare R2 Standard storage | **$0.015/GB-mo today → $0.0185/GB-mo** for new subscriptions from 1 Jan 2027 (existing ones move on 15 Mar 2027) | https://developers.cloudflare.com/r2/pricing/ | **Zero egress.** Free tier: 10 GB-mo, 1M Class A ops, 10M Class B ops. |
| R2 Class A / Class B operations | $4.50 / M; $0.36 / M | same | |
| Backblaze B2 | **$6.95 / TB-month** (≈ $0.00695/GB) | https://www.backblaze.com/cloud-storage/pricing | Free egress up to 3× average monthly storage. 200 GB → 600 GB free, which covers 500 GB. B2 Overdrive is $15/TB. |
| 200 GB on R2 | (200 − 10) × 0.0185 = $3.52 (2027 rate); $2.85 at the current rate | | |
| 200 GB on B2 | 0.2 TB × 6.95 = $1.39 | | |

### Option B monthly estimate: DigitalOcean BLR1 (base case: dedicated CPU + HA DB)

| Line | Arithmetic | USD/month |
|---|---|---|
| App droplets: 2 × CPU-Optimized 4 vCPU / 8 GiB | 2 × 84. Runs web, API, exam-API and ClamAV in Docker (4.5 vCPU / 11 GB needed; 8 vCPU / 16 GiB available) | 168.00 |
| Worker droplet: 1 × CPU-Optimized 8 vCPU / 16 GiB | Celery | 168.00 |
| Managed PG **Advanced** 2 vCPU / 8 GiB + 1 standby, 100 GiB | 2 nodes × (130 + 50 extra GiB × 0.115) | 271.50 |
| Managed Valkey 2 GiB + standby | 2 × 30 | 60.00 |
| Spaces + built-in CDN | $5 base (250 GiB + 1 TiB egress included) | 5.00 |
| Regional HTTP LB (1 node) | | 12.00 |
| Bandwidth overage | within pooled droplet allowance (≥ 15,000 GiB) | 0.00 |
| Sentry Team | | 29.00 |
| Grafana Cloud Free | | 0.00 |
| **Option B total** | | **≈ $713.50 / month ≈ ₹66,143 / month** (713.50 × 92.7024) |

**Option B lean variant: $539.50 ≈ ₹50,013 / month.** It changes three lines from the base case:
- App droplets: 2 × Basic 4/8 = $96.
- Worker: 1 × Basic 8/16 = $96. Shared CPU is acceptable for bursty Celery.
- Valkey: single node, $30.

Using Advanced Edition "Basic shared-CPU" 8 GiB DB plans (available since 15 Oct 2026) could lower this further, but that price is not verified.

**Hetzner SIN variant (self-managed DB): $388.46 ≈ ₹36,012 / month.**

| Line | Arithmetic | USD/month |
|---|---|---|
| App servers: 2 × CPX32 | 2 × 57.99 | 115.98 |
| Worker: CPX42 | | 109.99 |
| Self-managed PG primary + replica: 2 × CCX13 | 2 × 63.49 | 126.98 |
| Primary IPv4 | 5 × 0.60 | 3.00 |
| R2 storage | 190 × 0.0185 | 3.52 |
| Sentry Team | | 29.00 |
| Hetzner Load Balancer | not verified, not included | n/a |

This variant has no managed backups, PITR or failover. Latency from Singapore to India users is not measured here.

---

## Monitoring

| Item | Unit price | Source URL | Notes |
|---|---|---|---|
| Sentry Developer | $0 | https://sentry.io/pricing/ | 1 user, 5K errors / 5M spans per month |
| **Sentry Team** | **$29/mo billed monthly; $26/mo billed annually** | same | Unlimited users, 50K errors, 5M spans; $5 Seer credit; extra errors from $0.0003625 each |
| Sentry Business | $89/mo | same | |
| **Grafana Cloud Free** | $0 | https://grafana.com/pricing/ | **10k active metric series**, **50 GB logs**, **50 GB traces** per month, **14-day retention**, all Cloud services with usage limits, community support |
| Grafana Cloud Pro | $19/mo platform fee + usage | same | Metrics $6.50 / 1k series above 10k; 13-month metric retention |

---

## Summary

| Option | Base (HA) | Lean |
|---|---|---|
| A: AWS Mumbai (Fargate ARM, RDS Multi-AZ, ElastiCache) | **$786.30 ≈ ₹72,892** | $559.76 ≈ ₹51,891 |
| B: DigitalOcean BLR1 (droplets, DO PG Advanced HA, DO Valkey, Spaces) | **$713.50 ≈ ₹66,143** | $539.50 ≈ ₹50,013 |
| B-alt: Hetzner Singapore (self-managed PG) | $388.46 ≈ ₹36,012 (+ LB) | |

All figures exclude 18% GST. Add about 18% if invoiced in India with GST (A base ≈ ₹86,013; B base ≈ ₹78,049).

**Biggest cost drivers:**
1. Managed PostgreSQL with HA: AWS $376 (48% of A); DO $271.50 (38% of B). On AWS, Multi-AZ doubles both the instance and the storage price.
2. Compute: Fargate ARM $199 (x86 would be $356); DO droplets $336 base.
3. Cache HA: AWS $94.61; DO $60.
4. AWS NAT Gateway + public IPv4: ≈ $57/month of mostly fixed "plumbing" cost.
5. CDN and object storage are minor at this scale. CloudFront's 1 TB free tier and DO Spaces' 1 TiB included egress both cover 500 GB.

---

## Not verified (no guesses used in totals unless stated as an assumption)

- **RDS free backup allocation** (normally backup storage up to 100% of provisioned storage is free): the price file only gives the $0.095/GB overage rate. The estimate assumes backups + 7-day PITR stay within the free allocation.
- **Which RDS T4g CPU-credit rate applies** to PostgreSQL ($0.075 vs $0.09 per vCPU-hr): both appear in the price file.
- **Fargate 20 GB free ephemeral storage**, **S3→CloudFront origin transfer being free** under pay-as-you-go, and **EC2/ALB internet data-transfer-out rate** for ap-south-1: not checked in this session.
- **ALB LCU consumption** (1 LCU average assumed) and **NAT data volume** (100 GB/month assumed) are workload assumptions, not prices.
- **pgvector version on DigitalOcean Managed PG**: the extension is listed, but the version is not published.
- **DO Advanced Edition "Basic shared-CPU" 8 GiB plan prices**: they exist since 15 Oct 2026 but were not in the page data.
- **DO droplet prices being identical in BLR1**: DO shows one global price list; no BLR1-specific surcharge was found, but this was not explicitly confirmed.
- **Hetzner Load Balancer and Object Storage prices / Singapore availability**: not fetched.
- **E2E Networks DBaaS (PostgreSQL), object storage (EOS) and load balancer prices**: page tables did not render.
- **Backblaze B2 free first 10 GB** and per-transaction fees: not checked.
- **Grafana Cloud Free user/seat limit**: not shown in the fetched content.
- **Latency** from Hetzner Singapore to Indian users: not measured.
