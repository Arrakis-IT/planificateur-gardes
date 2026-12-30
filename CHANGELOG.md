# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/). Images: `ghcr.io/arrakis-it/planificateur-gardes:<version>`.

## [Unreleased]

## [0.16.0] - 2026-12-30

### Added
- Data retention purge (`app/services/retention.py`), daily with the archiving job (at
  startup and at 00:05, Luxembourg time); if one of the two fails, the other still runs.
  In every group it deletes what ended more than 12 months ago (fixed, not configurable):
  activity log entries, generations (active or archived, with their assignments and
  drafts), holidays, desiderata, on-site days and month locks; plus expired sessions and
  password reset / invitation links. Users, groups, custom holidays and terms acceptance
  are never deleted. One transaction; logs only the number of rows per table.
- Terms acceptance per version (migration 0016: `user.accepted_terms_version`, not
  backfilled). Whoever has not accepted the current version (2026-12-30), superadmins
  included, sees `/acceptation-cgu` at the next visit; if an earlier version was accepted,
  the page says the terms were updated, and a group admin also accepts article 7 of the CGU
  for the group. The acceptance (invitation or `/acceptation-cgu`) stores the date and the
  version, also in the audit entry. While impersonating, the superadmin's acceptance counts.

### Changed
- CGU (30 December 2026): article 7 is now the data processing agreement (GDPR art. 28)
  between the group (controller of the scheduling data) and Arrakis IT Services (processor),
  accepted by the group admin; article 8: a substantial change must be accepted before going
  on using the service.
- Privacy policy (30 December 2026): roles (controller / processor), legal basis, MailerSend
  replaces Brevo, Cloudflare carries all the traffic, retention of 12 months for scheduling
  data and activity logs, expired sessions and links deleted every night.
- Guide d'utilisation, "Lire le planning": schedules that ended more than 12 months ago are
  deleted automatically; keep the PDF.

### Migration
- 0016: adds `user.accepted_terms_version` (text, nullable, not backfilled): every user
  accepts the current terms again at the next visit. Downgrade drops the column.
- Rolling back to 0.15.0 requires `alembic downgrade 0015` run with the 0.16.0 image first:
  0.15.0 does not start on a 0016 database (`Can't locate revision identified by '0016'`).
- The first start of 0.16.0 deletes everything older than 12 months at once; rolling back
  does not bring it back (only a backup taken before the upgrade does).

## [0.15.0] - 2026-12-29

### Added
- Guide d'utilisation (`/aide`), in French, for every logged-in user (also a superadmin
  without a group): table of contents, one anchor per section (`#conges-desiderata`,
  `#modifier-une-garde`…) to link from e-mails, and links to the screens it names (plain
  text for a superadmin without a group). "Aide" after "Paramètres" in the desktop menu
  (group pages only: not for a superadmin without a group, nor during a forced password
  change) and in the mobile "Plus" panel.

