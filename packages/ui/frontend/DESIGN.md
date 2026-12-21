# Review window design system

Target: a native-feeling macOS app (Preview, Mail, Xcode sidebars) that also looks
at home on Windows and Linux. Every value below is a CSS custom property in
`src/styles/tokens.css`. Colours, shadows, materials, type, spacing, radii,
motion and every size more than one component uses come from tokens. Only the
geometry of a single component (a switch track, a status dot, a stroke width) is
written as a literal, in that component's rule.

## Principles

1. **The page is the subject.** Chrome recedes: translucent sidebar, quiet toolbar,
   neutral canvas. Colour is reserved for entity types and the one primary action.
2. **Read while reviewing, preview before exporting.** Review mode keeps the text
   under every box readable, because deciding means reading. Preview mode (⌘Y, the
   eye button) draws exactly what export produces: opaque black boxes, kept items
   untouched. Nothing is destroyed until export.
3. **Every decision is one click and reversible.** Clicking a box or a row switch
   toggles redact / keep. Motion confirms the change without delaying it.
4. **Nothing leaves the machine.** No web fonts, no remote assets, a strict CSP.
5. **Copy says what a control does, nothing else.** Labels and notes are one short,
   plain line. No reassurance, no explanation of how the app is built (checksums,
   sources, "everything stays on this computer"); that belongs in the docs. A
   sentence that would still be true in any other app is cut.

## Tokens

| Group | Tokens | Light / dark |
|---|---|---|
| Surfaces | `--canvas` (behind pages), `--sidebar`, `--toolbar`, `--elevated` (popovers, toasts), `--page` | neutral greys; sidebar and toolbar translucent with `backdrop-filter` |
| Labels | `--label`, `--label-2`, `--label-3` | Apple's label / secondary / tertiary opacities |
| Lines and fills | `--separator`, `--fill`, `--fill-hover`, `--fill-active` | grey at 12 / 16 / 22 % |
| Accent | `--accent`, `--accent-fill`, `--on-accent` | system blue `#007aff` / `#0a84ff` |
| Status | `--keep`, `--warning`, `--danger` | system green / orange / red |
| Redaction | `--ink` | near-black in both modes: redaction is black in the output |
| Entity types | `--type` set per `[data-type]` | Apple system colours, see below |
| Type scale | `--text-caption` 11, `--text-footnote` 12, `--text-body` 13, `--text-title` 15, `--text-large` 22 px | macOS sizes; weights 400 / 500 / 600 |
| Fonts | `--font` system stack, `--font-mono` `ui-monospace` for identifiers | no downloads |
| Spacing | `--space-1`..`--space-8` = 2, 4, 8, 12, 16, 20, 24, 32 px | 4 px grid |
| Radius | `--radius-box` 3, `--radius-control` 6, `--radius-row` 8, `--radius-card` 12, `--radius-pill` 999 | |
| Elevation | `--shadow-page`, `--shadow-popover`, `--shadow-sheet`; `--backdrop` behind a sheet | three levels: page, popover, modal sheet |
| Control shadows | `--shadow-control` (selected segment), `--shadow-knob` (switch thumb) | not elevation: they separate a control's moving part |
| Materials | `--material-toolbar`, `--material-sidebar`, `--material-popover`, `--material-sheet` | `backdrop-filter` blur + saturation behind translucent surfaces |
| Sizes | `--toolbar-height` 52, `--sidebar-width` 300, `--control-height` 28, `--control-height-small` 24, `--hairline` 0.5 px | |
| Switch | `--switch-thumb`, `--switch-on-track`, `--switch-on-thumb` | on: ink track, white thumb; inverted in dark mode |
| Loading | `--shimmer` | placeholder sweep while a page renders |
| Motion | `--ease-out`, `--duration-fast` 120 ms, `--duration` 200 ms; springs in `src/motion.ts` | all motion off under `prefers-reduced-motion` |

Entity type colours: names red, email blue, phone green, links orange, IBAN and
bank account indigo, cards purple, birth number pink, company ID teal, address
brown, dates mint, other grey. Only a hue: text on a type colour is never used.

## Components

