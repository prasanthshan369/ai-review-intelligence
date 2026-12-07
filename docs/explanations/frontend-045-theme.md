# Frontend Step 4.5: Light/Dark Theme, Semantic Tokens & UI Primitives

Date: 2026-12-07. Status: implemented (`npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, and raw-palette grep pass; browser visual inspection not executed).

## Theme Architecture

- **Typography**: `@fontsource-variable/inter` is imported in `web/src/index.css` and mapped via `--font-sans: "Inter Variable", system-ui, -apple-system, sans-serif`.
- **Dark mode**: Class-based (`@custom-variant dark (&:where(.dark, .dark *));`) toggled on `<html>` (`document.documentElement`) by both:
  1. An inline `<script>` in `web/index.html` `<head>` before React loads (reads `localStorage.getItem("theme")` or `prefers-color-scheme`, preventing flash of wrong theme).
  2. `ThemeProvider` (`web/src/app/theme/ThemeProvider.tsx`) + `useTheme()` (`web/src/app/theme/useTheme.ts`), supporting `"light" | "dark" | "system"` with `localStorage` persistence and `matchMedia` change listener.
- **Header toggle**: `ThemeToggle` (`web/src/app/layout/ThemeToggle.tsx`) provides a 3-way `Sun` / `Moon` / `Monitor` button group with `aria-label` and `aria-pressed`.
- **UI primitives (`web/src/shared/ui/`)**: `Card`, `Button` (`primary` / `secondary` / `ghost` with `focus-visible` ring), `Badge` (`positive` / `negative` / `neutral` / `mixed` / `success` / `warning` / `danger` / `info`, always paired with visible text labels), `ScrollArea`, `ErrorMessage`, and `RetryableError`.

## Token Table (`web/src/index.css`)

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--bg` (`bg-bg`) | `#f8fafc` | `#0b1220` | Page canvas background |
| `--surface` (`bg-surface`) | `#ffffff` | `#111a2e` | Cards, header, table containers |
| `--surface-muted` (`bg-surface-muted`) | `#f1f5f9` | `#18233c` | Muted panels, table headers, dropzone rest state |
| `--border` (`border-border`) | `#e2e8f0` | `#26334d` | Card, input, header, and divider borders |
| `--text` (`text-text`) | `#0f172a` | `#f1f5f9` | Primary headings and body text |
| `--text-muted` (`text-muted`) | `#475569` | `#94a3b8` | Secondary descriptions, labels, metadata |
| `--brand` (`bg-brand`, `text-brand`) | `#2563eb` | `#60a5fa` | Primary buttons, active nav link, links, progress fill |
| `--brand-hover` (`hover:bg-brand-hover`) | `#1d4ed8` | `#93c5fd` | Primary button and link hover state |
| `--brand-foreground` (`text-brand-foreground`) | `#ffffff` | `#0b1220` | Text/icons rendered on top of `--brand` |
| `--focus-ring` (`ring-focus-ring`) | `#2563eb` | `#60a5fa` | Keyboard `focus-visible` outlines |
| `--positive` (`text-positive`) | `#166534` | `#4ade80` | Positive sentiment text, badges, chart marks |
| `--negative` (`text-negative`) | `#b91c1c` | `#f87171` | Negative sentiment text, badges, chart marks |
| `--neutral` (`text-neutral`) | `#475569` | `#cbd5e1` | Neutral sentiment and placeholder badges |
| `--mixed` (`text-mixed`) | `#92400e` | `#fbbf24` | Mixed sentiment text, badges, chart marks |
| `--success` (`text-success`) | `#166534` | `#4ade80` | API ok, completed job, accepted rows |
| `--warning` (`text-warning`) | `#92400e` | `#fbbf24` | DB error, pending job, skipped rows warning |
| `--danger` (`text-danger`) | `#b91c1c` | `#f87171` | Failed jobs, `ErrorMessage`, unreachable API |
| `--info` (`text-info`) | `#1d4ed8` | `#60a5fa` | Running job indicator |

All text and `10%`-tinted badge combinations meet WCAG AA contrast (`>= 4.5:1`).

## How to Change the Brand Colour

Update the brand tokens in **one place** — the `:root` and `.dark` blocks in [web/src/index.css](../../web/src/index.css):
- Replace `--brand`, `--brand-hover`, `--brand-foreground` (keep `>= 4.5:1` contrast against `--brand`), and `--focus-ring` (`/* replace with ProManage accent from their site */`).
- Because `@theme inline` maps them to `bg-brand`, `hover:bg-brand-hover`, `text-brand-foreground`, `text-brand`, and `ring-focus-ring`, every button, link, active tab, and chart accent updates automatically.

## No-Raw-Colours Rule & Step 4 Retry Fix

- **No raw palette classes**: All components in `web/src/` must use semantic token utilities (`bg-surface`, `text-muted`, `border-border`, `bg-brand`, `text-positive`, etc.) and `shared/ui` primitives (`Card`, `Button`, `Badge`). Never hardcode Tailwind palette classes like `bg-white`, `text-gray-*`, or `bg-blue-*`.
- **Retryable query errors (`RetryableError.tsx`)**: When `GET /review-intelligence/jobs/{job_id}` or `/results` fails without an HTTP status (network/timeout) or with `5xx` (`isRetryableError`), `JobStatusCard` and `ResultsPage` render `RetryableError`, which composes `ErrorMessage` with a secondary `Retry` `Button` calling `refetch()`. Generic `ErrorMessage` remains a pure alert component, and client `404`/`422` errors hide the retry action.