### Changed
- Dependencies (already on main since #29): FastAPI 0.168.5 (was 0.168.4) and
  sse-starlette 4.0.2 (was 4.0.1). Lock file only.

### Fixed
- Paramètres › Mon calendrier: up-to-date iPhone / iPad steps to subscribe to the calendar
  (from the Calendar app).
- Paramètres › Verrouillage des mois: the description now lists desiderata among what a
  locked month protects (they were already locked, the text left them out).

## [0.14.2] - 2026-12-28

### Security
- Starlette 1.11.2 (was 1.7.0, via FastAPI; now a direct dependency `^1.11.2`):
  CVE-2026-155725, unauthenticated denial of service. The charset of a multipart
  Content-Type is chosen by the client and was used to decode the fields (a costly codec
  such as "punycode"), and `verify_csrf` parses the form before checking the token.
  Multipart fields are now always read as UTF-8. The same release fixes three other
  advisories. Dependency update only: no code, migration or configuration change.
- python-dotenv 1.2.5 (was 1.2.4, via pydantic-settings and uvicorn): CVE-2026-142609,
  command injection in `dotenv list --format=shell|export`. Not reachable: the app never
  runs the `dotenv` command. Lock file only.

## [0.14.1] - 2026-12-23

### Fixed
- Admin › Statistiques, two columns on desktop: the "10 dernières connexions échouées" card
  no longer sticks out on the right with long IPv6 addresses or e-mail addresses. Items of
  the two-column grids (admin, Paramètres, Résultats, dashboard, calendars) may shrink below
  their content; the date stays on one line, the IP address is cut after 16 characters with
  the full address in its tooltip, long e-mail addresses wrap, and a table that still does
  not fit scrolls inside its own box (also the audit log below 1280 px).
- Content-Security-Policy: a random nonce per response in `script-src` (`'self'`, the nonce
  and, with Turnstile, `https://challenges.cloudflare.com`; never `'unsafe-inline'`), so the
  inline script that Cloudflare Bot Fight Mode injects before `</body>` (it carries the nonce
  of the CSP header) is no longer blocked. HTML responses are always `no-store`: a page is
  never served again with the nonce of another response.
- Font preloads: only the fonts of the first screen (Inter 400, Lexend 700), at the exact
  URL of their `@font-face` (`type="font/woff2"`, `crossorigin`). The former preload used a
  `?v=` URL that `@font-face` never requests: a second download the browser reported as
  unused.
- `<meta name="mobile-web-app-capable" content="yes">` next to the Apple one (kept: iOS
  still reads it); Chrome reported the Apple name alone as deprecated.

## [0.14.0] - 2026-12-23

### Added
- Light and dark themes (`data-theme` on `<html>`): the system preference by default, a
  switch in the header next to the logout (remembered in the browser), applied before the
  first paint by the static `/static/js/theme.js` (CSP unchanged, no inline script). The
  browser bar follows the theme (two `theme-color` metas, updated on a switch) and native
  controls follow it too (`color-scheme`). Doctor colors use their dark variant there.
- Admin › Utilisateurs: one "Actions ▾" menu per row (Se connecter en tant que, Réinitialiser
  le MDP, Désactiver / Activer, Supprimer with its confirmation), usable with the keyboard
  (also in Safari), same CSRF-protected POST forms as before.
- Admin › Générations du groupe: the same "Actions ▾" menu per generation (Archiver…, then
  Supprimer… last, in red, after a separator, with its password confirmation).
- Deleting a user or a generation needs the "Je confirme la suppression" box: without JS it
  is the extra step before the delete button, and the server refuses a delete without it
  (error message, nothing deleted). With JS, "Supprimer…" then the confirmation button.

### Changed
- Look: the Arrakis IT Services design system (tokens in `/static/css/tokens.css`, Inter for
  text and Lexend for headings, self-hosted; Arrakis logo; brand gradient header in the light
  theme). Fraunces and JetBrains Mono removed (system monospace font for audit details).
  Every text / background pair at 4.5:1 and control borders and markers at 3:1 in both themes.
- Light header: pastel gradient (`#d5f0ec` → `#dbe6fd` → `#e2e0fa`) with dark text, the
  dark-letter logo, a theme button with a dark border and a visible focus ring, active
  link underlined in `--primary` (text 4.5:1, borders and underline 3:1, tested). The dark
  header is unchanged.
- Calendar navigation (Mois, Semaine, Congés, Desiderata, Sur place): buttons of the same
  height, aligned; short texts on phones ("‹ Préc.", "Ce mois" / "Aujourd'hui",
  "Suiv. ›") with the full text in `aria-label`.
- Congés, desiderata and sur place calendars: a selected day is filled with `--primary`,
  white text, a thick dark border and a corner tab (not only color), `aria-pressed` on
  every day; weekends and public holidays on a soft neutral background; hover and focus
  distinct from the selection.
- Selects: own arrow (CSS SVG, muted text color of the theme), never narrower than their
  longest option on desktop; full width allowed on phones.
- Legal pages on phones: label / value pairs one below the other, long URLs and e-mail
  addresses wrap (no horizontal scroll at 375 px).
- PWA: icons on `#0b0b0c`, manifest `theme_color` and `background_color` `#0b0b0c`.
- Générer: the period proposed by default starts the day after the last day covered by the
  active generations and ends with that month (unchanged with no active generation: today
  to the end of the month six months ahead).
- Paramètres: two columns on desktop (account / group settings).
- Admin: status of a user on one line ("Actif · Admin"); user sheet and clinic sheet fields
  sized to their content; audit log columns sized to fit 1280 px (IP and browser cut with
  the full value in a tooltip).
- PDF: Lexend for titles and the "ARRAKIS IT" wordmark (no letter spacing), Inter elsewhere,
  design system colors; small Arrakis logo (11 mm) next to the clinic name; the page footer
  ("Made with love…") is removed.
- Doctor colors: one palette of 48 colors (24 vivid, 24 soft) for every clinic, each with a
  light-mode and a dark-mode variant (WCAG AA with their text color). `user.color` now stores
  the color key (e.g. `vif-025`), checked by the database.
- The color is chosen in a grid of the 48 colors (keyboard and no-JS friendly) in "Apparence
  du groupe" and on the superadmin user sheet. A color used by another active doctor shows
  their code and can still be chosen, with a warning.
- New doctors get the first free color of a fixed order spreading hues apart (the least used
  one once all are taken).
- Content-Security-Policy: `style-src-attr 'unsafe-inline'` removed; colors are classes from
  the static `/static/css/doctor-colors.css`. The presence stream no longer sends colors.

- Dependencies (image): fastapi 0.168.4 (was 0.143.0), uvicorn 0.58.0, alembic 1.20.1,
  pydantic 2.14.4, pydantic-settings 2.16.4, python-multipart 0.0.37, httpx 0.29.0,
  email-validator 2.4.0, python-dateutil 4.0.0, sse-starlette 4.0.1, sentry-sdk 2.78.0
  (kept on 2.x). GitHub Actions, pre-commit hooks and development tools updated.
- Forms: with FastAPI >= 0.149 an empty field is "missing"; required text fields (login,
  password reset, new password, password change) still show their own message instead of
  the generic error page. An empty login or reset request no longer looks up an account.

### Removed
- The four palettes per clinic (Par défaut, Nuances de gris, Bleus, Rose et violet), their
  selector and confirmation dialog, `POST /parametres/apparence` and
  `POST /admin/clinic/{id}/palette`. Past `clinic_palette_changed` audit entries are kept.

### Migration
- 0015: converts every `user.color` to a key of the new palette (colors of the former
  palettes through a fixed table, any other hex value to the closest color in OKLab, anything
  else to the first color of the order), drops `clinic.color_palette` and adds a CHECK on the
  48 keys. Downgrade restores `clinic.color_palette` (`default`) and the light hex of each key
  (not the original colors).

## [0.13.2] - 2026-12-21

### Security
Dependency updates only (lock file): no code, migration or configuration change.
- brotli 1.2.1 (was 1.2.0, used by WeasyPrint through fonttools): CVE-2026-111497, critical,
  out-of-bounds write in the decoder (crash or remote code execution). brotlicffi 1.2.1.0
  (not installed on CPython) for the same flaw.
- SQLAlchemy 2.1.10 (was 2.1.4, minimum raised to 2.1.10): untrusted identifiers containing
  internal placeholder tokens could inject SQL. Not known to be exploitable here.
- urllib3 2.8.1 (was 2.8.0, used by the Sentry client): 4 CVEs (proxy header leak in
  redirects, memory and CPU exhaustion on crafted responses).
- websockets 17.4 (was 17.2, via uvicorn): memory exhaustion through endless empty
  fragments. Not reachable: the app declares no WebSocket route (403 on every handshake).
- opentelemetry-api 1.45.2 (was 1.45.1, via FastAPI): CVE-2026-126360, ReDoS on the
  traceparent header. Not reachable: OpenTelemetry tracing is not configured.
- dnspython 2.9.2 (was 2.9.0, via email-validator): CVE-2026-128089, excessive memory and
  CPU use. The app makes no DNS query when validating e-mail addresses.
- Development only (not in the image): pypdf 6.21.4, virtualenv 21.14.13, filelock 4.3.0
  (74 advisories in all).

## [0.13.1] - 2026-10-26

### Fixed
- Generating over active generations without choosing an overlap mode answered 500
  instead of the 409 confirmation dialog for a superadmin acting as a doctor: the refused
  run is now undone with a savepoint, not a full rollback that expired the logged-in user.
  The dialog shows the period of each overlapped generation.
- Pages rendered after a session rollback no longer crash on expired user / clinic objects
  (MissingGreenlet); unhandled exceptions render the 500 error page.

## [0.13.0] - 2026-10-26

### Changed
- **Several active generations per clinic.** A generation is active while `archived_at` is
  NULL (`is_active` is deprecated: no longer read, still written on archive; migration 0014
  drops the one-active-per-clinic unique index). Two active generations never hold the
  same day.
- Generating a period that meets active generations asks first (confirmation dialog, live
  notice on the Générer page, `GET /generer/chevauchement`): days in locked months stay
  where they are; the other days are either **transferred** as they are (manual edits,
  desiderata flags, draft cells) or **recalculated** (the old assignments go to an archived
  generation, compared in the changelog email). Overlapped generations are fitted to their
  remaining days, or archived when none is left.
- Calendars and the iCal feed show the union of the active generations, and the latest
  archived assignment (read-only) for the days none of them holds.
- Results, statistics and PDF are per generation (`?generation=`, default: the one covering
  today); statistics count only the generation's own days. Saving the shared draft emails
  one PDF per changed generation.
- Month locks stay clinic-wide: lockable while an active generation covers the month,
  released when none does any more.

### Added
- Expired generations (last day past) are archived at startup, every night and before each
  new generation; their days remain visible as history.
- Admin: active generations with the locked months they hold; "Archiver" asks for
  confirmation (no unarchiving).

### Security
- Docker image: pip 26.2.2 (its vendored certifi 2026.10.19 drops the compromised emSign
  ECC Root CA - G3 chain) in the build stages; the production image ships no pip.

## [0.12.1] - 2026-10-22

### Security
- certifi 2026.10.19 (was 2026.7.22): emSign CA removed after 8 compromised intermediate
  certificates.
- Pillow 13.0.0 (was 12.3.0, used by WeasyPrint): fixes 29 CVEs, the worst a heap buffer
  overflow leading to remote code execution.

## [0.12.0] - 2026-10-17

### Added
- Desiderata: days a doctor would rather not be on duty (`/desiderata`, own days only,
  audited). Soft constraint: the generator leaves out doctors with a desiderata whenever
  someone else can take the day (even if that doctor was on duty the day before / after);
  when everyone has one, the doctor with the fewest broken desiderata in the period gets
  it. Without desiderata the generator output is unchanged.
- Days given despite a desiderata are stored (`assignment.desiderata_conflict`: generated
  or manual), shown with amber stripes and a tooltip in the calendar, and listed under
  "Conflits avec desiderata" in the results.
- The cell modal flags doctors with a desiderata like doctors on vacation.
- "Desiderata" column in the statistics (results, PDF, Générer).

### Changed
- Privacy policy: desiderata added to the processed data.

## [0.11.4] - 2026-10-16

### Fixed
- CodeQL `py/uninitialized-local-variable`: `changed` initialized before the palette
  branches of the settings page.
- CodeQL `py/url-redirection` (login `next`, admin redirect helper): `safe_next_url` now
  uses the guard CodeQL recognises as a sanitizer (same rules, no behaviour change).

### Changed
- CodeQL workflow: `security-extended` query suite instead of `security-and-quality`, and
  `alembic/versions/**` ignored (Alembic globals were reported as unused).

## [0.11.3] - 2026-10-16

### Security
- `safe_next_url` for every redirect built from request data (login, editing return
  targets, admin redirect helpers): no scheme, host, `//`, `://`, backslash or control
  character.
- Template guard against inline JavaScript rewritten with an HTML parser.

## [0.11.2] - 2026-10-16

### Fixed
- `ruff format` of `app/dependencies.py` (CI); pre-commit hooks run once per commit.

## [0.11.1] - 2026-10-16

### Fixed
- Redirect loop when the terms acceptance and a forced password change are both pending.

## [0.11.0] - 2026-10-15

### Added
- Doctor color palettes per clinic (Par défaut, Nuances de gris, Bleus, Rose et violet),
  WCAG AA with white text; manual color per doctor within the active palette.

## [0.10.1] - 2026-10-15

### Fixed
- iCal feed: "Garde sur place" label, taken from the same day views as the PDF.

## [0.10.0] - 2026-10-15

### Added
- Personal iCal subscription feed of each doctor's duties (`/ical/{token}`).

## [0.9.2] - 2026-10-15

### Added
- `/health` liveness endpoint for external monitoring (not written to the access log).

## [0.9.1] - 2026-10-15

### Fixed
- A failed HTMX request (e.g. a CDN challenge) falls back to the full page instead of
  doing nothing.

## [0.9.0] - 2026-10-15

### Fixed
- Tapping a day of a locked month explains why it cannot be edited (touch screens).

## [0.8.0] - 2026-10-14

### Added
- Retroactive acceptance of the CGU / privacy policy for existing users.
- Opt-out of notification emails (settings toggle, one-click unsubscribe link).
- RCS and VAT numbers in the mentions légales.

### Fixed
- Versioned static URLs, so deployments are not hidden by CDN / browser caches.

## [0.7.0] - 2026-10-14

### Added
- Toasts for flash messages; lock buttons without page reload.

### Changed
- Only months of the active generation can be locked; regeneration releases locks
  outside its period.

## [0.6.0] - 2026-10-14

### Added
- Mentions légales, politique de confidentialité and CGU pages; mandatory acceptance on
  the invitation form.

## [0.5.0] - 2026-10-14

### Added
- Group admin role and monthly locks.

### Changed
- Schedule email subject "Gardes {groupe} du {début} au {fin}"; on-site rows always red
  in the changelog.

## [0.4.0] - 2026-10-14

### Added
- Changelog of the changes against the previous generation in the regeneration email.

### Changed
- Calendar navigation by 8-month blocks; Générer defaults to today → end of month +6.

## [0.3.0] - 2026-10-14

### Added
- Invitation emails for new users; name editing (self-service and admin).

### Changed
- Greeting under the header title; 8-month window from the current month on Congés /
  Sur place.

## [0.2.0] - 2026-10-14

### Changed
- "Cabinet" renamed "Groupe" in the French UI; greeting with the user's name.

## [0.1.0] - 2026-10-12

### Added
- First release.

[0.13.1]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.12.1...v0.13.0
[0.12.1]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.12.0...v0.12.1
[0.12.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.11.4...v0.12.0
[0.11.4]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.11.3...v0.11.4
[0.11.3]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.11.2...v0.11.3
[0.11.2]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.11.1...v0.11.2
[0.11.1]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.10.1...v0.11.0
[0.10.1]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.10.0...v0.10.1
[0.10.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.9.2...v0.10.0
[0.9.2]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.9.1...v0.9.2
[0.9.1]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Arrakis-IT/planificateur-gardes/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Arrakis-IT/planificateur-gardes/releases/tag/v0.1.0
