# Changelog

All notable changes to SwissRef are listed here. Versions follow [Semantic Versioning](https://semver.org); the backend writes pre-releases in the form of [PEP 440](https://peps.python.org/pep-0440/) (`0.2.0a1` for `0.2.0-alpha.1`).

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Fixed

- **My events switch:** the _My events_ switch of the upcoming events page sits above the search field instead of beside the event list.

## [0.6.0-alpha.1] - 2026-12-17

The fifth alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Back button on the event page:** the event page has a _Back_ button that returns to the page the user came from, such as the upcoming or past events or the event search, with the search, tab and filter as they were and the same scroll position. The lists keep them in the URL (`?q=`, `tab`, and the filter fields). Without a page to go back to, e.g. after opening a link directly, the button goes to the upcoming events.
- **Permission to apply:** applying for competitions takes the new permission _Can apply for competitions_ (`competition.apply_competition`) besides a member group of one of the competition's categories. The member groups of all categories have it (existing ones get it with a migration, new categories' groups too), so everyone who may apply today still may. Users who may only view competitions can be left without it; they no longer see the apply button. `GET /api/events/` and the competition endpoints return `can_apply`.
- **E-mail form:** users with the new permission _Can send e-mails to users_ (`accounts.send_email`) find _Send e-mail_ in the Admin menu. The admin and observer groups of every category have it (existing ones get it with a migration), superusers always, and it can be given to other users and groups in the admin; being a staff member is not enough. The endpoints check it as well. They write an e-mail to users picked one by one, to all members of a user group, optionally only those whose current (highest) license is the one chosen, and to further addresses; single users can be removed from the list again. Each recipient gets their own e-mail, so nobody sees the others' addresses, with a line naming the sender, and answers go to the sender. Users who are deactivated, deleted, hidden or without an address are not offered. At most 500 recipients. The e-mail is not saved: it is handed to the background mail job (`send_plain_mail`, which now takes the reply address), so the audit log has nothing to record. `GET /api/mail/options/`, `GET /api/mail/users/?groups=&licenses=` and `POST /api/mail/`.
- **Error log:** unexpected errors of requests under `/api/` and `/_allauth/` are recorded for staff members: when it happened, the endpoint, the payload (query and body, without passwords, tokens, codes, IBANs and other secrets), the error stack and the user who made the call. The System menu has a new _Error log_ page with a search, filters by state and time, 20 errors per page with a button for older ones, and a state of unread or read. The list filters the loaded errors in the browser at once and, when fewer than three show, asks the server for matching ones in the background. Payload and stack are only on the page of an error, which has its own link to share and a back button. A staff member marks an error as read once; it records who and when, nobody else can mark it again, and it stays readable. `GET /api/errors/` (paged), `GET /api/errors/<id>/`, `POST /api/errors/<id>/read/`. The errors are not part of the audit log.
- **Expenses of an event:** the invitors, head referees and admins enter the expenses of all referees from a new button in the expense form: a row for each referee with travel, meals, accommodation and an amount for each competition day they are present on (days they are not on stay greyed out). A column is filled for everyone at once and can be locked, so that the referees cannot change it. The form is then filled with the amounts: zero shows as a dash, accommodation and meals share one column, and the PDF leaves out columns without any amount (the XLSX keeps them all); the addresses and bank details of the referees are included only if asked for. A split divides the grand total, rounded to half a franc per share, and adds lines for who paid, the date and a signature as a receipt. The head referee asks the referees to confirm: they get a task on the dashboard and an opt-in notification (push or e-mail), may be asked for a missing IBAN, and confirm or change the amounts that are not locked; a change needs the head referee's confirmation before the row is locked. Everyone who may enter the expenses sees their history. `GET/PUT /api/events/<id>/expenses/`, `POST .../request/`, `GET/PATCH .../mine/`, `POST .../mine/confirm/`, `POST .../<referee>/confirm/` and `.../reopen/`, `GET .../log/`.

### Changed

