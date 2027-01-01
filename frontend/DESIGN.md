# Design guideline

How the Referee System looks and behaves, and the rules that keep it that way. It describes the current design; new work follows it, and changes to the design change this file in the same pull request.

**Contents:** [Principles](#principles) · [Brand](#brand) · [Tokens](#tokens) · [Colour and themes](#colour-and-themes) · [Status colours](#status-colours) · [Typography](#typography) · [Layout](#layout) · [Components](#components) · [Navigation and the 5-click rule](#navigation-and-the-5-click-rule) · [Fewer choices](#fewer-choices) · [Swiss conventions](#swiss-conventions) · [Checklist](#checklist) · [Changes](#changes)

## Principles

1. **Clear before clever.** Plain words, familiar controls, one way to do a thing.
2. **One main action per view.** Everything else is secondary or out of sight until needed.
3. **Shallow navigation.** Every option is reachable in at most 5 clicks, through at most one menu level.
4. **The same in both themes.** Light and dark carry the same meaning with the same colours.
5. **Precise and complete.** Three languages, keyboard and screen reader, every state (loading, empty, error) designed.

## Brand

The logo is the _signal cross_: the referee signals of _ippon_ (vertical, Swiss red) and _waza-ari_ (horizontal, referee blue) form a Swiss cross, next to the wordmark "**Swiss**Ref" and the claim "Swiss Referees". The files, colours and rules of use are in [`docs/brand/`](../docs/brand/README.md).

- **In the app:** the mark sits left of the name in the navigation bar, as [`BrandMark`](src/components/BrandMark.tsx). It is decorative (`aria-hidden`); the link is named by the text. Its colours come from the brand tokens and follow the theme.
- **Favicon and app icons** are in [`public/`](public/), linked from [`index.html`](index.html); the tile is ink with thicker bars, so it stays legible at 16 px.
- **E-mails** use the PNGs in [`public/email/`](public/email/), 600 px wide, with the alt text "SwissRef – Swiss Referees". E-mail programs don't show SVG. Every e-mail is sent as plain text with an HTML version that extends the layout [`email/base.html`](../backend/helper/templates/email/base.html), with the same texts (so the same translations); the layout loads the header from `FRONTEND_URL`, so its address stays the same with or without an API domain of its own and older e-mails keep their image.
- **The blue of the logo is `primary`.** In the interface it keeps its meaning from [Status colours](#status-colours).
- **The red of the logo is the accent,** the second colour of the theme, for decoration only: a highlight, a rule, an emphasised heading. It is never an error or a status; errors are `danger`, a cooler crimson.
- **Don't** recolour, stretch or rebuild the logo; use the files in `docs/brand/`.

## Tokens

The design is built on Bootstrap 5.3 ([docs](https://getbootstrap.com/docs/5.3/)). Our own values are named in [`src/styles/_tokens.scss`](src/styles/_tokens.scss); everything else is Bootstrap's.

| Token                       | Value         | Use                                          |
| --------------------------- | ------------- | -------------------------------------------- |
| `$brand-red`                | `#da291c`     | Red of the logo                              |
| `$brand-blue`               | `#0a63ae`     | Blue of the logo                             |
| `$brand-blue-dark`          | `#3d8fd9`     | Blue of the logo on dark backgrounds         |
| `$brand-ink`                | `#15191f`     | Ink of the logo                              |
| `$brand-mark-size`          | `1.75rem`     | Logo mark in the navigation bar              |
| `$accent`                   | `$brand-red`  | Accent colour, decoration only               |
| `$accent-text-dark`         | `#e56960`     | Accent as text in the dark theme             |
| `$blue`                     | `$brand-blue` | Bootstrap derives `primary` from it          |
| `$red`                      | `#d0304f`     | Bootstrap derives `danger` from it           |
| `$body-bg-dark`             | `$brand-ink`  | Page background in the dark theme            |
| `$body-tertiary-bg-dark`    | `#1c2129`     | Bars and footer in the dark theme            |
| `$body-secondary-bg-dark`   | `#272d36`     | Raised areas in the dark theme               |
| `$header-offset`            | `5rem`        | Space for the fixed navigation bar           |
| `$status-card-radius`       | `0.5rem`      | Corners of application cards                 |
| `$status-card-border-width` | `3px`         | Coloured border of application cards         |
| `$application-statuses`     | map           | Colour of each application status, see below |

- **Do** use Bootstrap utilities (`mb-3`, `gap-2`, `text-body-secondary`) and theme variables (`var(--bs-success-bg-subtle)`).
- **Don't** write colours, sizes or spacing as raw values in components or `style={…}`. Add a token if Bootstrap has none.

## Colour and themes

- Two themes, light and dark, set with `data-bs-theme` on `<html>` ([`MainLayout.tsx`](src/layouts/MainLayout.tsx)). The default follows the system setting; the user's choice is kept in the browser and on the profile ([`ThemeToggle.tsx`](src/components/ThemeToggle.tsx)).
- Use only Bootstrap's semantic colours (`primary`, `secondary`, `success`, `info`, `warning`, `danger`) and their theme variables (`-bg-subtle`, `-border-subtle`, `-text-emphasis`). They adapt to the theme by themselves ([Bootstrap colour modes](https://getbootstrap.com/docs/5.3/customize/color-modes/)).
- Surfaces: page `bg-body`, bars and footer `bg-body-tertiary` with a border, cards with Bootstrap's default border. In the dark theme they are shades of the logo's ink instead of Bootstrap's grey.
- The colours come from the logo: `primary` is the referee blue, and the Swiss red is the accent. Bootstrap derives the subtle backgrounds, borders and emphasis text of `primary` for both themes.
- **Accent:** `text-accent`, `bg-accent` (with white text) and `border-accent` ([`main.scss`](src/styles/main.scss)). For decoration only, never for a state, an error or the only main action; as text it is lighter in the dark theme. It is not a Bootstrap variant, so there is no `btn-accent` or `alert-accent`.
- **`danger` is a crimson (`#d0304f`),** cooler than the accent so an error never looks like decoration ([ΔE₀₀](https://en.wikipedia.org/wiki/Color_difference#CIEDE2000) about 13 between them).
- **Exception:** the QR code of the authenticator app keeps a white background (`bg-white`) in both themes, so it scans reliably ([`AuthenticatorApp.tsx`](src/features/Auth/components/SecuritySettings/AuthenticatorApp.tsx)).
- Contrast meets [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/#contrast-minimum): 4.5:1 for text, 3:1 for icons and borders that carry meaning. jsdom can't test it, so check new colours by hand in both themes.

  | Pair                                                  | Contrast |
  | ----------------------------------------------------- | -------- |
  | `primary` text on white · white on a `primary` button | 6.2:1    |
  | `danger` text on white · white on a `danger` button   | 5.0:1    |
  | Accent text on white · white on `bg-accent`           | 4.9:1    |
  | Accent text on the dark page                          | 5.5:1    |
  | Link and `primary` emphasis text on the dark page     | 6.4:1    |
  | `danger` emphasis text on the dark page               | 6.7:1    |
  | Body text on the dark page                            | 13.5:1   |

## Status colours

One meaning per colour, everywhere in the app. Same variant in light and dark; Bootstrap's theme variables adjust the shade.

| Colour           | Meaning               | Used for                                                                                                               |
| ---------------- | --------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `success` green  | Done, confirmed       | Application _participated_, _invited_; attendance recorded; e-mail confirmed; approve; event _active_                  |
| `info` cyan      | Chosen, informational | Application _selected_; passkey; informational notes; event _preview_                                                  |
| `primary` blue   | Waiting, in progress  | Application _applied_; main actions                                                                                    |
| `warning` yellow | Needs attention       | Application _declined_; attendance missing; e-mail unconfirmed                                                         |
| `danger` red     | Problem, irreversible | Application _no-show_; errors; delete; count of accounts waiting for approval; event _deleted_                         |
| `secondary` grey | Inactive, closed      | Application _not selected_, _cancelled_ (title struck through); event _hidden_, _archived_; user _inactive_, _deleted_ |

Rules:

- **Colour is never the only signal.** Pair it with text and, for states, an icon (see `ATTENDANCE_STATE` in [`PastEvents.ts`](src/features/Events/utils/PastEvents.ts)).
- **Badges on `warning` and `info` use dark text** (`text="dark"`), as [`StatusBadge.tsx`](src/components/StatusBadge.tsx) does.
- **A new application status** is added in `APPLICATION_STATUS` ([`Application.ts`](src/features/Events/utils/Application.ts)) and in `$application-statuses` ([`_tokens.scss`](src/styles/_tokens.scss)); the card styles follow from the map.
- Don't introduce a seventh status colour. If a state fits none of the six, it probably needs text, not colour.
- **Neutral chips** carry no status: a count or a label such as "not invited" is a `Badge` with `bg="body-tertiary"` and `className="border text-body fw-normal"` ([`AttendanceStep.tsx`](src/features/Grades/components/AttendanceStep.tsx)). A chip is not a seventh status colour; don't use it for a state.

## Typography

- Bootstrap's system font stack; no web fonts. The wordmark of the logo is Inter Display, converted to outlines; it is not a font of the interface.
- One `h1` per page, the page title (the browser title comes from [`usePageTitle.ts`](src/layouts/usePageTitle.ts)), then `h2` for sections and card titles, `h3` for sub-sections. Don't skip levels.
- The `h1` is shown in the error, forbidden and not-found states too, so the user always knows where they are.
- Sentence case for titles, buttons and labels ("Add competition day", not "Add Competition Day"). No text in capitals, except language codes.
- Emphasis with `fw-semibold`; secondary text with `text-body-secondary` or `small`.

## Layout

- Fixed navigation bar on top, content in a Bootstrap `container`, footer at the bottom ([`MainLayout.tsx`](src/layouts/MainLayout.tsx)).
- Mobile first. The navigation collapses below `lg`; forms are one column on phones.
- Tables with many columns, such as the user list, keep the main columns below `lg`: the rest of a row is shown with a _Details_ button in the row, and the row's actions are folded into one menu (⋮).
- Spacing from Bootstrap's scale only (`1`–`5`): `gap-2` between buttons, `mb-3` between fields, `mb-4` / `mt-4` between sections.
- Cards are the main container for a unit of content (an event, a competition, a profile section).

## Components

Use the existing component before writing a new one. At most 5 variants each.

| Component                                                                                              | Purpose                                                         | Variants / rules                                                                                                                                                                                   |
| ------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Button                                                                                                 | Start an action                                                 | `primary` (the one main action), `outline-primary` (other actions), `outline-secondary` / `secondary` (cancel, back, reset), `outline-danger` → `danger` (delete, then confirm), `link` (in text)  |
| [`SubmitButton`](src/components/SubmitButton.tsx)                                                      | Submit a form                                                   | Shows a spinner while busy and ignores further clicks; keeps focus                                                                                                                                 |
| Badge / [`StatusBadge`](src/components/StatusBadge.tsx)                                                | Show a status or a count                                        | Status colours above; counts as `rounded-pill`; neutral chip `bg="body-tertiary"` for counts and labels without a status                                                                           |
| Alert                                                                                                  | Tell about the page's state                                     | `danger` errors, `warning` attention, `success` done, `info` / `secondary` notes. Form errors as a summary with `data-error-summary`, focused by [`useFocusOnError`](src/hooks/useFocusOnError.ts) |
| Toast                                                                                                  | Confirm an action done in the background                        | `success`, `warning`; closes after 10 s ([`MainLayout.tsx`](src/layouts/MainLayout.tsx))                                                                                                           |
| Card / [`CollapsibleCard`](src/components/CollapsibleCard.tsx)                                         | Group content                                                   | Collapsible for optional or long content                                                                                                                                                           |
| Modal / [`ConfirmModal`](src/components/ConfirmModal.tsx) via [`useConfirm`](src/hooks/useConfirm.tsx) | Focused task or confirmation                                    | Cancel left (`secondary`), action right, as everywhere                                                                                                                                             |
| [`FormField`](src/components/FormField.tsx)                                                            | Label, input, help and error                                    | Required fields marked with `*`                                                                                                                                                                    |
| Tabs                                                                                                   | Switch between views of one list                                | At most 4 tabs                                                                                                                                                                                     |
| [`LoadingIndicator`](src/components/LoadingIndicator.tsx)                                              | Data is loading                                                 | Every query shows loading, empty and error                                                                                                                                                         |
| [`MultiSelectDropdown`](src/components/MultiSelectDropdown.tsx)                                        | Pick several options                                            | One pattern everywhere: a search field (combobox) above a listbox of options; arrow keys move, Enter picks, ticked options are selected, the menu stays open                                       |
| [`SearchSelect`](src/components/SearchSelect.tsx)                                                      | Choose one option from a long list, such as a referee or a user | The same pattern as `MultiSelectDropdown`, for one option: choosing closes the menu and returns the focus to the field. The search ignores case and accents                                        |
| [`CopyButton`](src/components/CopyButton.tsx)                                                          | Copy a value                                                    | Confirms the copy                                                                                                                                                                                  |
| [`RatingSlider`](src/features/Feedback/components/RatingSlider.tsx)                                    | Rate on a scale of named positions                              | Unrated: grey, dashed, no handle. Rated: blue border, handle, _Clear_. ▲ marks the best position. Each name sits under its mark; on phones on two lines                                            |
| Icons                                                                                                  | Support a label                                                 | [Bootstrap Icons](https://icons.getbootstrap.com/), `aria-hidden="true"`; an icon-only control has a `visually-hidden` label                                                                       |

## Navigation and the 5-click rule

**Rule:** from the start page, every screen and every control is reachable in at most **5 clicks**. The final _Save_ or _Confirm_ is not counted. On a phone, opening the collapsed menu adds one click.

How the structure keeps it short:

- The top bar has at most 5 entries, plus language, theme and the account menu ([`Header.tsx`](src/components/Header.tsx)).
- At most one level of dropdown menus. No nested menus.
- Actions on an item sit on the item's page or card, not in the top bar.
- At most one modal at a time; the re-authentication modal is the only one that may open over another.
- Destructive actions need exactly one confirmation.
- The active page is marked in the bar (`aria-current="page"`).

Click map (desktop, logged in, starting on _Overview_, the start page after login). Paths use the labels of the interface ([`src/locales/en/`](src/locales/en/)); a button on the event page is there only for those who may use it.

| Clicks | Where                                                                    | Path                                                                                                                |
| ------ | ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------- |
| 0      | Overview                                                                 | Start page                                                                                                          |
| 1      | Upcoming events                                                          | _All upcoming events_ (or _Events_ menu → _Upcoming_, 2 clicks)                                                     |
| 1      | Event, attendance or invitation shown on the overview · Pending accounts | Overview → item                                                                                                     |
| 1–2    | Language · Theme                                                         | Language menu → language · Theme button                                                                             |
| 2      | Event                                                                    | _All upcoming events_ → _Open event_                                                                                |
| 2      | Past events · Search events · New event                                  | _Events_ menu → _Past_ · _Search_ · _New_                                                                           |
| 2      | Profile · My applications · Grades and exams · Security · Log out        | Account menu → item                                                                                                 |
| 2      | All users · Add user · Pending accounts                                  | _Users_ menu → item                                                                                                 |
| 1      | Ranking                                                                  | _Ranking_ (top bar)                                                                                                 |
| 2      | Ranking by event (group _Detailed Ranking Viewer_)                       | _Ranking_ → _By event_ tab                                                                                          |
| 2      | Assign referees to several competitions (picker)                         | _Admin_ menu → _Assign referees_ (for invitors and staff)                                                           |
| 2      | Items of the shop · Manage catalogue                                     | _Shop_ menu → _Items_ · _Manage catalogue_                                                                          |
| 2      | Stock of the shop                                                        | _Shop_ menu → _Stock_                                                                                               |
| 2      | Basket · My orders of the shop                                           | _Shop_ menu → _Basket_ · _My orders_                                                                                |
| 2      | Process orders of the shop                                               | _Shop_ menu → _Process orders_                                                                                      |
| 3      | Book a delivery · Correct the stock · Minimum of a size                  | _Shop_ menu → _Stock_ → _Book delivery_ · _Correct stock_ · size                                                    |
| 3      | Item of the shop                                                         | _Shop_ menu → _Items_ → item                                                                                        |
| 4      | Add an item to the basket · Cancel an order or item                      | _Shop_ menu → _Items_ → item → _Add to basket_ · _My orders_ → cancel                                               |
| 3      | Start, hand over or cancel an order · Export made-to-order goods         | _Shop_ menu → _Process orders_ → order · _Stock_ → _Export made to order_                                           |
| 3      | Mark a collection event · Packing list · Choose where to collect         | _Events_ → event → _Shop pick-up_ · _Shop_ menu → _Process orders_ · _My orders_                                    |
| 3      | Invoice orders: export and mark as invoiced                              | _Shop_ menu → _Invoices_                                                                                            |
| 3      | Invitations of the chosen competitions (overview)                        | _Admin_ menu → _Assign referees_ → grid → _Save selection_ / _To the invitations_                                   |
| 3      | Assignment grid                                                          | _Admin_ menu → _Assign referees_ → choose competitions → _Continue_                                                 |
| 2      | Exams (list, filters)                                                    | _Admin_ menu → _Exams_ (for those who may see exams)                                                                |
| 2      | Grades (list, filters)                                                   | _Admin_ menu → _Grades_                                                                                             |
| 3      | Grade with its notes                                                     | _Admin_ menu → _Grades_ → date of a grade                                                                           |
| 3      | New exam · Exam with its change log                                      | _Admin_ menu → _Exams_ → _New exam_ · date of an exam                                                               |
| 3      | Contest feedback (from the day of the competition)                       | Event → button (_Contest feedback_ per competition day)                                                             |
| 3      | Read, edit or delete contest feedback                                    | Event → _Contest feedback_ (card) → entry; own: account menu → _Grades and exams_ → _Contest feedback_ at its event |
| 3      | Applications overview · Edit event · Invitation                          | Event → button (_Invitation_ per competition day)                                                                   |
| 3      | Attendance and grades                                                    | _Events_ menu → _Past_ → _Attendance and grades_                                                                    |
| 3      | Event that has started                                                   | _Events_ menu → _Past_ → _Open event_                                                                               |
| 3      | Edit or delete a user · Approve an account                               | _Users_ menu → page → button (below `lg`: → ⋮ menu → item, one click more)                                          |
| 3      | Add a key · Set up an authenticator app                                  | Account menu → _Security_ → _Add key_ · _Set up_                                                                    |
| 4      | Grades                                                                   | _Events_ menu → _Past_ → _Attendance and grades_ → _Save and continue to grades_                                    |
| 3      | New item of the shop · Edit an item · Add or edit a category             | _Shop_ menu → _Manage catalogue_ → _New item_ · item · _Categories_ → category                                      |
| 5      | Change an application's status                                           | Event → _Edit_ → _Remove_ → _Set to cancelled_ · _Set to declined_                                                  |
| 5      | Notes on a grade                                                         | … → _Save and continue to grades_ → _Notes_                                                                         |

An event leaves _Upcoming events_ when it starts, so the attendance and the grades are reached through _Past events_. _Past events_ opens on _My open attendance_ when the user has any; another tab adds one click.

The deepest path is 5 clicks on a desktop (notes on a grade) and 6 on a phone. One path breaks the rule: changing an application's status once the event has started takes 6 clicks (_Events_ menu → _Past_ → _Open event_ → _Edit_ → _Remove_ → status). A new screen that needs more is a sign to put it closer to where it is used.

## Fewer choices

- **Show only what the user may do.** Pages and actions without permission are left out, not disabled (as the _Users_ menu does).
- **Show what's needed now, reveal the rest.** Optional details in collapsible cards, rarely used actions in the item's menu.
- **Good defaults.** Pre-fill and pre-select what most users choose.
- **One main button.** If two actions look equally important, one of them isn't. In a list of cards, it applies per card: each competition day has its own _Apply_, each past competition its own _Attendance and grades_.
- **Button order.** Cancel or back on the left, the main action on the right; everywhere, not only in modals.
- **Every save confirms visibly,** with a toast or a visible change of state, such as a new status badge.
- **No settings for what the design can decide.**

## Swiss conventions

- **Languages:** English, German and French. Every text in all three ([`src/locales/`](src/locales/)). German in Swiss spelling, with "ss" instead of "ß" and "du"; French with "vous" ([Federal Chancellery, _Rechtschreibleitfaden_](https://www.bk.admin.ch/dam/bk/de/dokumente/sprachdienste/sprachdienst_de/rechtschreibleitfaden-2017.pdf.download.pdf/rechtschreibleitfaden-2017.pdf)). User content stays as written.
- **Locales:** `de-CH`, `fr-CH`, `en-GB` ([`src/i18n/index.ts`](src/i18n/index.ts)). Format dates, times and numbers with `Intl` and `locale()`, never by hand.
- **Dates:** through [`helper.ts`](src/lib/helper.ts) (`formatDate`, `formattedDateRange`, `extractDay`, `extractTime`). `de-CH` shows `30.11.2026`, times are 24-hour (`14:30`). Dates are entered with `DateField` (`DateTimeField` with a time), never a native date field, which would show the browser's format.
- **Numbers and money:** `Intl.NumberFormat(locale())`; in `de-CH` thousands are grouped with an apostrophe (`1’250`, [CLDR](https://cldr.unicode.org/)). Amounts as `CHF 1’250.00`.
- **Names:** first name then last name.

## Checklist

For every pull request that changes the interface:

- [ ] Uses tokens, Bootstrap utilities and existing components; no raw colours or sizes.
- [ ] Looks right and has enough contrast in the light and the dark theme.
- [ ] Status colours follow the table, with text or an icon as well.
- [ ] Works with the keyboard alone; focus visible; `expectNoAxeViolations()` in the page's test.
- [ ] All texts in English, German and French.
- [ ] Loading, empty and error states shown, each with the page's `h1`.
- [ ] Cancel or back on the left, the main action on the right; every save confirms visibly.
- [ ] Every new option within 5 clicks, at most one menu level; the click map updated.
- [ ] Works on a phone.

## Changes

- **2027-01** — _Grades and exams_: one's own contest feedback sits with its event, next to the grade, instead of in a card of its own.
- **2027-01** — The ranking is shown to the groups _Ranking Viewer_ and _Detailed Ranking Viewer_ only; without them the top bar has no entry and the page says it may not be viewed.
- **2027-01** — _Ranking_ in the top bar: a compact list for everyone and a table by event (a tab) for the admins, observers and viewers of a category, with fixed left columns and columns coloured by category.
- **2027-01** — Contest feedback: above 8 referees, one `SearchSelect` replaces the buttons; the slider names sit under their marks.
- **2027-01** — Contest feedback is read in a card that starts closed, shown once there are entries: on the event page, the grading step and the grade page. _Edit_ opens the feedback form with the entry; _Delete_ asks first.
- **2027-01** — _Contest feedback_ per competition day, made for the phone: one page with the referee as chips, the contest (entered by hand), seven rating sliders, a comment and a _Save feedback_ button that stays at the bottom. What can't be sent is kept on the device and sent later.
  The maintainers own this guideline. Change it in the same pull request as the code it describes.

- **2026-12** — _Admin_ menu with _Assign referees_: choose competitions (by day and event), then a grid with the referees in rows and the competitions in columns. Cells carry a word as well as a colour (applied, picked, invited); a row is green with one pick and amber with several, the warning sits behind a `!` button (title, and a dialog with the details on click). A competition whose invitation was sent has a green column and changes only with Shift and click. After saving, an overview lists each competition with its picks and the state of its invitation (not invited, draft, sent) and a button to its invitation page. Rows and columns can be hidden (the picks stay) and the add-referee fields and the explanations sit below the grid.
- **2026-12** — _Admin_ menu with _Grades_: all grades in a table with filters, the latest first, a click on a row opens the grade in the compact `GradeSummary` layout. Shown to every logged-in user, as grades may be read by all.
- **2026-12** — _Admin_ menu with _Exams_: the list of examinations (a table with filters, the latest first), a form to record one and a page per exam in cards (summary with the result, grade and notes, place) with its change log. Shown only to those who may see exams.
- **2026-12** — Profile and _Security_: every section is a `CollapsibleCard` that starts open. The account approvals, e-mail reminders and push notifications of the profile are one _Notifications_ card, with an `h3` subheading per group and one _Edit_ for all of them.
- **2026-12** — User list on screens below `lg`: contact, birthday and address behind a _Details_ button per row, the actions (edit, deactivate, delete) in one menu; the buttons stay on large screens.
- **2026-12** — Grades: one compact, read-only layout everywhere a grade is shown (`GradeSummary`: _Grades and exams_, the grades of an event, the grade of an application). The grade shows only when there is one, the notes side by side; the personal and the administrative note are added or edited in a modal.
- **2026-12** — _Overview_ as the start page after login (was _Upcoming events_): what is due, the user's upcoming invitations and last participation, upcoming birthdays and the competitions still looking for referees. Click map updated; _Upcoming events_ is one click away through _All upcoming events_.
- **2026-12** — _Grades and exams_ in the account menu: the grades and the examinations moved from the profile to a page of their own, with a search and filters by kind and year.
- **2026-12** — `SearchSelect`: a searchable dropdown to choose one referee or user, in the invitation and the attendance (was a plain select). The search of `MultiSelectDropdown` ignores accents too.
- **2026-12** — `MultiSelectDropdown`: one pattern for its menu everywhere, a search combobox controlling a listbox of options to pick several from, picked with the arrow keys and Enter (was menu items without a menu).
- **2026-12** — Event statuses: colours and icons in `EVENT_STATUS` ([`EventSearch.ts`](src/features/Events/utils/EventSearch.ts)); _Search_ in the _Events_ menu for those who may delete events.
- **2026-12** — Logo and brand: the signal cross, the wordmark "SwissRef" and the claim "Swiss Referees", with the assets in `docs/brand/`, a favicon set and e-mail images. Theme colours from the logo: `primary` the referee blue `#0a63ae` (was `#0072bc`), the Swiss red `#da291c` as a decorative accent with its own utilities, dark-theme surfaces in its ink. `danger` a crimson `#d0304f` (was Bootstrap's `#dc3545`), told apart from the accent and with more contrast. New section [Brand](#brand); brand tokens added.
- **2026-12** — Click map matched to the app: real labels, _Past_ and _New_ inside the _Events_ menu, attendance and grades through _Past events_, the status of an application through _Edit_ → _Remove_. Documented exceptions: one main button per card in a list, the neutral chip badge, the white background of the QR code. New rules: button order everywhere, the `h1` in error states, every save confirms visibly. `$blue` written as in `_tokens.scss`.
- **2026-11** — First version, written from the existing design; design tokens added in `_tokens.scss`.
