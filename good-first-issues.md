# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Add a per-rule over-limit minutes table

Title: Show total over-limit minutes by rule

Description: After the violations by rule table, print a short table with
one line per rule that carries over-limit minutes (395.3(a)(3)(i),
395.3(a)(2), 395.3(a)(3)(ii), 395.3(b)), each with the total over-limit
minutes across all drivers, so a safety manager can see which rule is
costing the most time. Rules with no over-limit minutes are left out.

Difficulty: Easy

Acceptance criteria: the table appears in text output with the correct
totals for the sample file (395.3(a)(3)(i) 90, 395.3(a)(2) 30,
395.3(a)(3)(ii) 60, 395.3(b) 180); JSON output is unchanged; a test
checks the table rows.

## 2. Support a split sleeper berth pair

Title: Recognize a split sleeper berth pair as a qualifying break

Description: Under 395.3(g), a pair of sleeper berth periods of at least
2 hours and at least 7 hours, totalling at least 10 hours, can reset the
14-hour window. Add a --split-sleeper flag (off by default) that treats
such a pair as a break for the 14-hour window check: the window restarts
after the second period of the pair. The 11-hour and break checks are
unchanged.

Difficulty: Medium

Acceptance criteria: with the flag off, behaviour is unchanged; with the
flag on, a day with a 2-hour and a 7-hour sleeper pair and driving after
the old window end produces no 14-hour error; a test covers the pair and
a pair that is too short.

## 3. Add a --drivers filter

Title: Let the audit cover only named drivers

Description: Add a --drivers flag that takes a comma separated list of
driver ids and audits only those drivers, skipping the rest. The summary
counts (rows, drivers, days) should reflect only the audited drivers, and
the repeat offender table should list only them.

Difficulty: Easy

Acceptance criteria: running the sample file with --drivers D001 reports
1 driver, 5 days, 5 errors, and a repeat offender table with only D001;
a test checks the filtered summary.

## 4. Warn on short-haul exception days

Title: Flag days that look like short-haul exception days

Description: Add a warning for days where the driver stayed within a
short-haul pattern: driving under 11 hours, on-duty under 14 hours, and
no driving after 12 hours from coming on duty, so the day would qualify
for the short-haul exception in 395.1(e). This is informational only, it
never changes an error, and it helps a dispatcher see which days did not
need a full log. Add a --short-haul-hours flag (default 12) for the
cutoff.

Difficulty: Easy

Acceptance criteria: the warning appears for qualifying days in a test
CSV and not for days with driving past the cutoff; a test checks both
cases.
