# ExamVerse AI — Incident response

Status: Milestone 0 draft · 14 December 2026 · Spec J2, J4 · breach procedure details in `PRIVACY_AND_DPDP.md`
Roles are placeholders until the owner names people.

## 1. Severity

| Sev | Examples | Response |
| --- | --- | --- |
| SEV1 | Lost acknowledged answers; personal-data breach; RIGHTS_UNKNOWN content public; live mocks failing; secret leaked | Immediate, all hands; owner informed at once |
| SEV2 | SLO burn > 10%/day; ingestion down; AI spend alert at 100% | Within 1 hour |
| SEV3 | Degraded non-critical feature | Next working day |

## 2. Roles

Incident lead (coordinates, decides), communications (users, owner, authorities), scribe (timeline). One person may
hold several roles in a small team.

## 3. Steps

1. **Detect and declare.** Alert or report → open an incident record (time, reporter, symptoms).
2. **Contain.** Feature flag off, scale/rollback, block traffic, revoke sessions/keys, or set content to
   `TAKEDOWN_PENDING` (rights incidents hide content immediately).
3. **Preserve evidence.** Snapshot logs, audit log heads, affected records before changes.
4. **Eradicate and recover.** Fix, restore (`DISASTER_RECOVERY.md`), verify with tests.
5. **Notify.** Personal-data breach: follow `PRIVACY_AND_DPDP.md` breach procedure (Data Protection Board and affected
   users within the DPDP Rules timelines [counsel]; CERT-In reporting within 6 hours for reportable cyber incidents
   [counsel to confirm applicability]). Copyright incident: complainant and rights holder per `CONTENT_RIGHTS_POLICY.md`.
6. **Postmortem.** Blameless, within 5 working days: timeline, impact, root cause, what went well, action items with
   owners; stored in `docs/postmortems/`.

## 4. Specific playbooks

| Incident | First actions |
| --- | --- |
| Secret leaked | Rotate at the provider immediately; purge from history only with owner approval; scan logs for use |
| AI provider misuse / spend spike | Disable provider flag; check budgets and usage logs; rotate key |
| Public exposure of non-cleared content | Set affected questions to `publication_status = WITHDRAWN` (if the source was `*_VERIFIED`, also move it to `TAKEDOWN_PENDING`), purge CDN, run rights matrix tests, find the path that leaked and add a test |
| Mock outage during a scheduled exam | Extend deadlines for affected attempts (audited admin action), communicate, never fabricate scores |
| Suspected account takeover | Revoke all sessions for the user, force password reset, review audit log |
