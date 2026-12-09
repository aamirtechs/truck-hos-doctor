# truck-hos-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/truck-hos-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/truck-hos-doctor/issues)

A zero-dependency Python CLI that audits an ELD duty-status export CSV
against the FMCSA hours of service rules in 49 CFR Part 395 and flags every
violation before a roadside inspector or a DOT auditor finds it. It checks
the 11-hour driving limit, the 14-hour on-duty window, the 30-minute break
after 8 cumulative driving hours, and the 60/70-hour cycle limit, plus the
recordkeeping failures that dominate real enforcement: missing logs,
uncertified days, and gaps in the prior 7 days. Every finding cites the
rule it breaks, and the report ends with a repeat offender table ranked by
error count and total over-limit minutes.

Hours of service was the top driver out-of-service category at CVSA
International Roadcheck 2025, at 32.4 percent of all driver out-of-service
violations, and FMCSA's 2025 top 20 driver violation list alone holds about
458,000 hours of service and ELD citations, with log falsification at
98,292 and no log at 82,616. A single HOS violation can cost a carrier up
to $19,246, and letting a driver run while out of service up to $23,647.
Full ELD and compliance platforms sell this audit as part of a paid SaaS
subscription. This tool is the free offline equivalent: it takes the export
file alone and says which drivers and days are out of compliance.

## Install

Requires Python 3.10 or newer. No dependencies beyond the standard library.

```bash
pip install truck-hos-doctor
```

Or run it straight from the source checkout:

```bash
python3 truck_hos_doctor.py examples/sample.csv --as-of 2026-12-04
```

## Input format

A CSV export with a header row, from an ELD system or a dispatch
spreadsheet. One row per driver per day, or one row per duty-status event.
Columns used: `driver_id`, `driver_name`, `log_date`, `duty_status`
(`off_duty`, `sleeper`, `driving`, `on_duty_not_driving`), `event_start`,
`event_end`, `driving_hours`, `on_duty_hours`, `cycle_hours_7day`,
`cycle_hours_8day` (or `cycle_hours`), `break_minutes`, `certified`
(`yes`/`no`), `cycle_limit` (60 or 70), and `restart_taken` (`yes`/`no`).
Extra columns are ignored, so a full ELD export works as-is. A UTF-8 BOM
header is handled.

With event rows, driving and on-duty hours, the 14-hour window, and the
break check are derived from the events themselves, and the day-total
columns are ignored for those hours. With day-level rows only, the day
totals are used. Day totals are taken as the largest value across the rows
of a day, so a repeated day total on event rows is not double counted.

Only `driver_id` and `log_date` are required. The checks that need a
missing column are skipped, except `cycle_limit`: when the column exists
but a row leaves it blank, that is a bad data error. When the column is
absent entirely, the `--cycle` flag supplies the limit. When `certified`
is blank, the day counts as uncertified.

Yes/no fields accept `yes`, `no`, `true`, `false`, `1`, `0`, `y`, and `n`
(case-insensitive). Dates accept ISO 8601 (`2026-12-04`), `YYYY/MM/DD`,
and `MM/DD/YYYY`. Event times accept a bare time (`06:00`, `06:00:00`,
taken on the log date) or a full timestamp (`2026-12-04 06:00`,
`2026-12-04T06:00:00Z`).

## Checks

| Check | Rule | Severity |
| --- | --- | --- |
| Driving over 11 hours | 395.3(a)(3)(i) | error |
| Driving after the 14-hour window from coming on duty | 395.3(a)(2) | error |
| Driving past 8 cumulative driving hours without a 30-minute break | 395.3(a)(3)(ii) | error |
| Cycle total over the 60-hour/7-day or 70-hour/8-day limit with no 34-hour restart | 395.3(b) | error |
| No log for a day between a driver's first and last log | 395.8(k)(2) | error |
| Log never reviewed and certified by the driver | 395.30 | error |
| Driving plus on-duty hours over 24, driving with zero on-duty hours, overlapping duty events | 395.8(a) | error |
| Negative hours, event end before event start, unknown duty status, missing cycle limit, unparseable dates, missing driver id | 395.8(a) | error |
| Driving within 30 minutes of 11 hours, window within 1 hour of 14 hours, cycle within 5 hours of the limit, break taken after 7.5 cumulative driving hours | same rules | warning |
| Day looks like a short-haul exception day: driving under 11 hours, on-duty under 14 hours, no driving after the --short-haul-hours cutoff from coming on duty | 395.1(e) | warning |
| No log since more than a day before the as-of date | 395.8(k)(2) | warning |
| On-duty time over 14 hours on a day-level row, where the window cannot be verified without event times | 395.3(a)(2) | warning |
| Driving over 8 hours with no break recorded | 395.3(a)(3)(ii) | warning |

