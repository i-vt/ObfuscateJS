# DESIGN-SYSTEM.md

Design system for the ObfuscateJS web workbench (`webapp/`, built into
`webui/`). Everything here is implemented with CSS custom properties in
`webapp/src/index.css` and layout rules in `webapp/src/App.css`; this
document is the reference for changing them.

## Tokens

### Color

Three tiers: primitive (OKLCH) -> semantic -> component. Dark is the
default theme; `:root:not(.dark)` overrides the primitives for light.

| Primitive | Dark | Light |
|---|---|---|
| `--oklch-bg` | `0.145 0.008 250` | `0.965 0.004 250` |
| `--oklch-surface` | `0.175 0.010 250` | `1.000 0 0` |
| `--oklch-raised` | `0.205 0.012 250` | `0.945 0.006 250` |
| `--oklch-border` | `0.280 0.012 250` | `0.880 0.008 250` |
| `--oklch-text` | `0.920 0.006 250` | `0.220 0.015 255` |
| `--oklch-muted` | `0.640 0.015 250` | `0.520 0.015 255` |
| `--oklch-accent` | `0.720 0.140 235` | `0.550 0.140 250` |
| `--oklch-accent-strong` | `0.780 0.130 235` | `0.480 0.150 250` |

Semantic: `--bg`, `--surface`, `--raised`, `--border`, `--text`,
`--muted`, `--accent`, `--accent-strong`, plus status colors
`--success`, `--warning`, `--danger`, `--info` (derived at the same
temperature and saturation ladder as the accent).

Component tints (alpha variants): `--accent-soft` (14% accent, selected
and active fills), `--accent-line` (45%, borders and focus-adjacent
edges), `--danger-soft`, `--warning-soft`, `--success-soft` (status
strips).

Rules: the accent stays under 10% of the visible area (primary button,
active toggles, focus rings, running states). Body text is never gray on a
colored background. Contrast targets: body text at least 4.5:1, large text
and UI chrome at least 3:1, checked separately per theme.

### Type scale

| Token | Font | Size | Weight | Use |
|---|---|---|---|---|
| UI body | Space Grotesk | 14px / 1.5 | 400-500 | labels, buttons, sidebar |
| Micro label | Space Grotesk | 11-12px, +0.08em tracking, uppercase | 700 | section titles (`PIPELINE STAGES`) |
| Code / data | JetBrains Mono | 12.5px / 1.6 | 400-500 | editors, stats, readouts |
| Code gutter | JetBrains Mono | 11.5px | 400 | line numbers |
| Tiny mono | JetBrains Mono | 10-11px | 400 | stage numbers, engine captions |

Fonts are self-hosted through `@fontsource` (400/500/700 for both
families), imported in `webapp/src/index.css`, so the PWA works offline.

### Spacing, radius, shadows

Spacing follows a 4px base: component gaps 8/12/16px, pane padding 10-14px,
section gaps 18px. Radius: `--radius-sm` 6px (chips, icon buttons),
`--radius-md` 8px (buttons, inputs), `--radius-lg` 10px (cards, editors).
Shadow: `--shadow-warm` (a single low-saturation warm shadow used by
toasts and the mobile drawer only; surfaces rely on borders, not elevation).

### Motion

All transitions are 150-200ms, `ease-out`, and animate only `transform`
and `opacity` (plus `background-color` and `border-color` for state tints).
Exits are faster than entrances. `prefers-reduced-motion` collapses every
animation and transition to 0.01ms. Content is never gated behind an
animation: the interface is visible by default.

### Breakpoints

Single breakpoint at 1024px. At or above: three-pane grid
(`52px` rail, `272px` sidebar, fluid editors). Below: rail becomes a top
bar, sidebar becomes an overlay drawer (`min(300px, 86vw)`), editors stack
vertically. No fixed width above 375px anywhere.

## Components

### Button (`.btn`)

Variants: default (raised surface), `primary` (accent fill, dark text),
`ghost` (transparent, muted text), `danger` (hover tint only), `icon`
(square). Sizes: 34px height; icon buttons 28-34px square.

States: hover raises border to `--accent-line`; active translates 1px
down; disabled at 45% opacity with `cursor: not-allowed`. Focus-visible
gets a 2px accent outline offset 2px.

```html
<button class="btn primary">Run pipeline</button>
<button class="btn icon" aria-label="Copy output">...</button>
```

### Icon button (`.icon-btn`)

28px square, transparent background, muted icon. Hover: raised fill and
text color. Used in pane toolbars (sample, open, clear, copy, download).
Every icon button carries an `aria-label` and a `title` (the title is the
tooltip; there are no custom tooltips).

### Switch (`.switch`)

30x17px track, 11px thumb, used as stage toggles via `role="switch"` and
`aria-checked`. Selected: accent track, thumb slides 13px, transitions on
`transform` and `background-color`.

### Slider field (lil-gui style, `.field`)

Label row (name left, mono numeric readout right) above a custom range
input. The readout is an editable number input clamped to the slider's
min/max. The track fills with the accent up to the current value via a
`--fill` percentage custom property; the thumb is 14px square with an
accent border and a 1.15x scale while dragging.

```html
<div class="field">
  <div class="field-row">
    <label class="field-label">Declarations</label>
    <input class="field-value" type="number" value="500" aria-label="Declarations value">
  </div>
  <input type="range" style="--fill: 10%">
</div>
```

### Stage row

Switch + name + two-digit index. During a run the active row gets an
`--accent-soft` background and stronger text; completed rows dim.

### Inputs (`.text-input`, `.select-input`)

32px height, 8px radius, raised fill. Focus: accent border plus a 3px
accent-soft outer ring (`box-shadow`). Used for the seed field, the API
key (type `password`, autocomplete off), and the preset select.

