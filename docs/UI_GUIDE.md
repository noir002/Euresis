# Euresis UI Guide

Source of truth: the Stitch export in the (now-deleted) upload — `code.html` + `DESIGN.md` + `screen.png`
— ported into [`templates/home.html`](../templates/home.html). This guide records what is **actually
implemented**, which in a few places differs from `DESIGN.md`'s stated palette (see "Known
discrepancy" below). When in doubt, match what's in `templates/home.html`, not `DESIGN.md`.

## Approach: Tailwind via CDN, no build step

`templates/home.html` loads Tailwind from `https://cdn.tailwindcss.com` and defines a custom theme
inline in a `<script id="tailwind-config">` block (`tailwind.config = {...}`) — colors, spacing,
border radius, font families and font sizes are all Tailwind theme extensions, used as utility
classes (e.g. `bg-primary-container`, `px-space-md`, `rounded-xl`, `text-headline-lg`). There is no
PostCSS/Vite build; classes are resolved client-side at page load. Icons are **Material Symbols
Outlined** (`<span class="material-symbols-outlined">icon_name</span>`), loaded via a Google Fonts
`<link>`. Headline/body fonts are also Google Fonts, loaded the same way.

**Any new page must follow this same approach**: Tailwind CDN + the same `tailwind-config` theme
extension (copy the `<script id="tailwind-config">` block), not Bootstrap, not plain hand-written CSS,
and not a bundler.

## Known discrepancy: `DESIGN.md` vs the actual page

`DESIGN.md` (the design-system brief that shipped with the export) describes an orange/charcoal
"Academic Campus Modern" palette with Montserrat + Open Sans. The `tailwind-config` script actually
embedded in `code.html` defines a **different**, lime-green-based palette (`primary: #4d6700`,
`primary-container: #bef23a`, fonts Plus Jakarta Sans + Inter) — leftover from an earlier design
iteration. In practice **every single usage of `primary`/`primary-container` in the markup is
overridden with an inline `style="background-color: rgb(241, 90, 36) !important; color: rgb(255,
255, 255) !important;"`** (and matching text-color overrides), which is the orange from `DESIGN.md`.
So:

- The Tailwind config's lime-green primary colors are **dead code** — never visible, because every
  element that uses them also carries an inline `!important` override to orange/white.
- Treat **orange `rgb(241, 90, 36)` / `#F15A24`** as the one true primary/brand color, and
  **`#1c1c19` (near-black charcoal)** as the "ink" used for text, hard-shadow outlines, and the dark
  "inverse surface" panels (pain-points section, hub/recovery section, nav pill background).
- When adding new elements in this style, prefer writing the orange directly (or add a proper
  `brand-orange` token to the config) rather than relying on `primary-container` + an inline override
  — the inline-override pattern is a quirk of the generated export, not something to copy forward.

## Effective color palette (as rendered)

| Role | Value | Where used |
|---|---|---|
| Brand / primary (orange) | `rgb(241, 90, 36)` / `#F15A24` | Primary buttons, active nav pill, badges, accent text, top border accents |
| Ink / dark surface | `#1c1c19` | Body text, hard-offset shadow color, "inverse surface" dark panel backgrounds |
| Page background | `#fdf9f4` (Tailwind `surface`/`background`) | `<body>` background |
| Card background (lowest) | `#ffffff` (`surface-container-lowest`) | Floating hero cards, step cards, FAQ cards |
| Card background (low/container) | `#f7f3ee` / `#f1ede8` (`surface-container-low` / `surface-container`) | Section backgrounds (alternating), feature-grid neutral cards |
| Muted text | `#434935` (`on-surface-variant`) | Secondary copy, captions |
| Error / high-priority badge | `#ba1a1a` (`error`) | "High Priority" / "High Security Lock" badges |
| Dark panel text (inverse-on-surface) | `#f4f0eb` | Text on the dark `inverse-surface` panels |

Dark panels (pain-points section, campus-vault section, nav pill) use `bg-inverse-surface`
(`#31302d`-ish, effectively `#1c1c19`-adjacent) with `text-inverse-on-surface`.

## Typography

- **Headlines / display** (`font-display-lg`, `font-headline-lg/md/sm`): **Plus Jakarta Sans**, bold
  (700–800), tight tracking (e.g. `display-lg` = 56px/64px line-height, `-0.03em` tracking).
- **Body / labels / mono-style tags** (`font-body-md/sm/lg`, `font-label-*`): **Inter**.
- **Label-mono** (`font-label-mono`, e.g. "ONE CAMPUS. ONE PORTAL. REUNITED.", vault tags, timestamps):
  Inter, uppercase, wide letter-spacing (`0.06em`), small (12px) — used for all-caps eyebrow text and
  tiny metadata chips, not an actual monospace font.
- Icons: **Material Symbols Outlined** (variable font; weight/fill adjusted via
  `font-variation-settings: 'FILL' 1` inline where a filled icon is wanted).

## Spacing, radius, shadows

- Spacing scale (Tailwind theme extension): `space-xs 0.25rem`, `space-sm 0.5rem`, `space-md 1rem`,
  `space-lg 1.5rem`, `space-xl 2.5rem`, plus layout tokens `gutter 1.25rem` / `gutter-mobile 0.75rem`
  and `margin 2rem` / `margin-mobile 1rem` (outer page padding). Max content width: `1280px`
  (`max-w-[1280px] mx-auto`).
