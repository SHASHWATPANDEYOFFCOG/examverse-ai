# ExamVerse AI — Deployment options

Status: Milestone 0 proposal for owner decision · 14 December 2026
Prices: list prices fetched on **14 December 2026** from official provider price files and pricing pages; evidence
and arithmetic in `docs/research/hosting-prices-2026-12-14.md`. **These are estimates**: on-demand pricing, 730 h/month,
excluding 18% GST, converted at ₹92.7024/USD (RBI reference rate, 11 Dec 2026). Nothing is deployed without the
owner's approval.

## 1. Workload assumed (MVP, not measured yet)

Web 2 × 0.5 vCPU/1 GB · API 2 × 1 vCPU/2 GB · exam pool 2 × 0.5 vCPU/1 GB · Celery workers 4 vCPU/16 GB (bursty) ·
ClamAV 0.5 vCPU/3 GB · PostgreSQL ~2 vCPU/8 GB, 100 GB, backups + PITR, HA preferred · Valkey 1–2 GB · object storage
200 GB, ~500 GB/month CDN egress · Sentry Team · Grafana Cloud Free. Load tests in M8 replace these assumptions.

## 2. Option A — managed cloud: AWS Mumbai (ap-south-1)

| Line | Service | USD/month |
| --- | --- | --- |
| Compute (all containers, ARM) | ECS Fargate | 199.31 |
| PostgreSQL 18 + pgvector, HA | RDS db.m7g.large Multi-AZ + 100 GB gp3 | 375.87 |
| Valkey, primary + replica | ElastiCache cache.t4g.medium × 2 | 94.61 |
| Load balancer | ALB | 23.29 |
| NAT gateway + public IPv4 | VPC | 57.43 |
| Object storage | S3 Standard | 6.80 |
| CDN (500 GB to India) | CloudFront (within the 1 TB Always Free tier) | 0.00 |
| Errors | Sentry Team | 29.00 |
| Metrics/logs/traces | Grafana Cloud Free | 0.00 |
| **Total (HA)** | | **≈ $786 ≈ ₹72,892 / month** (≈ ₹86,000 with GST) |
| Lean variant (t4g.large Multi-AZ DB, single small Valkey, workers 50% of the time) | | ≈ $560 ≈ ₹51,891 |

Not included: CloudWatch, ECR, Route 53, Secrets Manager, WAF, second NAT gateway (+$40.88), ALB egress not fronted by CloudFront.

**Pros:** India region (low latency); managed Multi-AZ PostgreSQL with PITR and tested failover; pgvector supported on
RDS PG 17/18; Secrets Manager/KMS; mature IAM; scales well; AWS has the deepest compliance documentation for counsel.
**Cons:** highest cost; many billable parts (NAT, IPs, CloudWatch) that need watching; more infrastructure-as-code work;
RDS pgvector version may lag the 1.0.0 we use locally (design only needs ≥ 0.8).

## 3. Option B — low-cost VPS + managed data: DigitalOcean Bangalore (BLR1)

| Line | Service | USD/month |
| --- | --- | --- |
| App droplets (web, api, exam, ClamAV in Docker) | 2 × CPU-Optimized 4 vCPU/8 GiB | 168.00 |
| Worker droplet | 1 × CPU-Optimized 8 vCPU/16 GiB | 168.00 |
| PostgreSQL 18 + pgvector, HA | Managed PG **Advanced** 2 vCPU/8 GiB + standby, 100 GiB | 271.50 |
| Valkey + standby | Managed Valkey 2 GiB × 2 | 60.00 |
| Object storage + CDN | Spaces (250 GiB + 1 TiB egress included) | 5.00 |
| Load balancer | Regional LB | 12.00 |
| Errors / metrics | Sentry Team / Grafana Cloud Free | 29.00 |
| **Total (HA)** | | **≈ $713.50 ≈ ₹66,143 / month** (≈ ₹78,000 with GST) |
| Lean variant (shared-CPU droplets, single Valkey) | | ≈ $539.50 ≈ ₹50,013 |

Note: since 30 Nov 2026 DigitalOcean's Standard database plans cannot add standby nodes or exceed 4 GiB RAM, so HA
with 8 GiB needs the Advanced edition (priced above). PITR window is 7 days. DO lists pgvector for PG 14–18 but does
not publish the version.

**Pros:** India region; simpler bill; managed PostgreSQL with standby and PITR; included CDN; Docker Compose-style
deployment close to the dev setup; lower cost. **Cons:** we operate the droplets (OS patching, container restarts,
log shipping); fewer managed security services; scaling the exam pool means adding droplets behind the LB manually or
with simple automation; 7-day PITR window (vs configurable on RDS).

**Even cheaper variant considered and not recommended:** Hetzner Singapore with self-managed PostgreSQL ≈ $388/month
(+ load balancer, price not verified). No India region, no managed backups/PITR/failover — conflicts with the RPO/RTO
targets in RELIABILITY_PLAN unless we build and drill that ourselves.

## 4. Recommendation

**Start with Option B (DigitalOcean BLR1, lean variant) for staging and the first production phase**, sized up to the
HA variant before any public launch, because it meets the RPO/RTO targets with managed PostgreSQL + standby and costs
less to operate. Keep everything containerised and S3-API-based so a move to Option A is a configuration change. Move
to Option A when measured load, compliance requirements from counsel, or the need for longer PITR justify the cost.

Owner decision required: Q4 in PROGRESS.

## 5. Pre-production checklist (both options)

- Separate staging and production accounts/projects, data and keys.
- OpenAI production organisation with zero data retention confirmed in writing; Gemini disabled in production.
- Backups + PITR enabled and a **restore drill** passed (RELIABILITY_PLAN).
- Secrets in the provider's secrets store; no secrets in images or CI logs.
- TLS, HSTS, security headers verified by an external scan.
- Rollback rehearsed on staging.
- Legal review of privacy, copyright and provider terms completed.
