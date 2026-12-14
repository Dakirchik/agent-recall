# Nova · implementation contract
Use tokens/nova.json as the editable source. Load tokens/nova.css before design-system/ui.css. Set data-theme="dark" or "light" on the root or preview container. Use the same names in JS, Swift, Kotlin and CLI adapters. Resolve $ references against brand before platform conversion. Indexes start at zero.

## Surfaces and emphasis
Use bg for the canvas, surface for groups, raised for floating content. ink and muted both carry readable copy. line divides passive areas. edge marks input boundaries. accent marks links and focus, tint marks selection. Pair action with onAction and keep a dark perimeter on pale backgrounds. danger and success always accompany text. Elevation 0 for content, 1 for a menu, 2 for a dialog with focus return. Use a border when shadows disappear. One filled primary per decision.

## Type and geometry
Manrope 700 for display (48–72 / 1.08) and headings (24–32 / 1.22). Inter 400 at 16 / 1.55 for prose up to 68ch, 600 at 14 / 1.4 for controls, 12 for secondary metadata. Use rem and allow wrapping. Code in system monospace at 14. Align to a 4 px base. Leave 8 between icon and label, 12 within groups, 16 inside controls, 24 around cards and 48 between sections. Radius 6 for small tags, 10 for controls, 16 for panels, 24 for covers. Full radius for toggles. Lines 1, selection 2. Icons use a 24 square with 2 units of inset and rounded strokes.

## Layout
Below 640 use 4 columns, 16 margins, 12 gaps, stacked previews and a collapsible menu. From 640 use 8 columns and 24 margins. From 1024 use 12 columns, 24 gaps, a navigation rail and a bounded reading area. Respect mobile safe areas, OS font scale and virtual keyboards. Desktop windows must reflow when resized. Use native window controls. Keep keyboard shortcuts discoverable. Avoid hover-only actions.

## Interaction
Use 120 ms for color, 200 for a state change, 360 for a scene. Use ease from tokens. Motion should explain a transition. Disable optional movement when reduced motion is set. Use native labels, buttons, links and checkboxes. Keep button width stable during async work, announce progress, guard repeat submission and restore the control on failure. Attach field errors with aria-describedby and aria-invalid. Preserve values. Empty search offers a reset. Confirm destructive actions with the target name.

## Accessibility · WCAG 2.2 AA target
Check normal text at 4.5:1, large text and meaningful graphics at 3:1. Provide visible focus with offset, keyboard operation, logical headings, a skip route and status announcements. Keep focus clear of sticky bars. Target 44 CSS px for touch, at least 24 or sufficient spacing under WCAG exceptions. Test 200% zoom, 320 CSS px reflow, forced colors and reduced motion. Offer a single-pointer alternative to dragging. Allow paste in authentication. Check reading order and errors with a screen reader. See [WCAG](https://www.w3.org/TR/WCAG22/).

## CLI and agents
Use a plain product name and version. Send results to stdout and errors to stderr with nonzero exit. Respect NO_COLOR, pipes and narrow terminals. Always print the status in words. Keep machine output free of decoration. For agent actions describe the affected resource, ask before irreversible operations and report the actual outcome.