The missing-log check covers every day between a driver's first and last
log in the file, so it also catches gaps in the prior 7 days for any
logged day. Days after a driver's last log are not flagged as missing,
they produce the stale-log warning instead when the as-of date is more
than a day past the last log. The 14-hour window is checked exactly from
event times when they exist; on day-level rows it is a warning, because
day totals alone cannot prove when the driving happened.

Boundary behaviour, all covered by tests: exactly 11.0 driving hours
passes and 11.01 fails; driving that ends exactly at the 14-hour window
end passes; a break of exactly 30 minutes passes and 29 minutes fails; a
cycle total exactly at the limit passes.

## Usage

```bash
python3 truck_hos_doctor.py logs.csv
python3 truck_hos_doctor.py logs.csv --json --check
python3 truck_hos_doctor.py logs.csv --as-of 2026-12-04
python3 truck_hos_doctor.py logs.csv --drivers D001,D002
python3 truck_hos_doctor.py logs.csv --cycle 60
python3 truck_hos_doctor.py logs.csv --break-minutes 30 --out report.txt
```

Flags:

* `--json`: emit JSON instead of text.
* `--check`: exit 1 if any error is found. Without it the exit code is
  always 0, so the report can be read without failing a pipeline.
* `--strict`: with `--check`, also exit 1 on warnings.
* `--out FILE`: write the report to a file instead of stdout.
* `--as-of DATE`: date to compare logs against, for example 2026-12-04
  (default: today).
* `--cycle 60|70`: cycle limit in hours when a row has no `cycle_limit`
  (default: 70). Rows with their own `cycle_limit` always use it, and the
  matching cycle-hours column (7-day for 60, 8-day for 70).
* `--break-minutes N`: break length in minutes required after 8 cumulative
  driving hours (default: 30).
* `--short-haul-hours N`: hours from coming on duty after which driving
  disqualifies a day from the short-haul exception (default: 12). A day
  that fits the pattern gets an informational warning; it never changes
  an error.

## Example output

`examples/sample.csv` holds 25 rows for 3 drivers over a 6-day span
(17 driver-days), with one of each violation type. Real output from running the tool on it:

```bash
$ python3 truck_hos_doctor.py examples/sample.csv --as-of 2026-12-04
[ERROR] 395.8(a) 2026-12-03 D002 Ben Ortiz: bad data: event_end 07:00 is not after event_start 08:00 (395.8(a))
[ERROR] 395.8(a) 2026-12-03 D002 Ben Ortiz: bad data: unknown duty_status 'waiting', expected one of off_duty, sleeper, driving, on_duty_not_driving (395.8(a))
[ERROR] 395.8(a) 2026-12-03 D002 Ben Ortiz: bad data: driving_hours is -2.00, hours cannot be negative (395.8(a))
[ERROR] 395.3(a)(3)(i) 2026-11-30 D001 Alice Torres: driving 11.50 hours exceeds the 11-hour driving limit by 30 minutes (395.3(a)(3)(i))
[ERROR] 395.3(a)(2) 2026-12-02 D001 Alice Torres: driving continued 30 minutes past the 14-hour on-duty window (395.3(a)(2))
[ERROR] 395.3(a)(3)(ii) 2026-12-03 D001 Alice Torres: drove 60 minutes past 8 cumulative driving hours without a 30-minute break (395.3(a)(3)(ii))
[WARNING] 395.1(e) 2026-12-03 D001 Alice Torres: day looks like a short-haul exception day: driving 9.00 hours, on-duty 9.25 hours, no driving after 12 hours from coming on duty (395.1(e))
[ERROR] 395.3(b) 2026-12-04 D001 Alice Torres: cycle total 71.50 hours exceeds the 70-hour limit by 90 minutes with no 34-hour restart (395.3(b))
[ERROR] 395.30 2026-11-30 D002 Ben Ortiz: log was never reviewed and certified by the driver (395.30)
[ERROR] 395.3(a)(3)(i) 2026-12-02 D002 Ben Ortiz: driving 12.00 hours exceeds the 11-hour driving limit by 60 minutes (395.3(a)(3)(i))
[ERROR] 395.8(a) 2026-12-02 D002 Ben Ortiz: impossible day: driving 12.00 hours plus on-duty 13.00 hours is over 24 hours in a day (395.8(a))
[WARNING] 395.1(e) 2026-12-03 D002 Ben Ortiz: day looks like a short-haul exception day: driving 2.00 hours, on-duty 2.00 hours, no driving after 12 hours from coming on duty (395.1(e))
[ERROR] 395.3(b) 2026-12-04 D002 Ben Ortiz: cycle total 61.50 hours exceeds the 60-hour limit by 90 minutes with no 34-hour restart (395.3(b))
[ERROR] 395.8(k)(2) 2026-12-01 D001 Alice Torres: no log on file for 2026-12-01, a daily record is required (395.8(k)(2))

Rows: 25, drivers: 3, days: 17, errors: 12, warnings: 2

Violations by rule:
  395.3(a)(2)  1
  395.3(a)(3)(i)  2
  395.3(a)(3)(ii)  1
  395.3(b)  2
  395.30  1
  395.8(a)  4
  395.8(k)(2)  1

Repeat offenders:
driver   name               errors warnings over (min)    worst day
D002     Ben Ortiz               7        1        150   2026-12-04
D001     Alice Torres            5        1        210   2026-12-04
D003     Carla Mendes            0        0          0            -
```

