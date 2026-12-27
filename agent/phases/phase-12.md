# Phase 12: Accessibility, performance and release
## P12.1 WCAG 2.1 AA
No axe violations; labels, one main landmark, heading order, focus visible, contrast, keyboard-only journeys, reduced motion.
## P12.2 Performance
Compressed, sized, lazy-loaded images; landing and dashboard LCP under 2.5s on throttled mobile; no query growth with row count.
## P12.3 Browser journeys
Playwright: create event > all modules > publish > team register > upload > judge > publish results > attendance > reports.
## P12.4 Outstanding release checks
Phase 3 real-storage gate, P7.4 mail capacity, P7.5 load test, P7.6 owner journey, achievements decision.
**Verify (each task):** attach the output or report in progress.md.
## Gate
verify.py --phase 12, ui_check, owner sign-off.
