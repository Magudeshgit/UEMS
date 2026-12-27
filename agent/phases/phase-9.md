# Phase 9: Design system (DESIGN.md)
## P9.1 Local assets
Fonts, Flowbite, Quill, icons into `static/`; fix broken avatar (initials fallback) and blank module icons.
**Verify:** ui_check reports no external requests.
## P9.2 Base layout
`templates/base.html`, role-aware top bar, event tab row, tokens in the Tailwind theme.
**Verify:** every HTML page extends base.html; phone menu works by keyboard.
## P9.3 Components
Build the DESIGN.md includes, plus a DEBUG-only `/styleguide/` showing each state.
**Verify:** owner approves styleguide screenshots.
## Gate
verify.py --phase 9, ui_check, review, owner approval.
