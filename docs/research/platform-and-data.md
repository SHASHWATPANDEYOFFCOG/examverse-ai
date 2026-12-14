# Research: frontend, PWA, security and exam data sources

Next.js 16 is the current major, iOS still lacks background sync and guarantees no long-term offline storage, OWASP ASVS 5.0 is the current security baseline, and GATE is the best-documented starting dataset because its organising institute publishes papers and keys for 2007 to 2026.

## Frontend framework

Next.js 16 shipped on 21 October 2025 with Turbopack as the default bundler; 16.5.0 was the latest release on 4 December 2026, and Next.js now runs scheduled monthly security releases. The original spec's "Next.js 15+" should become "latest 16.x". ([Next.js blog](https://nextjs.org/blog), [Next.js 16](https://nextjs.org/blog/next-16), [Versio release data](https://www.versio.io/en/product-release-end-of-life-eol-vercel-nextjs.html))

## PWA support on iOS vs Android

| Capability | Android Chrome | iOS Safari |
| --- | --- | --- |
| Service worker, Cache API, IndexedDB | Yes | Yes |
| Install prompt event | Yes | No (manual Add to Home Screen) |
| Background Sync / Periodic Sync | Yes | No |
| Background Fetch | Yes | No |
| Web Push | Yes | Only for home-screen apps, iOS 16.4+ |
| Storage persistence | Persistent storage can be granted | Script-writable storage may be cleared after about 7 days without use |

Design consequence: sync on app open, focus and reconnect; the server is the source of truth; offline packs can be re-downloaded; explain install steps on iOS. ([firt.dev iOS PWA notes](https://firt.dev/notes/pwa-ios/), [Apple developer forum](https://developer.apple.com/forums/thread/694805), [WebKit bug 232302](https://bugs.webkit.org/show_bug.cgi?id=232302))

## Security and accessibility baselines

- **OWASP ASVS 5.0.0**, released 30 May 2025: about 350 requirements in 17 chapters (V1 Encoding and Sanitization to V17 WebRTC), three cumulative levels, with new standalone chapters for self-contained tokens and OAuth/OIDC. Cite requirements with the version prefix, e.g. `v5.0.0-6.2.1`. Target Level 2. ([OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/), [ASVS on GitHub](https://github.com/OWASP/ASVS), [arc42 summary](https://quality.arc42.org/standards/owasp-asvs))
- **WCAG 2.2 AA** remains the accessibility target named in the specs.

## Exam data sources (starting points)

| Exam | Official source | What is published | Notes |
| --- | --- | --- | --- |
| GATE (all papers incl. CSE) | Organising IIT's site; GATE 2027 is run by IIT Madras | Bulk download of question papers 2007–2026; year-wise papers with answer keys 2021–2026 | Best MVP dataset. Rights still need confirmation from the organising institute |
| JEE Main | NTA, jeemain.nta.nic.in | Question papers with recorded responses and provisional/final answer keys, inside the candidate login | Not a public bulk download; rights unclear; treat as RIGHTS\_UNKNOWN until permission is obtained |
| CTET | ctet.nic.in (CBSE) | Site policy requires CBSE permission to reproduce | Ask CBSE |

Sources: [GATE 2027 downloads (IIT Madras)](https://gate2027.iitm.ac.in/download), [JEE Main 2026 answer key coverage](https://www.businesstoday.in/india/story/jee-main-2026-provisional-answer-key-out-objection-window-open-result-expected-on-feb-12-details-here-514596-2026-02-04), [CTET copyright policy](https://ctet.nic.in/copyright-policy/).

**Data plan for the MVP**

1. Download GATE CSE papers and keys only from the organising institute's site; store originals with checksum, URL and download date.
2. Write to the organising institute asking for permission to display papers and keys commercially; record the reply as the permission document.
3. Until permission arrives, process privately and build the coverage dashboard, extraction pipeline and analytics on that data internally, without publishing question text.
4. Mark years where a paper had several sets or sessions (e.g. GATE CSE 2021 had two sets) as separate papers so coverage stays exact.
5. Never use third-party coaching-site copies of papers as sources; they add their own copyright and errors.