**Toolbar** (52 px). Left: a back chevron that closes the document, the document
name, a language badge (the code, or *ALL* when every language's rules ran; its
tooltip says whether it was recognised or chosen), and "Not saved" in
`--label-3` while the review has unsaved changes. Centre: **page navigation**,
previous and next arrows around a page field (`--fill`, hairline, centred
tabular figures, "of N" after it; type and Return, Cmd/Ctrl+G focuses it).
Right, in `--fill` control groups: undo and redo (disabled with nothing to do;
the tooltip names the step), zoom (−, fit, +), tools (region tool R, locate L,
preview eye; pressed = accent fill); then open, settings, keyboard shortcuts as
plain icons; *Export Text* (plain text-file icon, Shift+Cmd/Ctrl+E: the labelled text; an icon so the
title keeps its room at the minimum width); *Save Review* (secondary); primary *Export…* (Cmd/Ctrl+E), the
final step. Both exports are disabled while one runs. Controls are 28 px high, 24 px inside a group.

**Sidebar** (300 px, translucent). The **review status** on top (`--fill`,
`--radius-row`): "4 of 10 decided" (weight 600, tabular) with *Next undecided*
as a link on the right, a 4 px progress bar, and one line of what export will do
("11 redacted · 1 kept · 6 hidden removed": figures weight 600, kept in
`--keep`, labels footnote `--label-2`; figures animate). Then the segmented
control *Findings / Hidden*, then a grouped list. Section header: type dot, label, count.
Row: an accent dot while not reviewed (Mail's unread dot), covered text (monospace
for identifiers), meta line (page, source, score), trailing switch under a *Redact*
column label; a drawn region has a round remove button (×, `--danger` on hover)
instead of the switch, since a region is removed rather than kept. A finding in
hidden data (a link, metadata) shows a locked pill *Always removed* (`--fill`,
`--label-2`) instead, and no review dot: export clears it with the hidden item,
so there is nothing to decide.

**Group of repeats.** Identical findings of one type (case and spacing ignored)
share one row: a disclosure chevron (rotates 90° when open), the text with
"×N" in `--label-2` footnote, the pages they are on (and "N kept" when decided
differently), and one switch for all of them. A partly decided group's switch
is *mixed*: thumb in the middle on a `--label-3` track, `aria-checked="mixed"`;
its click redacts every member. Open, the occurrences follow indented by
`--space-6`, each with its own switch. Clicking the row selects the next
occurrence on the page; → and ← open and close it from the keyboard.

**List tools** (above the findings list, footnote size). A search field
(`--fill`, 28 px, magnifier, clear button in a `--label-3` circle; Escape
clears it). Under it one line: the sort menu (arrows icon, a native select
without chrome, weight 500), the *Filter* toggle (`--accent` with a count pill
while filters are on), and "N of M" right-aligned in tabular figures. *Filter*
opens a `--fill` panel inline: *Decision* and *Model score below* as segmented
controls, *Found by* as pill chips (pressed: `--accent-fill`, `--accent` text),
and a *Sections by type* checkbox (disabled for the Type order). While filtered,
a strip offers *Keep N* (secondary) and *Clear filters* (plain); otherwise a
`--fill` hint "N findings scored below 50 %" with a *Show them* link
(`--accent`, weight 600). Boxes outside the filter are drawn at 25 % opacity in
review mode; preview shows the output unchanged.

**Models sheet.** A wide sheet (560 px) from *Manage Models…* on the home
screen. Under the intro, a folder row (`--fill`, folder icon, the models folder
in `--font-mono` footnote cut off with an ellipsis, full path on hover,
*Change…* on the right, disabled while a download runs). Then one section per
feature (`--fill` card; one per name model and one per OCR engine), its state on the right
(*Ready* in `--keep`, otherwise `--label-2`), a footnote line in `--label-2`
saying what the feature is for, each model as a name over a
footnote line (size · licence · languages · source host). A missing Python
package shows a `--warning` line with the install command in `--font-mono`.
*Download <size>* is the primary button; while it runs, a progress bar
(6 px track in `--fill-active`, fill in `--accent`, pill radius) with
"received of total, then checked" replaces it. Features download side by side.

**Page notices.** Above a page: a warning (`--warning` at 16 %, triangle icon)
for a scan OCR did not read, since nothing on it was detected; a quiet note
(`--fill`, `--label-2`, scan icon) for a page OCR read, reminding that OCR can
misread. Same shape for both (`.page-warning`, `.page-note`).

