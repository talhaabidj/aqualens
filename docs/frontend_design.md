# Frontend design

AquaLens reads as a *scientific instrument* in the app shell and as
*editorial* in the marketing chrome. References for the quality bar
are Linear (motion + density), Vercel and Resend (typographic
restraint), Stripe (chart depth), Sentinel Hub EO Browser and NASA
Worldview (map-first chrome), and Mapbox storytelling pages
(scroll-driven geo demos).

## Tokens

All colors are authored in OKLCH for perceptually uniform shades. They
live in [`frontend/app/globals.css`](../frontend/app/globals.css) and
are exposed to Tailwind 4 through the `@theme` block of the same file (there is no
`tailwind.config.ts`).

| Group | Tokens |
| --- | --- |
| Brand | `--aqua-50 … --aqua-950` (11 stops) |
| Risk | `--risk-low/--risk-medium/--risk-high` (+ foregrounds) |
| Neutrals | `--ink`, `--paper`, `--surface-0…3`, `--muted/--subtle` |
| Surfaces | `--card`, `--popover`, `--accent`, `--secondary` |
| Border/Input/Ring | `--border`, `--input`, `--ring` |
| Type | `--font-sans` (Geist), `--font-mono` (Geist Mono); `--font-display` is Geist too |
| Illustrations | `--art-*` (water, land, leaf, sun, alert, ink, paper; per theme) |
| Motion | `--duration-fast/base/slow` (150 / 240 / 420 ms), `--ease-brand`, `--ease-spring` |

The theme follows the system setting (`defaultTheme="system"`); light and dark are both fully
designed, and risk colours use the `-fg` tokens on light surfaces so labels pass WCAG AA.

## Principles (October 2026 redesign)

- **Answer first, details on demand.** Each page leads with the answer; supporting detail sits in a
  `Disclosure` (`components/ui/disclosure.tsx`) one click away. An assessment shows the satellite
  picture, the level, what to do and how sure first; indices, scene, agent trace, footprint and open
  data are under *Technical details*.
- **One name per idea.** *Assessment* (one satellite look at one water body), *Water body*,
  *New assessment*. The routes keep their paths (`/monitor`, `/sessions`).
- **Real imagery is the artwork.** Every assessment carries `scene_image`, a true-colour crop of
  its Sentinel-2 scene (rendered on request by Planetary Computer); `ScenePicture` fades it in and
  draws the outline on it in the colour of the risk level.
- **Glyphs** (`components/art/glyphs.tsx`): 40 pictures for features, the engine, outputs,
  checks, audiences and the app's content (rain, temperature, land, near me, lakes, history,
  theme, key). One style: a soft 3D tile (a saturated tone gradient, a top sheen and a white rim)
  holding glossy objects with no outlines, a soft drop shadow and a lift on hover. They are vector
  and stay sharp from 32 px up. Content never uses a boxed library icon; Lucide stays for controls.
- **One set of paint** (`ArtDefs`, mounted once in `app/layout.tsx`): every tone, material
  gradient, sheen and shadow the artwork uses is defined there, in a zero-size svg. Defs inside a
  `display: none` svg do not paint, so the defs must never be hidden.
- **Landing page story** (`app/(marketing)/page.tsx`): hero → open-data ticker → how it works →
  the engine (deterministic core, then the Gemini agents) → a real assessment → everything in
  AquaLens by job (See, Understand, Act, Trust; 1.1 additions marked in place) → the 1.1 headline
  (science that checks itself) → who it is for → call to action. Bands alternate plain and tinted,
  sections share one rhythm (eyebrow, one-idea heading, short lead), and counts appear only where
  they are live.
- **Spot illustrations** (`components/art/illustrations.tsx`, 160 × 120) for onboarding and empty,
  error and offline states, in the glyphs' style: glossy objects over a soft pool of coloured
  light and a floor shadow, so they sit on light and dark pages alike.
- **App pages share two patterns** (`components/app/`): `PageHeader` (glyph, title, one line on what
  the page is for, actions, an optional way back) and `SectionCard` (glyph, title, short lead and an
  optional action, then the content; one radius, border, shadow and padding).
