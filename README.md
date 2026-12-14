# Nomaan Munshi — portfolio

Static portfolio published at https://nomaanmunshi.github.io/ through GitHub Pages from the repository root on `main`.

## Source

- `index.html`: all content, seven project records, evidence links, document links and accessible native disclosure panels.
- `portfolio.css`: cream/green palette, typography, responsive layouts, glass navigation, project carousel, stacked education cards and tool deck.
- `portfolio.js`: theme preference, mobile menu, carousel controls, project filters/search, optional public GitHub activity, finite recovery illustration and email draft composition.
- `assets/`: existing portrait, signature, CV, original documents and evidence archive, plus lightweight previews of the three original PDFs, supplied university marks and an optimized MP4 of the user’s Polimi campus clip.

No package installation or build is needed. The page content and source links remain available if JavaScript fails. Fonts use local fallbacks when Google Fonts is unavailable. Motion respects reduced-motion preferences. Scrolling is native; there are no animation dependencies, autoplay carousels or continuously running animation loops.

## Reference adaptation

The redesign adapts the supplied Sheryians course page's centred two-line hero, paired calls to action, wide story carousel, expandable focus panels, stacked chapters, tool-card deck, project gallery, evidence/document display, contact panel and FAQs to a software engineering portfolio. It retains the existing light cream/green and dark green colour values. It includes no opening planet/moon effect, course pricing, invented testimonials, invented employers or course-specific claims.

## Evidence boundaries

| Project       | Evidence boundary                                                                                                                                                                              |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| TestScope     | One small mutation fixture. Retains the 57.31ms full suite versus 155.88ms selection plus execution result. Distinguishes 34 source test definitions from the older 33 backend/17 browser log. |
| AxialTrace    | 31 GoogleTest cases plus four CTest integrations. Fault and normal-motion sweeps validate the software model, not physical hardware.                                                           |
| VoltCache     | Tail latency is a short shared-host loopback sample; O(n) expiry/capacity sweeps remain disclosed. Browser demo uses JavaScript simulation.                                                    |
| Ordanis       | Draft PostgreSQL/gRPC workflow prototype. Lease-expiry validation and inspected engine CI remain unresolved. The recovery animation is an illustration, not backend validation.                |
| Synapse HEA   | Educational application, previewed with demo data.                                                                                                                                             |
| The Air Check | Student digital-twin prototype with simulated sensor values and thresholds.                                                                                                                    |
| Methodra      | Portfolio Android build; method recommendations are deterministic rules.                                                                                                                       |

CommitProof is explicitly marked as a planned project. Do not remove project limitations without new implementation and passing evidence. Portfolio edits do not fix backend issues.

The architecture sketches are original explanatory SVG illustrations, not screenshots or empirical charts. The AxialTrace signal illustration is explicitly labelled as illustrative rather than run data.

## Contact

The contact form builds a `mailto:` draft locally. It does not collect data, submit to a backend or send an email. Visitors review and send the draft in their own email app. Direct email, GitHub and LinkedIn links remain available.

## Local review

Serve the repository root with a static HTTP server, for example:

```sh
python3 -m http.server 8000
```

Open http://localhost:8000/. Check desktop/mobile navigation, keyboard carousel controls, language/search combinations, empty results, disclosures, document links and the finite recovery illustration. Review dark mode and reduced-motion behaviour as well.

The journey cards use the supplied Università di Trento, ECIU and Opera Universitaria images. The Polimi card includes the supplied silent campus clip transcoded to H.264 MP4 at 540px width, with a still poster, inline controls and no automatic playback. The clip loads only on demand. The full MOV is not shipped to visitors.

## Interaction update — 14 December 2026

The header hides on downward scrolling past the first 100px and reappears when scrolling up. It stays available while the mobile menu is open or a navigation control has keyboard focus. Desktop focus panels open on pointer hover; touch and keyboard disclosure controls remain native. Card spotlights follow a fine pointer using requestAnimationFrame only while it moves. Coursework cards enter with a short stagger and respond to hover with a small lift and row emphasis. Motion effects are disabled for reduced-motion preferences.

The focus-panel opening uses a 100ms hover-intent delay, 780ms eased width expansion, a cross-fade between the vertical and horizontal heading, and staggered copy entry. Desktop panel height stays stable while the panel expands; mobile panels retain their natural height and tap controls.

The header and footer use the supplied three-dimensional NM mark, prepared on transparency. Its light-mode treatment uses a deeper green for contrast; dark mode retains the brighter original shading. The browser-tab favicon switches at the same time as the site theme. Self-contained SVG favicon assets embed the logo for reliable loading without external SVG resource dependencies.

The hero label above the headline has been removed. The gradient headline span reserves explicit bottom space so descending letters such as g remain fully painted.
