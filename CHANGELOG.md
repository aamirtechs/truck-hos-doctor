# Changelog

## Unreleased

* Short-haul exception days: a day with driving under 11 hours, on-duty
  under 14 hours, and no driving after the --short-haul-hours cutoff from
  coming on duty (default 12 hours) gets an informational warning (395.1(e)).
  It never changes an error, and days without event times are not flagged.
  New --short-haul-hours flag.

## 1.0.0 - 2026-12-05

Initial release.

* Hours of service audit over an ELD duty-status CSV export: the 11-hour
  driving limit (395.3(a)(3)(i)), the 14-hour on-duty window (395.3(a)(2)),
  the 30-minute break after 8 cumulative driving hours (395.3(a)(3)(ii)),
  and the 60-hour/7-day or 70-hour/8-day cycle limit with the 34-hour
  restart (395.3(b)).
* Recordkeeping checks: missing logs and gaps between a driver's first and
  last log (395.8(k)(2)), a stale-log warning when the latest log is more
  than a day before the as-of date, and uncertified days (395.30).
* Impossible day checks: driving plus on-duty hours over 24, driving with
  zero on-duty hours, and overlapping duty events (395.8(a)).
* Bad data checks: negative hours, event end before event start, unknown
  duty status, missing or invalid cycle limit, unparseable dates, and
  missing driver ids. A bad row is reported as a finding and never crashes
  the run.
* Near-limit warnings: driving within 30 minutes of 11 hours, an on-duty
  window within 1 hour of 14 hours, a cycle total within 5 hours of the
  limit, and a break taken after 7.5 cumulative driving hours.
* A repeat offender table per driver, ranked by error count then total
  over-limit minutes, with the worst single day, plus a violations by rule
  table.
* Day-level rows and event-level rows both work. With event times, driving
  and on-duty hours, the 14-hour window, and the break check are derived
  from the events; without them, the day totals are used and the 14-hour
  window is reported as a warning instead of a hard error.
* Text and --json output, --out file output, an --as-of threshold, a
  --cycle flag (60 or 70, default 70), a --break-minutes flag (default 30),
  and a --check CI gate that exits 1 on errors (and on warnings with
  --strict).
* Zero dependencies, Python 3.10 or newer.