- **Permissions for the operations pages:** the audit log, the error log and the background job pages take the permissions `audit.view_logentry`, `errorlog.view_errorlog` (reading), `errorlog.change_errorlog` (marking an error as read) and the new `errorlog.manage_tasks` (_Can see and run the background jobs_) instead of the staff flag. The _Commission_ group holds them (migrations in `audit` and `errorlog`), so staff members keep their access. The pages and menu entries of the frontend follow the permissions of the user (`permissions` of the profile) instead of `is_staff`: the system menu, the audit log, the error log, the job pages, the tab with the attendance of all competitions (`competition.grade_all_events`) and deleting an application from the database (`competition.purge_application`).
- **Permissions for user management:** deactivating and reactivating users, resetting their login security, assigning them to groups (together with `auth.change_user`) and seeing and changing their full profiles (IBAN) take the new permissions `accounts.deactivate_user`, `accounts.reset_security`, `accounts.assign_groups` and `accounts.view_full_profiles`, and seeing all examinations takes `referee.view_all_examinations`, instead of the staff flag. The _Commission_ group holds them (migrations), so staff members keep their rights; superusers have them anyway. Deactivating users no longer fails for a superuser who is not staff.
- **Commission group:** acting in every category no longer comes from the staff flag. The new group _Commission_ holds the permissions on events, competitions and addresses, and the new permissions _Can act in all categories_ (`competition.manage_all_categories`), _Can invite for any competition_ (`competition.invite_any_competition`), _Can grade and confirm attendance at any event_ (`competition.grade_all_events`), _Can change grades and exams after the edit window_ (`competition.edit_locked_records`) and _Can delete applications from the database_ (`competition.purge_application`). A migration adds every current staff member to the group, so they keep their rights; a user newly marked as staff has to be added to the group (or given the permissions) to get them. The admins of a category still act only in their categories, and superusers can do everything. The scope of a category admin stays the category's admin group: the model permission comes from the group, the check of the event's categories from the category.
- **Why applying is not possible:** the apply button stays visible and is greyed out when the user cannot apply for a competition, with the reason below it: no permission to apply, not a member of the competition's category, a license below the minimum, or the registration period (it opens on …, it closed on …, or it is switched off). Competitions return `apply_blocked` (`permission`, `category` or `license`); `can_apply` is false for the first two. A referee who withdrew an application can apply again while registration is open; the withdrawn application is applied again instead of a second one being created.
- **My events in the upcoming events:** the list of upcoming events shows by default only the user's own events: those with a category the user is a member, administrator or observer of (`in_my_categories` of the event), events with an active application, and events the user manages or invites for. The license and the registration period do not matter. A switch above the list (_My events_, kept in the URL as `?all=1`) shows all events.
- **Grades list, faster filters:** the grades list loads the 100 latest grades and filters them in the browser; only when fewer than 3 match, the server is asked in the background for the matching grades. A button loads the next 100 (disabled with a hint once there are no more). `GET /api/grades/` returns at most 100 grades per page (#196).
- **Exams list, faster filters:** the exams list loads the 50 latest exams and filters them in the browser; only when fewer than 3 loaded exams match, the server is asked in the background and the answer is added. A button at the bottom loads the next 50, and is off, with a hint, when there are no more. `GET /api/examinations/` returns at most 50 exams per page (#198).

### Fixed

- **Background mail and notifications:** e-mails of the background tasks (invitations, the accommodation list, plain mails, push notifications) go out one at a time, so one address that fails no longer loses the others, and the task tries again, up to five times with a longer wait each time, for those that failed only. Tasks have a time limit of 10 minutes. The digest of new registrations for the approvers who want it at once is written in the background instead of in the request that confirms the address, and turning on the calendar feed builds it in the background. Events and competitions have an index on their start. The unused `competition.tasks.send_mails` task is gone.
- **One log entry per object and call:** assigning referees to a competition with a draft, saving and sending an invitation in one step, and changing an application's status no longer write the same application or invitation twice to the audit log (and no longer log a status that was never kept). The event form does not save days that did not change, which also stops them from rebuilding the calendar feeds. Saving the attendance and the grades looks up the grades, exams and attendance once for all referees, and the invitation changes its rows in bulk. `audit.bulk_delete` deletes many objects with one entry each.
- **Audit log:** saving a form without changes no longer logs dates as changed (the same moment in another time zone counted as a change, so every save of the event form logged the event and all its days). Background tasks run in a transaction, so a change and its log entry are saved together or not at all. Saving an audited object looks up the names of foreign keys only for those that changed, which takes about a third fewer queries.
- **Notifications in the background:** the push and e-mail notifications for new invitations, changed application statuses and accounts awaiting approval are looked up and built by the background worker once the change is saved, no longer within the request.

### Security

- **No error details for users:** an unexpected error in the API now always answers with a generic message, whichever view raised it, and the details go to the error log instead of the server log only. Only errors raised as `UserFacingError` (the refused steps of the expense confirmation) show their own short, translated message.

## [0.5.0-alpha.1] - 2026-12-14

The fourth alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Assigning referees to several competitions:** the Admin menu has _Assign referees_ (for staff members and invitors). Choose competitions of one or several events, then a grid shows the referees who applied or are assigned in rows and the competitions in columns, with who applied, who is picked and who is invited. A referee picked more than once is marked with a warning (details on hover or click). Referees and whole user groups can be added, rows and columns hidden (the picks stay), and competitions with enough referees hidden in one click. A competition whose invitation was sent changes only with Shift and click. Saving selects the referees and sends nothing; an overview then shows for each competition how many referees are picked and whether its invitation is not started, a draft or sent, with a button to its invitation page, which continues from the picks. `GET /api/competition/assignment/options/` (#14).
- **Assigning several competitions at once (backend):** `GET /api/competition/assignment/?competitions=1,2,3` returns the grid of referees and competitions with each referee's applications, picks, sent invitations and overlapping appointments outside the grid; `PUT` saves the picks per competition. Picked referees become selected, nothing is sent, and a competition with a draft or sent invitation gets the change in its draft. `GET /api/competition/assignment/competitions/` lists the competitions the user may invite for on a day (#14).
- **Travel groups in invitations:** the invitor can set up travel groups (carpools, G1 to Gn) and put the invited referees into them. The e-mail marks each referee with their group and lists the members of each group. The referee table shows each referee's postal code and city on larger screens and can be sorted by every column. The e-mail leaves out addresses, since users may hide them (#129).
- **Grades under the Admin menu:** the Admin menu lists all grades, the latest first, with the referee, the event or exam, the grade and who entered it, and filters by name, kind (event or exam), with or without a grade, and date. A click on a row opens the grade with its notes, which are read and changed by the same people as before; who may read, add and change grades does not change. `GET /api/grades/` (paged).
- **Exams under the Admin menu:** a new Admin menu lists the examinations, the latest first, with the candidate, license, result, grade, chief examiner and event, and filters by name, license, result and date. Staff members see all exams, examiners those of their licenses (levels) and category admins those of their region (candidates in the category's member group, and exams taken at its competitions), read only. Examiners with the add permission record exams from a form, optionally with a grade and notes and the event it was taken at, whose address the exam takes. Those who record exams change them from the exam's page, at any time (the change log shows who changed what), including the grade and its notes: `PATCH /api/examinations/` with the exam's `id`. Each exam has a page with its change log for staff members, and a click on a row of the list opens it (#133).
- **Audit log (backend foundation):** an `audit` app records changes to chosen models with the user, the time, the source and the changed values, in the same transaction as the change. Entries are immutable (on PostgreSQL the database enforces it) and can be read by staff members at `/api/log/` with filters. No model is logged yet; the entity groups follow in separate changes (#143 to #147), the interface last. See `docs/audit-log.md`.
- **Audit log for users:** changes to users (including their groups), referee profiles and accounts are recorded. Deleting and restoring an account show as such. Anonymising an account removes its log entries and leaves one entry saying when it happened; registrations that expire or are replaced leave nothing in the log (#143).
- **Audit log for events:** changes to events and competitions are recorded, including archiving, deleting and restoring an event, and the categories of a competition. Competitions also show on their event (#144).
- **Audit log for locations and addresses:** changes to locations and addresses are recorded. The log of an address goes when the address is deleted, which includes the personal address of an anonymised referee (#145).
- **Audit log for grades and exams:** changes to grades and exams are recorded and show on the referee, including deleting and restoring them. The personal note of a grade is not logged, since only the referee may read it. Anonymising a referee removes their grades and exams from the log (#146).
- **Audit log for invitations and accommodation requests:** changes to invitations, to who is invited with which role, and to accommodation requests are recorded. They show on the competition and on the event. Saving an invitation changes only the referees who were added, removed or got another role. Anonymising a referee removes the log of their invitations and requests (#147).
- **Audit log for applications:** applications and the accommodation offers of an event are recorded too. Applications show their status changes and appear on the competition, offers on the event. Anonymising a referee removes the log of their applications (#141).
- **Change log in the app:** staff members see the change log on the page of an event, on the invitation page of a competition and in the window to edit a user. It starts collapsed, loads the last 20 changes when opened, shows older ones on request, and can be filtered by action, source, kind of object and date. Grades, exams and the personal address of a user now show on the user (#141).
- **Worker page:** staff members find two pages in a new System menu: scheduled jobs and job history. The first shows the periodic tasks of the background worker with their schedule and last run, can switch them on or off and run one now, the second lists the runs of all tasks, filtered by state, task name and date, with the result or error of each (#142).
- **Expense form:** the invitors, head referees and admins of an event download a form for the referees' costs as a PDF to print or an XLSX file to edit. It lists the referees by role with their address, columns for travel, accommodation and meals and for the referee expenses of each competition day (greyed out for days they are not invited to), a total and a signature, and optionally their bank details. Until the attendance is recorded it lists everyone invited; afterwards those who attended. It is on the details page of the event.
- **Category filter on the assignment page:** the competition picker has a category filter, which lists the categories of the competitions on offer and shows only the competitions of the chosen one. The days offered follow the category. It filters the competitions already loaded, so it takes no further requests.

### Changed

- **Referee table in invitations:** the invitation page shows each referee's licenses and can sort and filter the referees (#157).
- **Notifications in the profile:** the profile lists the notifications as ticked items (#156).
- **Admin sign-in:** the sign-in pages of the admin area are styled like the app (#182).
- **Grade API:** the grade API is split into endpoints for a referee's own grades, for admins and for everyone else, and each user gets only the fields they may see (#173).
- **Production stack:** the production containers rotate their logs, have healthchecks for the Celery worker and beat, run with a read-only root file system (Django) and no-new-privileges, and the Postgres and Valkey images are pinned by digest. The development stack publishes its web ports on 127.0.0.1 only and no longer sets fixed container names.

### Removed

- **Production stack:** flower is removed from the production stack, together with `FLOWER_BASIC_AUTH`; the background worker is monitored in the app.

### Fixed

- **Assignment competitions:** `GET /api/competition/assignment/competitions/` loaded the whole referee grid and queried per competition, which took several seconds with many competitions. It now takes a constant number of queries, decides in the database which competitions the user may invite for, and lists by default only the competitions of the next 30 days; `?start=` and `?end=` (YYYY-MM-DD) narrow the days, and the competition picker has a start and an end date. The picker gets only the details of the competitions and when their invitation was sent; the counts of the grid are loaded for the chosen competitions only, at most 10 (`GET` and `PUT /api/competition/assignment/`).
- **Assignment grid and options:** `GET /api/competition/assignment/` took about 8 queries per competition (picks, invitations and overlapping appointments one by one) and `GET /api/competition/assignment/options/` one query per user group. Both now take a constant number of queries.
- **Invitations:** saving an invitation and marking it as sent take a constant number of queries (#186, #187).
- **Audit log:** the labels keep their capitals (#185).
- **Calendar feed:** errors of the calendar feed are answered in plain text (#188).

### Security

- **Registration does not reveal addresses:** registering with an address that already has an account no longer says that it is in use. The form gives the same answer as for a new registration, and the owner of the address gets an e-mail that says they already have an account, with their username and the login link (nothing is sent to registrations still waiting for approval).
- **Plain API errors:** every error under `/api/` and `/_allauth/` is short JSON with a generic message: unknown paths (404), server errors (500), failed CSRF checks and malformed requests no longer return HTML pages, and a missing object no longer names its model. The API renders JSON only (the browsable API remains in local development), answers every `Accept` header with JSON, refuses `OPTIONS` (it described the serializers' fields) and no longer quotes the JSON parser's message.

## [0.4.0-alpha.1] - 2026-12-13

The third alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Calendar feed:** referees can subscribe to their events in their calendar app with a personal URL, turned on in their profile; invitations show as busy, selected applications as tentative and other applications as free.
- **Accommodation:** events can offer accommodation; referees choose an offer, or none, with their first application for the event, and the invitation page shows their choice. Admins and invitors get the requests of the invited referees as a CSV file or by e-mail.
- **Overlapping invitations:** saving or sending an invitation warns when invited referees are already selected for, invited to or took part in another competition at the same time, lists them with those appointments, and goes ahead only once the invitor confirms.

### Changed

- SwissRef is now licensed under the GNU Affero General Public License v3.
- The repository is renamed to SwissRef, and the links point to the new name.
- Django 6.0.11.

### Fixed

- Password reset e-mails are sent in the background, so a slow mail server no longer holds up the request.
- The profile page is tidier, and its security cards can be collapsed.

## [0.3.0-alpha.1] - 2026-12-10

The second alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Dashboard:** a start page after login.
- **Events:** event statuses, event search and automatic archiving; deleted events can be restored in the Django admin and are pruned after a year.
- **Notifications:** push and e-mail notifications; the app can be installed.
- **Invitations:** the referees and users to add to an invitation can be searched.
- **Grades and exams:** a searchable history page with a compact view and notes edited in a modal; the linked grade is shown in the exam details; single grades and exams can be soft deleted and become read-only four weeks after they were recorded.
- **Observers:** observers can grade; the observer role is offered only to referees in an observer group, and permissions follow the role rules.
- **User management:** groups can be assigned from the user list; accounts can be deactivated, soft deleted and anonymised, and hidden from the lists of users and referees; on smaller screens the user list folds its details and actions.
- **Accounts:** the refresh token is kept in an HttpOnly cookie; the logged-in devices are listed and can be logged out.
- **Interface:** the SwissRef logo, brand colours and HTML e-mails.
- Each release publishes an SBOM of each image, and there is a deployment guide for two domains.
- Coverage reports and django-silk profiling in development.

### Changed

- Node 26 in CI and the Docker images.
- Dependency updates.

### Fixed

- House number, postal code and country are optional; applications of deleted events are hidden.
- Server texts reload when the language changes; the multi-select menu uses one listbox pattern.

### Security

- The second factor is required on every login path, and links in e-mails expire sooner.

## [0.2.0-alpha.1] - 2026-12-02

The first alpha release. SwissRef is still a work in progress: features, structure and setup can change without notice.

### Added

- **Events and applications:** referees apply for events and their competitions; their own applications can be filtered, paged and searched on a page of their own.
- **Invitations:** organisers select applicants, add referees with roles, and send the invitation by e-mail, or mark it as sent and copy the e-mail text.
- **After the event:** a list of past events with open attendance, where organisers confirm attendance and grade the referees.
- **User management:** a user list, and creating, editing and deleting users.
- **Accounts:** log in with django-allauth and JWTs, with optional two-factor authentication; registration and login are protected against bots.
- **Languages:** the interface and the e-mails are in English, German and French; the language and the theme are saved on the account.
- **Interface:** a frontend in line with the design guideline, usable on phones and checked for accessibility; the footer shows the version.
- Docker setup for development and production, with healthchecks and limited secrets; Valkey instead of Redis; the backend served from a domain of its own.
- CI runs the backend tests on SQLite and Postgres, checks for missing migrations, lints, formats and tests the frontend, and builds and smoke-tests the production stack.

[Unreleased]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.6.0-alpha.1...HEAD
[0.6.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.5.0-alpha.1...v0.6.0-alpha.1
[0.5.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.4.0-alpha.1...v0.5.0-alpha.1
[0.4.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.3.0-alpha.1...v0.4.0-alpha.1
[0.3.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/compare/v0.2.0-alpha.1...v0.3.0-alpha.1
[0.2.0-alpha.1]: https://github.com/Swiss-Budo-Event-Organisation/SwissRef/releases/tag/v0.2.0-alpha.1
