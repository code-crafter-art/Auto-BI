# Design System

## Visual Theme

Auto-BI uses a restrained product UI for a data-analysis workstation. The base surface is cool light gray with white panels and a single purple primary accent. The interface should feel calm, precise, and operational rather than decorative.

## Color Palette

- Background: `#f1f3f6`, used for the workspace shell.
- Panel muted background: `#eef3fa`, used for headers and secondary panel surfaces.
- Surface: `#ffffff`, used for cards, file rows, tables, and controls.
- Border: `#e2e6ed` and `#eef0f4`, used to separate dense product regions.
- Primary text: `#1e2330`.
- Secondary text: `#5b6478`.
- Muted text: `#919bac`, only for metadata and non-critical labels.
- Primary accent: `#7c3aed`, used for primary actions, selected states, and progress.
- Primary subtle: `#ede9fe`, used for selected/tinted surfaces.
- Danger: red semantic states should use readable red text on red-tinted backgrounds, not gray text.
- Success: emerald/green for generated artifacts and positive statuses.

## Typography

Use the existing Geist Sans and Geist Mono setup. Product UI should use a compact fixed scale:

- Page/panel titles: 14-16px, 600-700 weight.
- Section labels: 11-12px, 600 weight.
- Body/UI text: 12-14px.
- Metadata: 10-11px, but only when contrast remains readable.
- Code and execution details use Geist Mono.

## Layout

The primary workspace is a three-panel shell:

1. Left panel: data workspace, upload, file list, selected analysis scope.
2. Center panel: Agent pipeline, messages, task input.
3. Right panel: file inspector and generated results.

Keep the desktop three-column model stable. Improve smaller screens gradually with drawers or tabs, without changing the core business flow.

## Components

- File rows show preview state, selected-for-analysis state, file type, size, and delete action.
- Empty states should teach the next action rather than simply say nothing exists.
- Buttons should use familiar product affordances: clear hover/focus/disabled states, readable labels, and consistent sizing.
- Message bubbles distinguish user and assistant through alignment and subtle surface color, not thick side borders.
- Data tables should remain dense but readable, with sticky headers and clear search/sort controls.

## Motion

Use short 150-250ms transitions for hover, focus, progress, and state changes. Avoid decorative page-load sequences. Preserve reduced-motion compatibility by never hiding content behind animation-only reveals.