**Hidden tab.** A notice saying everything here is removed; a warning-tone notice
(`--warning` at 12 %) when the file has attachments, whose contents are never
checked. Each kind has a one-line note under its header (what it is, what export
does). A row names its place and the findings it contains; a row with a place on
a page is selectable and outlines the item there (`--accent`, one pulse). Meta text uses `--label-2`: `--label-3` fails AA contrast at 11 px
and is for decoration only. Rows: hover `--fill`, selected `--accent-fill`.
Keyboard: ↑/↓ moves the selection, Space toggles, Return scrolls to it.

**Redaction box** on the page, one per word box of an entity:

| State | Review mode | Preview mode | Meaning |
|---|---|---|---|
| Proposed (pending) | `--type` at 24 %, 1.5 px solid `--type` | opaque `--ink` | will be redacted; not yet looked at |
| Redact (confirmed) | `--type` at 34 %, 1.5 px solid `--type` | opaque `--ink` | will be redacted |
| Keep (rejected) | no fill, 1 px dashed `--type` | nothing drawn | stays in the output |
| Propagated | as its state, dotted outline | as its state | a repeat of other marked text |
| Hover | fill 40 %, 2 px outline, popover | `--ink` at 25 % (peek) | what a click will do |
| Selected | 2.5 px `--accent`, one pulse, drawn above every other box | same; 5 px on a redacted box, whose black hides the stroke's inner half | chosen in the list |
| Drawn region | hatched (`.hatch-line`), 1.5 px `--label-2`, numbered | opaque `--ink`, no number | drawn by the reviewer; a click selects it, Delete removes it, undo takes it back |
| Region number | 18 px pill on the region's top-left corner, `--elevated`, `--shadow-control`, caption weight 600 | hidden | the region's place in drawing order, as its sidebar row ("Region 2") says; renumbered when one is removed |
| Drawing (draft) | `--accent` at 12 %, dashed `--accent` | same | the rectangle being dragged |
| Word selection | `--accent` at 28 %, no outline, one box per line (neighbouring words joined) | not shown | words dragged over or double-clicked, to add as a finding |