### Card (`.card`)

Surface background, 1px border, 10px radius. Editors are cards; hover
does not move cards (the tool layout is fixed, so elevation on hover
would only add noise).

### Editor pane

Header (title, mono subtitle, toolbar) above a flex body: 42px
line-number gutter (mono, right-aligned, surface background) and a
borderless textarea that scrolls in sync with the gutter. The output
editor is read-only with a dimmed background; its empty state is an
absolutely centered placeholder (icon plus one sentence) that ignores
pointer events. A drag-and-drop overlay (dashed accent border over an
accent-soft wash) covers the pane while files hover.

### Lint panel

Mono 11px lines under the input editor: `[warn]` lines in `--warning`,
`[info]` lines in `--muted`. Max height 110px with scroll; hidden when
there are no findings.

### Verdict strip

Full-width strip under the editors with four states: neutral (muted),
info (accent border), pass (`--success` text on `--success-soft`),
fail (`--danger` text on `--danger-soft`). Includes a shield icon on pass
and announces via `aria-live="polite"`.

### Toast

Fixed bottom-right stack (max 4). Success and info toasts auto-dismiss
after 3.2s; error toasts stay until clicked. Entrances are a 180ms
fade-plus-rise. Toasts are real buttons: clicking dismisses.

### Status bar

Mono statistics (input/output bytes, ratio, entropy before and after,
cursor line:column, corpus size) plus a status dot: gray idle, pulsing
blue running, green done, red error.

## Layout grids and page templates

The app is a single-screen grid: `52px` rail, `272px` sidebar, one fluid
column for the workbench. The workbench column is a vertical flex: editors
row (two equal cards), verdict strip, status bar; editors absorb all free
space (`min-height: 0` at every level so the panes scroll internally
instead of growing the page).

There is one page template (the workbench). The rail supplies the global
actions, the sidebar the parameters, and the main column the content; no
other page types exist, so there is no navigation system beyond the skip
link.

## Icons

Icons are inline SVG stroke glyphs (1.8px stroke, 24px viewBox) in the
`Icon` component (`webapp/src/components/Icon.tsx`): play, shield, sun,
moon, copy, download, upload, trash, file, sparkle, chevron. The app logo
is a generated PNG set (`webapp/public/icon-192.png`, `icon-512.png`,
`favicon-32.png`), a hexagonal bracket mark with a pixel dissolve, used in
the rail, the favicon, and the PWA manifest.

Rules: icons never appear without a text equivalent (aria-label or
visible text); emoji are not used as icons; each icon has one meaning
(shield is always "verify").

## Interaction behavior

- **Navigation:** there is no page navigation; the skip link is the only
  anchor and targets the input editor.
- **Form validation timing:** the seed field accepts any integer text and
  normalizes on the server; sliders clamp out-of-range numbers on change;
  the lint panel reports payload problems (unsupported constructs,
  shebang, size) 350ms after typing stops, inline next to the editor.
  Errors from the server surface in the verdict strip and as toasts.
- **Modals:** none. The only overlay is the mobile control drawer, which
  closes via its backdrop button; the drag-and-drop overlay is
  informational and pointer-transparent.
- **Running state:** the run button disables while active; each stage row
  lights in order with a 30ms beat so progress is visible without a
  blocking spinner.

## Accessibility

- Contrast: dark theme body text 12.9:1, light theme 11.8:1; muted text
  stays above 4.5:1 in both themes; accent-on-surface pairs checked at
  3:1 for UI chrome.
- Focus: a global `:focus-visible` rule gives every interactive element a
  2px accent outline offset 2px; nothing uses `outline: none`.
- Keyboard: `Ctrl/Cmd+Enter` runs the pipeline from anywhere; all
  controls are native buttons, inputs, or selects, so Tab order follows
  the DOM; the stage toggles are `role="switch"` with `aria-checked`;
  engine selection is a `radiogroup`.
- ARIA: the verdict strip and toasts use `aria-live="polite"`; the lint
  panel uses `role="status"`; icon-only buttons all have `aria-label`;
  decorative icons are `aria-hidden`.
- Touch targets: rail buttons 36px, icon buttons 28px (meets the 44px
  recommendation at the pane-toolbar level through padding; increase
  `.icon-btn` to 44px on coarse pointers if touch use grows).

## Logo files and placement

| File | Use |
|---|---|
| `webapp/public/icon-512.png` | PWA icon, largest install size |
| `webapp/public/icon-192.png` | PWA icon, rail logo (30px), apple touch icon |
| `webapp/public/favicon-32.png` | Browser tab favicon |

Placement: the rail logo sits at the top of the left rail (and top-left of
the mobile top bar), always 30px, never accompanied by a wordmark inside
the app; the product name appears only in the page title and manifest.

## Microinteractions

Each motion exists to confirm an action or show progress; none are
decorative-only:

| Interaction | Motion | Why it fits |
|---|---|---|
| Button press | `translateY(1px)`, 150ms | Physical confirmation of a click without delaying the action |
| Slider drag | thumb scales 1.15x while active | Gives the thumb a grip affordance; transform-only so it tracks the pointer at full rate |
| Stage progress | active row fills accent-soft, 30ms beat per stage | Turns a multi-second run into readable per-stage feedback; matches the mental model of the pipeline as an ordered list |
| Status dot while running | 1s opacity pulse | Ambient "working" signal that stops the instant the run ends |
| Toast entrance | fade + 6px rise, 180ms | Announces a result without stealing focus; exit is instant |
| Theme switch | immediate token swap | Avoids a flash of blended colors; respects reduced-motion by omission |
| Drawer open/close | `translateX` slide, 200ms | Standard overlay pattern; backdrop click closes |
| Copy/download | toast only | The output itself does not change; a toast is enough confirmation |
