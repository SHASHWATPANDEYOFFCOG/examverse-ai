# ExamVerse AI — Disaster recovery

Status: Milestone 0 draft · 14 December 2026 · Spec J3, J4 · targets in `RELIABILITY_PLAN.md` §2 (RPO ≤ 5 min,
RTO ≤ 1 h, proposed). **No restore has been tested yet**; the first restore drill (R1) is an M8 exit criterion.

## 1. What is backed up

| Data | Method | Retention | Encryption |
| --- | --- | --- | --- |
| PostgreSQL | Managed continuous WAL archiving + daily snapshot (PITR) | Provider PITR window: 7 days (DigitalOcean) or 14 days (RDS, configurable to 35) | Provider-managed at rest |
| PostgreSQL logical dump | Weekly `pg_dump` of schema + data to a separate account/bucket | 8 weeks | Server-side encryption, separate keys |
| Object storage (originals, assets) | Bucket versioning + daily replication of `originals/` and `assets/` | 30 days of versions | Provider SSE |
| Config | Git | — | — |
| Secrets | Provider secrets manager; break-glass copy held by the owner offline | — | — |
| Audit log | In PostgreSQL plus daily export of hash-chain heads to separate storage | 1 year minimum [counsel] | SSE |

Valkey is not backed up (cache/broker only).

## 2. Scenarios and runbooks

| Scenario | Response |
| --- | --- |
| Accidental data change/deletion | PITR restore into a **new** instance at a timestamp before the event; extract and repair affected rows; never overwrite production blindly |
| Primary database failure | HA option: managed failover. Lean option: restore latest PITR to new instance, repoint connection strings, run smoke tests |
| Region outage | Restore latest snapshot/dump into another region from replicated backups; DNS switch; expect RTO beyond 1 h (documented exception) |
| Object storage loss/corruption | Restore object versions; re-derive derived assets from originals |
| Compromised credentials | Rotate secrets, revoke sessions (all refresh families), restore from pre-compromise point if data was altered; follow `INCIDENT_RESPONSE.md` |
| Ransomware/malicious deletion of backups | Logical dumps in a separate account with deletion protection/object lock where available |

## 3. Restore drill R1 (procedure)

1. Pick a timestamp T; record row counts and checksums of key tables at T from monitoring.
2. Start a PITR restore to a new instance; start the timer.
3. Run migrations check (`alembic current` equals expected), consistency checks (FK, audit chain verification),
   row counts.
4. Point a staging app at it; run smoke tests (login, view question, start + submit mock).
5. Stop the timer; record RTO, data recency (RPO) and any manual steps in `LOAD_TEST_RESULTS.md` (drill section).
