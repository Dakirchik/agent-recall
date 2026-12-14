# Component recipes
- Button — native button.primary inside a form, type=button elsewhere. For navigation use an anchor with class btn. Hover adds an inset, press shifts 1 px, focus outlines the perimeter. Use disabled only with a visible explanation in production.
- Field — wrap the input in a label. On submit trim text, keep invalid input, focus the first error and associate its message by ID. Clear stale results on reset. Use a checkbox for independent binary preferences. The label is the touch target.
- Panel — use section.panel with a heading. Use .row for wrapping actions. In .grid span 4 columns for compact cards. For menus prefer native select. For disclosures use details and summary.
- Search — match the visible label and translated synonyms. Enter opens the first match. Escape clears. Show a reset in empty result lists.
- Status — use role=status for completion, role=alert for blocking failure. Avoid transient messages for unrecoverable errors. Include a text equivalent for each icon-only button.
- Mobile — put actions after the relevant content. Desktop — keep Tab order aligned with the visual order. CLI — provide --help and an exit status. See DESIGN.md for theme and accessibility constraints.
