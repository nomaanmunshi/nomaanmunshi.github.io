# Nomaan Munshi — portfolio

Static portfolio published at https://nomaanmunshi.github.io/ through GitHub Pages from the repository root on main.

## Source

- index.html is the authoritative source for the hero, four project cards, skills, education, background and contact details.
- styles.css contains all layout, typography, colour, focus and responsive rules.
- No JavaScript, external fonts, animation libraries, package installation or build step is required.
- Keep assets/Nomaan_Munshi_CV.pdf and assets/nomaan-profile.jpg; the HTML links to these existing assets.

The header provides direct Projects, GitHub profile, CV, LinkedIn and Email links at all breakpoints. It remains sticky when scrolling. Interactive links have minimum 44px dimensions. The stylesheet version in index.html prevents an earlier cached stylesheet from being reused after this refactor.

## Selected work

| Order | Project | Evidence boundary |
| --- | --- | --- |
| 1 | TestScope | One small mutation fixture. Retains the 57.31ms full-suite versus 155.88ms selection-plus-execution result and distinguishes 34 source test definitions from the older 33-backend/17-browser log. |
| 2 | AxialTrace | 31 GoogleTest cases plus four conditional CTest integrations. Fault and normal-motion sweeps validate the software model, not physical hardware. |
| 3 | VoltCache | Single event-loop ownership, bounded queues, monotonic expiry and SQLite fallback. Reported tail latency is a short shared-host loopback sample; O(n) expiry/capacity sweeps remain disclosed. |
| 4 | Ordanis | PostgreSQL/gRPC workflow prototype. The visible draft marker records unresolved lease-expiry validation and failed inspected engine CI. |

Do not remove the Ordanis draft marker until its lease checks and backend CI have passing evidence. Portfolio edits do not fix those backend issues.

## Updating evidence

Keep quantitative claims tied to reproducible repository evidence. Test definitions are not passing-test results. Date recorded runs and retain workload, environment and known limits. The current text records the inspection on 12 December 2026.

## Local review

Serve the repository root using a static HTTP server, for example:

```sh
python3 -m http.server 8000
```

Open http://localhost:8000/ and inspect both desktop and mobile layouts.

The refactor was checked in Chromium iframe viewports of 1440x900 and 390x844. Hero heights were 336px/372px; the first project began at 514px/586px. All 31 links met 44x44px, no out-of-bounds content was found, and anchor targets cleared the sticky header by 23px. These are layout checks, not field Core Web Vitals measurements or full accessibility certification.