- **No layout shift.** Skeletons have the shape of what replaces them; the welcome tour is a dialog
  over the page, never a panel pushed into it.

## Typography

- One family: Geist Sans for text and headings (headings `font-semibold`, tight tracking).
- Numbers, scene IDs, code → Geist Mono.
- 12 px is the smallest size anywhere; small labels use the `eyebrow` utility (sentence case,
  12 px, medium weight), not uppercase monospace.

## Motion

The `framer-motion`-based primitives live in `components/motion/*`:

- Page transitions — `app/(app)/template.tsx` and `app/(marketing)/template.tsx` re-mount on
  every navigation and play the CSS `page-in` animation (no JavaScript, so it never delays the
  first paint; it ends at `transform: none`, so fixed children are unaffected).
- `FadeIn` — viewport-triggered fade + 12 px translate-up over 400 ms with the brand easing; it
  starts 120 px before the element scrolls in, so fast scrolling never shows blank space.
- `Stagger` / `StaggerItem` — list children animate in with a 60 ms
  cascade.
- `AnimatedNumber` — tweens a numeric prop with `framer-motion`'s
  `animate()` controller.

Bespoke animations:

- `RiskBadge` — SVG ring fills from 0 to the score over 900 ms with a
  spring; the colour swaps when the level changes.
- Top nav — glass-blur on scroll via a `scrollY > 12` threshold.
- Marketing CTA / feature cards — hover lift + subtle gradient overlay.
- Citations strip — pure CSS `marquee-x` keyframe with a left/right mask
  fade.

Every animation is gated behind `useReducedMotion()`. When the OS
setting is on, motion collapses to opacity-only changes.

## Accessibility

- Skip-to-content link in the root layout.
- Keyboard-only navigable; visible focus ring uses the `--ring` token.
- ARIA labels on the map (`role="region"`), the basemap switcher,
  the place / coordinate inputs, and chart canvases.
- Forms use `<Label>` + `aria-describedby` for errors and toasts
  acknowledge success via `sonner` (which announces via a polite
  live-region by default).
- Risk badge renders the human-readable score in an `role="img"`
  wrapper with an `aria-label`.

## Performance

- The MapLibre map and its basemap switcher are dynamically imported
  with `ssr: false`. Only the `/monitor` and `/sessions/[id]` chunks
  load them.
- Map style assets are static JSON files served from `/map-styles/*`
  with a one-year `Cache-Control`.
- Geist fonts come from `next/font/google` (subset, preloaded, swap).
- Lucide and Framer Motion are listed in
  `experimental.optimizePackageImports` so Next ships fewer KBs.
- TanStack Query defaults: `staleTime: 30s`, no refetch on focus, retry
  on 5xx only.
- Session detail polls every 2 s while processing, then stops.

## File map

```
app/
  layout.tsx                 # fonts, providers, theme, sonner, command menu
  globals.css                # OKLCH tokens for both themes
  (marketing)/...            # public pages
  (app)/...                  # in-app pages
components/
  ui/                        # shadcn primitives, disclosure, empty-state
  app/                       # PageHeader, SectionCard
  art/                       # glyphs, spot illustrations, ArtDefs (the shared paint)
  onboarding/                # getting-started panel, welcome tour, the three steps
  chrome/                    # logo, top nav, app sidebar, command menu, theme toggle, footer
  marketing/                 # hero, workflow, agent surface, indices showcase, citations, CTA
  map/                       # MapLibre wrapper, basemap switcher, place / coordinate search, mini-map
  session/                   # session wizard, risk badge/card, index grid/table, scene metadata, processing skeleton, agent trace, analysis summary
  evidence/                  # evidence form, evidence list
  report/                    # download button
  motion/                    # fade-in, stagger, animated-number
lib/
  api-client.ts              # typed fetch wrapper
  api-types.ts               # mirrored Pydantic schemas
  query-client.ts, query-keys.ts
  format.ts, geo.ts, env.ts, seo.ts, utils.ts
hooks/
  use-sessions.ts, use-water-bodies.ts, use-evidence.ts
```