- Border radius: `DEFAULT 0.25rem`, `lg 0.5rem`, `xl 0.75rem`, `full 9999px`. Larger feature cards
  additionally use literal `rounded-2xl` / `rounded-3xl` (not in the token scale, just Tailwind's
  built-ins) for hero-level panels and the bottom CTA banner.
- **Shadows are hard-edge, not blurred**: the signature look is `shadow-[Npx_Npx_0px_#1c1c19]` — a
  solid, non-blurred offset "sticker" shadow (comic/neo-brutalist style), e.g.
  `shadow-[4px_4px_0px_#1c1c19]` on cards and pill buttons, `shadow-[2px_2px_0px_#1c1c19]` on small
  badges/chips, `shadow-[6px_6px_0px_#1c1c19]` on the bottom CTA banner. This is a deliberate
  departure from `DESIGN.md`'s soft-ambient-shadow elevation system — **use the hard offset shadow for
  anything in this landing-page style**, not a soft `box-shadow` blur.
- Floating hero cards use small rotation transforms (`-rotate-6`, `rotate-3`, etc.) for a
  scattered-photos effect, with `hover:scale-105` on hover.

## Components

- **Primary button** (pill or rounded-lg): orange background, white text, bold label, hard offset
  shadow, hover shifts to a slightly darker fixed/dim orange and nudges up-left
  (`hover:-translate-x-0.5 hover:-translate-y-0.5`).
- **Secondary / institutional button**: dark (`bg-inverse-surface` / `#1c1c19`-ish) background, white
  text — used for the "FILE A LOST ITEM" CTA in the bottom banner.
- **Cards**: white or near-white background, `rounded-xl`/`rounded-2xl`, hard offset shadow, generous
  padding (`p-3` for small item cards, `p-6`–`p-8` for feature/step cards).
- **Badges/chips**: fully rounded (`rounded-full`), small, bold, uppercase or sentence-case label text;
  orange-filled for "live/active" status, neutral `surface-container-highest` tint for inactive
  status, `error` red for high-priority flags.
- **Forms**: not present in the landing export itself (it's pure marketing copy) — the existing
  `templates/base.html` app shell defines its own input styling (neomorphic inset shadow look). See
  "Current repo state" below for why these two don't match yet.

## Navbar & footer structure

- **Navbar** (fixed, translucent/blurred, `h-20`): logo cluster (LPU crest + wordmark + subtitle) on
  the left; a centered pill-shaped nav (`bg-inverse-surface rounded-full`) with 5 tabs — How It
  Works, Report Lost Item, Browse Found, Campus Hubs, FAQs — visible only at `xl:` breakpoint and
  above; on the right, a second small LPU crest, a primary "Report an Item" button, and a circular
  profile icon.
- **Footer**: 4-column grid (brand blurb + logo; "University Verification Hubs" list; "Direct
  Assistance" contact list; "Quick Navigation" links), followed by a thin copyright bar.

## Current repo state (Phase 0 done)

- `templates/base.html` now **is** the landing page's shell: the same `<head>` (fonts, Tailwind CDN +
  config script), the same fixed/blurred navbar and footer, with `{% block title %}`,
  `{% block content %}`, `{% block extra_css %}` and `{% block extra_js %}`. The navbar is
  **role-aware**: Guest sees How It Works / Browse Found / FAQs / Login / Register; an authenticated
  Student/Staff or Security user additionally sees Report Lost, Report Found and Dashboard; Security
  also sees "Security Desk"; Administrator sees "Reports" and "Admin" instead of the report links
  (admins don't report items — see the role matrix in `EURESIS_BUILD_PLAN.md`).
- `templates/home.html` now `{% extends "base.html" %}` and supplies only the marketing `<section>`
  blocks (hero, pain points, feature grid, 3-step protocol, comparison table, campus hubs, FAQ, CTA
  banner) as its `{% block content %}` — identical markup to before, just no longer duplicating the
  head/nav/footer.
- Shared partials now live in `templates/partials/`: `_messages.html`, `_pagination.html`,
  `_status_badge.html`, `_item_card.html`, `_form_field.html` (all referenced in this guide's
  "Components" section above). `items/public_board.html` has been switched over to use
  `_item_card.html` + `_pagination.html` as a working example.
- **Known, intentional interim state**: pages built before this phase (dashboard, report forms, claim
  flow, security desk, admin reports) still use the older "neomorphic" soft-shadow look (off-white
  `#e6e9ef`, inset/outset `box-shadow`, classes `.neo` / `.neo-btn` / `.neo-inset` / `.badge`) rather
  than the orange/hard-shadow Eurasis brand language above. That CSS now lives in `base.html` itself as
  a clearly-commented **legacy compat layer**, kept only so those pages keep looking reasonable until
  each is rebuilt to the Eurasis look in its own phase (Phase 2 report forms, Phase 4 claim pages,
  Phase 5 custody/handover pages, Phase 7 dashboards, Phase 7 reports) — restyling them now would be
  throwaway work since the plan rebuilds their markup from scratch anyway. Delete the compat block
  once no template references `.neo`/`.badge` any more.
