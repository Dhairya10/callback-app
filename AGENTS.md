# Workspace Agent Rules

## Diagrams & Flowcharts (`docs/diagrams/`)

Mermaid fenced code blocks do not render visually in the user's IDE viewer. Follow these rules whenever you create or update any flowchart, state diagram, or architecture diagram in this repository:

1. **Always maintain rendered visual files in `docs/diagrams/`:**
   - Author/update the vector diagram source as `docs/diagrams/<diagram-name>.svg`.
   - Immediately regenerate the matching `@2x` PNG (`docs/diagrams/<diagram-name>.png`) by running:
     ```bash
     swift -module-cache-path /tmp/swift-cache docs/diagrams/render_pngs.swift
     ```
2. **Keep images synced on every edit:**
   - Whenever any architectural flow, route, storage layer, or state transition changes in `docs/`, update the corresponding `.svg` and re-run `render_pngs.swift` in the same turn so the `.png` and `.svg` files never go stale.
3. **Embed in Markdown:**
   - Embed the rendered diagram directly in the Markdown document (e.g. `![Diagram Title](./diagrams/<diagram-name>.png)`) so it renders out-of-the-box in the IDE preview; if keeping Mermaid text for reference, place it inside a collapsed `<details>` block beneath the image.

## UI Wireframes Source of Truth

- Always treat the live wireframes artifact at `https://claude.ai/artifact/XaX8URwsLZMRffgozPwGbd#page-dcb81aee8d83` (inspected via the `browser` subagent) as the canonical UI, copy, and SVG expression reference rather than the older static snapshot in `docs/Wireframes-project/`.