`examples/clean.csv` passes `--check` with exit 0. Real output:

```bash
$ python3 truck_hos_doctor.py examples/clean.csv --as-of 2026-12-04 --check

Rows: 6, drivers: 2, days: 6, errors: 0, warnings: 0

Repeat offenders:
driver   name               errors warnings over (min)    worst day
E001     Dana Cole               0        0          0            -
E002     Eli Ford                0        0          0            -

All logs clean.
```

`examples/warnings-only.csv` passes `--check` but fails `--check
--strict`. Real output:

```bash
$ python3 truck_hos_doctor.py examples/warnings-only.csv --as-of 2026-12-04
[WARNING] 395.3(a)(3)(i) 2026-12-02 F001 Gina Hale: driving 10.75 hours is within 30 minutes of the 11-hour driving limit (395.3(a)(3)(i))
[WARNING] 395.3(b) 2026-12-02 F001 Gina Hale: cycle total 68.50 hours is within 5 hours of the 70-hour limit (395.3(b))
[WARNING] 395.3(a)(2) 2026-12-03 F001 Gina Hale: on-duty time is 13.50 hours, within 1 hour of the 14-hour window (395.3(a)(2))
[WARNING] 395.3(a)(3)(ii) 2026-12-04 F001 Gina Hale: break was taken after 7.5 cumulative driving hours, close to the 8-hour break point (395.3(a)(3)(ii))
[WARNING] 395.1(e) 2026-12-04 F001 Gina Hale: day looks like a short-haul exception day: driving 9.50 hours, on-duty 9.50 hours, no driving after 12 hours from coming on duty (395.1(e))
[WARNING] 395.3(a)(3)(i) 2026-12-02 F002 Hank Ives: driving 10.60 hours is within 30 minutes of the 11-hour driving limit (395.3(a)(3)(i))
[WARNING] 395.3(b) 2026-12-02 F002 Hank Ives: cycle total 57.00 hours is within 5 hours of the 60-hour limit (395.3(b))
[WARNING] 395.3(b) 2026-12-03 F002 Hank Ives: cycle total 59.00 hours is within 5 hours of the 60-hour limit (395.3(b))
[WARNING] 395.3(a)(2) 2026-12-04 F002 Hank Ives: on-duty time is 13.20 hours, within 1 hour of the 14-hour window (395.3(a)(2))

Rows: 8, drivers: 2, days: 6, errors: 0, warnings: 9

Repeat offenders:
driver   name               errors warnings over (min)    worst day
F001     Gina Hale               0        5          0            -
F002     Hank Ives               0        4          0            -
```

The sample dates are late November and early December 2026. The
`--as-of 2026-12-04` in the commands above pins the as-of date so the
output stays the same whenever it is run. Without `--as-of`, the tool uses
today, and the same three files still behave the same way: `clean.csv`
passes `--check`, `warnings-only.csv` passes `--check` and fails
`--strict`, and `sample.csv` fails `--check`.

JSON output (`--json`) carries the same summary counts, the per-driver
table, and every finding with severity, rule, driver, date, message, and
over-limit minutes, for piping into another tool.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

58 tests, all passing. They cover the boundary cases (11.0 passes and
11.01 fails, a break of exactly 30 minutes passes and 29 fails, a cycle
total exactly at the limit passes), event-derived hours, the 14-hour
window, the break rule, the cycle rule with the 34-hour restart, missing
logs, uncertified days, impossible days, bad data, the repeat offender
ranking, the JSON shape, the short-haul warning for qualifying days and
its --short-haul-hours flag, and the `--check` and `--strict` exit codes
on all three example files.

## License

MIT. See [LICENSE](LICENSE).