**Adding a missed word.** No tool to switch on: in review mode the pointer is
a text cursor over words, a drag across words (starting after 4 px of
movement, so a click still toggles a box) or a double-click on a word selects
them, highlighted as above. The **add popover** (304 px, `--elevated` with
`--material-popover`, `--shadow-popover`, `--radius-card`) opens under the
selection, or above it near the page's end: the selected text (weight 600,
one line, ellipsis), a radio group of type pills (`--fill`, 24 px, a type dot;
checked: the type colour at 18 % with a 1.5 px inset ring of it, weight 600),
then a caption hint ("1–6 type · ↩ add" with `kbd`), *Cancel* (plain) and
*Add* (primary, focused). Keys: 1–6 or arrows pick the type, Return adds,
Escape cancels; the popover stops them reaching the window. A row of added
text shows a quiet remove button (×, as a region's) before its switch, visible
on hover or selection. A **list footer** under the findings (caption,
`--label-2`, hairline above, text-select icon) says how to add a missed word.

**Home** (no document). A 960 px column: a header row (48 px app icon, name,
one line); then two columns, one under 860 px. Left: the **drop area**
(dashed `--separator` border, `--elevated`, as tall as the options beside it,
*Open Document…* primary; while a file is dragged over the window: `--accent`
border on `--accent-fill`, "Drop to open") and *Continue a Saved Review…*
(secondary) under it. Right: a **Detection** card of option rows (label,
one-line note in `--label-2`, control on the right; the language segmented
control, *Auto* first, sits under its note, full width), *Manage Models…* and
*Settings…* as plain buttons under it. A footer: the version and the shortcuts
key. The model's row says why its switch is disabled and what to run.

**Choices under an option** (`.option-choices`, `Choices` in `Home.tsx`: the
OCR engines under *Scanned pages*, the name models under *Names and addresses*
once the catalog has more than one). Shown while the option is on, or when no
choice is ready (so the reasons show). Part of the option's row: no hairline above, indented by `--space-4` past
the row's text, `--space-3` apart, a hairline below. Each choice is a native
radio (`accent-color: --accent`) beside the name (weight 500) and a one-line
description in `--label-2`. One that cannot be used is disabled, its name in
`--label-2`, with a second note saying why (not installed with its command in
`--font-mono`, or model files missing). More than three choices fold: a row
(`--fill`, `--control-height`, a chevron that rotates 90° when open, the group's
name in `--label-2`, the chosen one's name on the right) opens the same radios in
a `--fill` list that scrolls past 220 px, starting at the chosen one.

**Task progress** (`TaskProgress`, while a PDF opens and while it exports). A status line (what is running
now, weight 500; "3 of 12 pages" in `--label-2` on the right when the step
counts pages), a 6 px bar (`--accent` on `--fill-active`, the same as a
download's; while a model loads, a segment sweeps across instead, or a still
dimmed bar under reduced motion), then the step list under a hairline: done
(check, `--keep`), current (spinning loader, `--accent`, label in `--label`),
pending (circle, `--label-3`). **Opening** puts it in an `--elevated` card
(360 px), shown from Python's first progress event until the document opens; a
model step appears only when the model is used, and OCR runs inside *Reading
the pages*. **Exporting** puts it in a sheet without actions (an export cannot
be stopped, and Escape does not hide it), shown from Python's first export
step; there the bar always counts, across the whole export, with re-reading
scans weighted heaviest, and the stages are redacting, hidden data, writing,
checking and re-reading (the last two only when the check runs).

**Drop overlay.** Over an open document while a file is dragged: dashed
`--accent` border on `--accent-fill` below the toolbar, a pill "Drop to open".

**Switch tones.** `redact` (findings): on is `--ink`, not a Tab stop (the list
drives it). `setting` (home options): on is `--accent`, a Tab stop, can be
disabled (40 % opacity).

**Sheet.** Modal, drops from under the toolbar (macOS sheet), backdrop `--backdrop`
below the toolbar only. Icon in a tinted circle (`success` → `--keep`, `warning`,
`danger`), title, body, actions right-aligned with the default last. Escape closes;
focus goes to the action marked `data-default`, otherwise the last one; mark Cancel
when the other choice carries a risk. While a sheet is open, window shortcuts are off.
A sheet without actions shows a running task. Used for export: consent for pages
without a text layer, progress, the leak check's findings, then the result (summary
rows and "Leak check: Passed", "Off", or "Saved with N warnings" in `--warning`;
*Show in Finder* beside *Done*). A text export uses the same leak and result
sheets, worded for the text ("Hidden data left out", a scan's text missing);
it asks no consent and shows no progress sheet.

**Leak findings** (wide `warning` sheet, *Don't Save* default, *Save Anyway*).
Sections in order: left under a box, hidden content still in the file, redacted
text found again; each a semibold title, a footnote saying what it means, and rows
on `--fill` (scrolling past 220 px), hairlines between. A row is the text or what
is left, with where in `--text-caption` `--label-2`; a text found in several places
is one row. A row with a page or a finding is a button (hover `--fill-hover`,
chevron in `--label-3`) that closes the sheet and selects the finding or scrolls
to the page.

**Settings** (wide sheet, *Done*). Sections titled like the home screen's
*Detection*: *Export* (an option card with the leak-check switch, its note saying
what on and off do) and *Models* (the models folder with *Change…*, then *Manage
Models…*). Opened from the home screen, the toolbar's gear, or Cmd/Ctrl+,.

**Toast.** Bottom centre, `--elevated` with blur, icon + one line + a small
dismiss ×; 4 s, 8 s with an action, 7 s for an error, and the time stops while
the pointer or the focus is on it. Errors use `--danger` for the icon only. An
optional action (*Undo*) follows the message as `--accent` text, weight 600;
using it closes the toast.

**Keyboard shortcuts sheet** (wide, *Done*; `?`, the toolbar's keyboard
button, or the home footer's hint). Three sections side by side where they fit
(Document, Deciding, Pages), each a list of action and `kbd` keys with
hairlines between, keys named as the platform names them.

**Buttons.** Primary (accent fill), secondary (`--fill`), plain icon (transparent,
hover `--fill`). 28 px, radius `--radius-control`, focus ring 3 px `--accent` at 40 %.

**Switch.** 32 × 18 px, on = `--ink` track (it means "redact"), off = `--fill-active`;
thumb moves on a spring.
