# Research: legal and compliance

The biggest legal risks are rights in exam papers, children's data under the DPDP Act, and AI provider terms that restrict use by minors. This is research to brief a lawyer, not legal advice; get Indian counsel to review before commercial launch.

## Copyright in exam question papers

- **Question papers can be copyright works.** Indian courts have treated exam papers as literary works. In one line of cases the copyright vests in the paper-setter (the author) unless the exam body proves it commissioned or employed them; in another, a government-owned body was held to own the papers. Ownership therefore depends on the authority and its contracts. ([Indian Kanoon: CBSE paper case](https://future.indiankanoon.org/doc/235392/), [Indian Kanoon: board papers case](https://future.indiankanoon.org/doc/134584))
- **Section 52 exceptions are narrow.** Section 52 of the Copyright Act 1957 lists acts that are not infringement, including fair dealing for private use and research, and reproduction by a teacher or pupil in the course of instruction or as part of an exam question or answer. These cover teaching and personal study, not a commercial platform republishing whole papers. ([copyright.gov.in, Section 52](https://www.copyright.gov.in/Exceptions.aspx), [Chapter XI text](https://copyright.gov.in/Copyright_Act_1957/chapter_xi.html))
- **Prep-book cases cut both ways.** Courts have rejected guide-book publishers' fair-dealing defences in some cases and accepted public-interest arguments in others, which is why each source needs its own rights decision. ([iPleaders summary](https://blog.ipleaders.in/copy-protection-reference-books-guides/))
- **Government website copyright policies vary.** Many Indian government sites allow free reproduction if the material is reproduced accurately and the source acknowledged; others require permission by email first, and some (e.g. CTET's site) require CBSE's permission. Third-party material on those sites is always excluded. Record the exact policy text, URL and date for each source. ([PIB policy](https://pib.gov.in/Content/102_2_Copyright-Policy.aspx), [NITI Aayog policy](https://www.niti.gov.in/copyright-policy), [CTET policy](https://ctet.nic.in/copyright-policy/))

**Product consequence:** every source gets a rights record; unknown rights means private processing only; legal sign-off before relying on any site policy as permission.

## AI training and generated questions

On 8 December 2025 a DPIIT committee published Part 1 of a working paper on generative AI and copyright. It proposes a hybrid model: a mandatory blanket licence for AI developers to train on lawfully accessed works, with statutory royalties to creators. It is a proposal open for consultation, not law. ExamVerse does not train models, but generated questions must still be original and checked for similarity against protected sources. ([LiveLaw](https://www.livelaw.in/amp/ipr/centre-mandatory-license-for-ai-training-ai-training-copyrighted-works-royalties-for-creators-513425), [Mondaq / Ikigai Law](https://www.mondaq.com/india/copyright/1718746/exploring-the-dpiits-working-paper-on-generative-ai-and-copyright))

## Children's data: DPDP Act 2023 and DPDP Rules 2025

- The Rules were notified on 14 November 2025 and phase in over roughly 18 months; some provisions (Data Protection Board) took effect immediately. ([PIB explainer](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf), [Mondaq summary](https://webiis10.mondaq.com/india/data-protection/1706722/legal-update-digital-personal-data-protection-rules-2025))
- A child is anyone under 18. Processing a child's data needs verifiable consent from a parent or guardian (Rule 10), checked against identity or age details. Tracking, behavioural monitoring and targeted ads for children are restricted. ([BDO India](https://www.bdo.in/en-gb/news/2025/digital-personal-data-protection-rules-2025-%E2%80%94-check-provisions,-implementation-plan,-penalties), [Storyboard18](https://www.storyboard18.com/amp/digital/breaking-govt-notifies-final-dpdp-rules-sets-staggered-rollout-with-key-obligations-for-data-fiduciaries-84201.htm))
- Some fiduciaries, such as educational institutions, are exempt from parts of the children's rules for specific purposes. Whether a commercial prep platform qualifies is a question for counsel. ([Lakshmikumaran & Sridharan](https://www.lkslaw.com/insights/articles/article-1))
- Other duties: standalone notices, consent records, a displayed contact for data-protection queries, breach reporting to users and the Board.

**Product consequence:** DOB at sign-up, guardian consent flow, consent and request tables, no behavioural ads or tracking for under-18s, retention schedules.

## AI-generated content labelling (IT Rules)

MeitY notified amendments to the IT Intermediary Rules on 10 February 2026, in force from 20 February 2026. They define "synthetically generated information" (audio, visual or audio-visual content made or altered to appear real) and require prominent labels and provenance metadata, with faster takedown timelines. ([Business Today](https://www.businesstoday.in/technology/story/govt-tightens-rules-on-ai-generated-content-mandates-labels-and-faster-takedowns-515505-2026-02-10), [Bar & Bench](https://www.barandbench.com/news/law-policy/centre-amends-it-rules-to-regulate-ai-generated-content-takedown-timelines-reduced))

**Product consequence:** AI-generated text, diagrams and images are always labelled; grievance and takedown processes exist.

## AI provider terms that affect minors

| Provider | What the terms say | Product consequence |
| --- | --- | --- |
| Google Gemini API | Users must be 18+, and the API may not be used in a site or app directed at, or likely to be accessed by, people under 18 (terms effective 23 March 2026) | Gemini adapter built but disabled in production pending legal review |
| OpenAI API | Under-18 guidance asks for extra safeguards when serving minors and requires zero data retention before processing personal data of children below the age of digital consent | Request ZDR; never send student personal data; age-appropriate content safeguards |

Sources: [Gemini API additional terms](https://ai.google.dev/gemini-api/terms), [OpenAI under-18 API guidance](https://developers.openai.com/api/docs/guides/safety-checks/under-18-api-guidance), [OpenAI services agreement](https://openai.com/policies/services-agreement/).

## Questions for counsel

1. Which exam authorities' papers and answer keys may be displayed commercially, and on what terms?
2. Does a site's general copyright policy count as permission for a commercial product?
3. Does the DPDP educational exemption apply to ExamVerse for any purpose?
4. Can Gemini be used at all, e.g. for admin-only content processing, given its under-18 clause?
5. What retention periods and breach procedures meet the DPDP Rules timeline?
