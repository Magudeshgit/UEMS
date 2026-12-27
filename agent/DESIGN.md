# Design system (owner-approved; source markup in design/*.dc.html)
The `.dc.html` files are visual references, not Django templates. Ignore their `x-dc` and script wrappers.

## Uniform layout rule (mandatory, every page, every role)
- One base template `templates/base.html`; all app bases extend it. No page defines its own header, fonts or colors.
- Same top bar everywhere: brand left, role-aware links right (menu button on phones). No collapsing icon sidebars.
- Event workspace adds one secondary tab row (scrolls on phones) for modules, from the module registry.
- Container max 1120px, 24px sides, 28px between sections.
- Page order: hero or page header (title, context, ONE primary action) > content cards > lists.

## Tokens
Poppins 400/600/700. Ink #0f172a, muted #475569, page #f8fafc, border #e2e8f0, primary #2563eb, link #1d4ed8.
Accents: orange #f97316 (decoration), violet #6d28d9, teal #0f766e, deep indigo #312e81.
Radius: hero 28px, card 20px, button 12px, input 10px. Controls at least 44px high.

## Components (Django includes in templates/components/, reuse everywhere)
top bar, tabs, hero, page header, button (primary/secondary/danger), card, event card (poster, tag, title, status, action),
stat tile, stepper, form field with help and error, table (scrolls in its box), badge, empty state with next action, toast, confirm dialog.

## Images and motion
Posters and banners from uploads, with `alt`; fallback is the vector artwork in the mockups, colored by category.
Motion: entrance rise .7s, hero float 7s, card hover lift .25s, stepper progress. CSS first, small vanilla JS only.
Everything is visible without animation and motion stops under `prefers-reduced-motion`.
Organizer tables and forms: same tokens and layout, but no decorative motion.

## Assets
Fonts, Flowbite, Quill and icons served from `static/`. No runtime CDN requests.
