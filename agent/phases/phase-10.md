# Phase 10: Participant experience (match design/*.dc.html)
## P10.1 Landing
`/` public: hero, happening-soon cards from published events, how it works. Signed-in users go to their dashboard.
**Verify:** anonymous 200; only published events; empty state.
## P10.2 Discovery and event page
Poster cards, filters, category colors; event hero with banner, round timeline, sticky register action with reason when unavailable.
**Verify:** with and without poster; all availability states.
## P10.3 Guided registration
Stepper for solo and team, inline errors, success screen with next step.
**Verify:** keyboard-only completion; errors keep typed values.
## P10.4 Dashboard
"Your next step" hero computed from real data (invite, upload due, attendance, results), stats, recommendations, registrations and teams. Points and rank stay hidden until the achievements rule exists.
**Verify:** one test per next-step state and its priority order.
## P10.5 Demo content
Seed command creates varied events with local sample posters (DEBUG only).
## Gate
verify.py --phase 10, ui_check, owner compares screenshots with design/.
