"""Tests for truck-hos-doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import truck_hos_doctor as hos

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples")

AS_OF = date(2026, 12, 4)

HEADER = ("driver_id,driver_name,log_date,duty_status,event_start,"
          "event_end,driving_hours,on_duty_hours,cycle_hours_7day,"
          "cycle_hours_8day,break_minutes,certified,cycle_limit,"
          "restart_taken\n")


def write_csv(content):
    """Write content to a temp CSV file and return its path."""
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".csv", delete=False, encoding="utf-8")
    handle.write(content)
    handle.close()
    return handle.name


def day_row(driver="D001", name="Alice Torres", log_date="2026-12-04",
            driving="", on_duty="", cycle7="", cycle8="", break_min="",
            certified="yes", limit="70", restart="no"):
    """Build one day-level CSV row with the standard columns."""
    return ",".join([driver, name, log_date, "", "", "", driving, on_duty,
                     cycle7, cycle8, break_min, certified, limit,
                     restart]) + "\n"


def event_row(driver="D001", name="Alice Torres", log_date="2026-12-04",
              status="driving", start="06:00", end="14:00",
              cycle7="", cycle8="", certified="yes", limit="70",
              restart="no"):
    """Build one event-level CSV row with the standard columns."""
    return ",".join([driver, name, log_date, status, start, end, "", "",
                     cycle7, cycle8, "", certified, limit, restart]) + "\n"


def audit(content, as_of=AS_OF, cycle=70, break_minutes=30.0,
            short_haul_hours=12.0):
    """Parse CSV content and audit it, returning (days, findings, rows)."""
    days, findings, rows = hos.parse_csv(write_csv(content))
    findings = list(findings)
    findings.extend(hos.audit(days, as_of, cycle, break_minutes,
                               short_haul_hours))
    return days, findings, rows


def rules(findings):
    """Return the sorted rule names of a findings list."""
    return sorted(item.rule for item in findings)


def errors(findings):
    """Return the error findings only."""
    return [item for item in findings if item.severity == "error"]


def warnings(findings):
    """Return the warning findings only."""
    return [item for item in findings if item.severity == "warning"]


class TestElevenHourRule(unittest.TestCase):
    def test_exactly_11_hours_passes(self):
        _, findings, _ = audit(HEADER + day_row(driving="11.0",
                                                 on_duty="11.0",
                                                 break_min="30"))
        self.assertEqual(errors(findings), [])

    def test_11_01_hours_fails(self):
        _, findings, _ = audit(HEADER + day_row(driving="11.01",
                                                 on_duty="11.5",
                                                 break_min="30"))
        self.assertEqual(rules(errors(findings)), [hos.RULE_11H])
        self.assertIn("11.01", errors(findings)[0].message)
        self.assertEqual(errors(findings)[0].over_minutes, 1)

    def test_11_hour_overrun_minutes(self):
        _, findings, _ = audit(HEADER + day_row(driving="11.5",
                                                 on_duty="12.0",
                                                 break_min="30"))
        self.assertEqual(errors(findings)[0].over_minutes, 30)

    def test_near_limit_is_warning_not_error(self):
        _, findings, _ = audit(HEADER + day_row(driving="10.75",
                                                 on_duty="11.5",
                                                 break_min="30"))
        self.assertEqual(errors(findings), [])
        self.assertEqual(len(warnings(findings)), 1)
        self.assertEqual(warnings(findings)[0].rule, hos.RULE_11H)

    def test_event_derived_driving_hours(self):
        content = HEADER
        content += event_row(start="06:00", end="11:00")
        content += event_row(start="11:00", end="17:00", status="off_duty")
        content += event_row(start="17:00", end="20:00")
        _, findings, _ = audit(content)
        self.assertEqual(errors(findings), [])


class TestFourteenHourRule(unittest.TestCase):
    def test_driving_ending_exactly_at_window_end_passes(self):
        content = HEADER
        content += event_row(start="06:00", end="06:30",
                             status="on_duty_not_driving")
        content += event_row(start="06:30", end="11:30")
        content += event_row(start="11:30", end="15:30", status="sleeper")
        content += event_row(start="15:30", end="20:00")
        _, findings, _ = audit(content)
        self.assertEqual(errors(findings), [])

    def test_driving_after_window_end_fails(self):
        content = HEADER
        content += event_row(start="06:00", end="06:30",
                             status="on_duty_not_driving")
        content += event_row(start="06:30", end="11:30")
        content += event_row(start="11:30", end="16:30", status="sleeper")
        content += event_row(start="16:30", end="20:30")
        _, findings, _ = audit(content)
        self.assertEqual(rules(errors(findings)), [hos.RULE_14H])
        self.assertEqual(errors(findings)[0].over_minutes, 30)

    def test_day_totals_over_14_warn_but_do_not_error(self):
        _, findings, _ = audit(HEADER + day_row(driving="9.0",
                                                 on_duty="14.5",
                                                 break_min="30"))
        self.assertEqual(errors(findings), [])
        self.assertEqual(len(warnings(findings)), 1)
        self.assertEqual(warnings(findings)[0].rule, hos.RULE_14H)

    def test_window_within_one_hour_warns(self):
        _, findings, _ = audit(HEADER + day_row(driving="9.0",
                                                 on_duty="13.5",
                                                 break_min="30"))
        self.assertEqual(errors(findings), [])
        self.assertEqual(len(warnings(findings)), 1)
        self.assertEqual(warnings(findings)[0].rule, hos.RULE_14H)


class TestBreakRule(unittest.TestCase):
    def test_break_exactly_30_minutes_passes(self):
        _, findings, _ = audit(HEADER + day_row(driving="9.0",
                                                 on_duty="10.0",
                                                 break_min="30"))
        self.assertEqual(errors(findings), [])

    def test_break_29_minutes_fails(self):
        _, findings, _ = audit(HEADER + day_row(driving="9.0",
                                                 on_duty="10.0",
                                                 break_min="29"))
        self.assertEqual(rules(errors(findings)), [hos.RULE_BREAK])
        self.assertEqual(errors(findings)[0].over_minutes, 60)

    def test_short_driving_day_needs_no_break(self):
        _, findings, _ = audit(HEADER + day_row(driving="7.5",
                                                 on_duty="9.0",
                                                 break_min="0"))
        self.assertEqual(errors(findings), [])

    def test_missing_break_record_warns(self):
        _, findings, _ = audit(HEADER + day_row(driving="9.0",
                                                 on_duty="10.0"))
        self.assertEqual(errors(findings), [])
        self.assertEqual(len(warnings(findings)), 1)
        self.assertEqual(warnings(findings)[0].rule, hos.RULE_BREAK)

    def test_event_break_after_8_cumulative_hours_fails(self):
        content = HEADER
        content += event_row(start="06:00", end="10:00")
        content += event_row(start="10:00", end="10:15",
                             status="on_duty_not_driving")
        content += event_row(start="10:15", end="15:15")
        _, findings, _ = audit(content)
        self.assertEqual(rules(errors(findings)), [hos.RULE_BREAK])
        self.assertEqual(errors(findings)[0].over_minutes, 60)

    def test_event_break_at_exactly_8_hours_passes(self):
        content = HEADER
        content += event_row(start="06:00", end="14:00")
        content += event_row(start="14:00", end="14:30", status="off_duty")
        content += event_row(start="14:30", end="17:00")
        _, findings, _ = audit(content)
        self.assertEqual(errors(findings), [])

    def test_late_break_warns(self):
        content = HEADER
        content += event_row(start="06:00", end="13:45")
        content += event_row(start="13:45", end="14:15", status="off_duty")
        content += event_row(start="14:15", end="16:00")
        _, findings, _ = audit(content)
        self.assertEqual(errors(findings), [])
        # This day also fits the short-haul pattern (9.5 driving hours,
        # 9.5 on-duty hours, last driving ends at 16:00, before the
        # 12-hour cutoff from the 06:00 duty start).
        self.assertEqual(rules(warnings(findings)),
                         [hos.RULE_SHORT_HAUL, hos.RULE_BREAK])

    def test_custom_break_minutes_flag(self):
        _, findings, _ = audit(HEADER + day_row(driving="9.0",
                                                 on_duty="10.0",
                                                 break_min="20"),
                               break_minutes=15.0)
        self.assertEqual(errors(findings), [])


class TestShortHaulRule(unittest.TestCase):
    def test_qualifying_day_warns(self):
        content = HEADER
        content += event_row(start="06:00", end="10:00")
        content += event_row(start="10:00", end="10:30",
                             status="on_duty_not_driving")
        content += event_row(start="10:30", end="14:00")
        _, findings, _ = audit(content)
        self.assertEqual(errors(findings), [])
        self.assertEqual(len(warnings(findings)), 1)
        self.assertEqual(warnings(findings)[0].rule, hos.RULE_SHORT_HAUL)
        self.assertIn("short-haul", warnings(findings)[0].message)

    def test_driving_after_cutoff_does_not_warn(self):
        content = HEADER
        content += event_row(start="06:00", end="06:30",
                             status="on_duty_not_driving")
        content += event_row(start="06:30", end="11:00")
        content += event_row(start="11:00", end="17:30", status="sleeper")
        content += event_row(start="17:30", end="19:00")
        _, findings, _ = audit(content)
        self.assertEqual(errors(findings), [])
        self.assertEqual(warnings(findings), [])

    def test_custom_short_haul_hours_flag(self):
        content = HEADER
        content += event_row(start="06:00", end="10:00")
        content += event_row(start="10:00", end="10:30",
                             status="on_duty_not_driving")
        content += event_row(start="10:30", end="14:00")
        _, default_findings, _ = audit(content)
        self.assertEqual(len([item for item in warnings(default_findings)
                              if item.rule == hos.RULE_SHORT_HAUL]), 1)
        _, flagged_findings, _ = audit(content, short_haul_hours=7.0)
        self.assertEqual([item for item in warnings(flagged_findings)
                          if item.rule == hos.RULE_SHORT_HAUL], [])

    def test_warning_never_changes_an_error(self):
        content = HEADER
        content += event_row(start="06:00", end="10:00", certified="no")
        content += event_row(start="10:00", end="10:30",
                             status="on_duty_not_driving", certified="no")
        content += event_row(start="10:30", end="14:00", certified="no")
        _, findings, _ = audit(content)
        self.assertEqual(rules(errors(findings)), [hos.RULE_CERT])
        self.assertEqual(len([item for item in warnings(findings)
                              if item.rule == hos.RULE_SHORT_HAUL]), 1)

    def test_day_totals_without_events_do_not_warn(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 break_min="30"))
        self.assertEqual([item for item in warnings(findings)
                          if item.rule == hos.RULE_SHORT_HAUL], [])

    def test_cli_flag(self):
        content = HEADER
        content += event_row(start="06:00", end="10:00")
        content += event_row(start="10:00", end="10:30",
                             status="on_duty_not_driving")
        content += event_row(start="10:30", end="14:00")
        path = write_csv(content)
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(hos.main([path, "--as-of", "2026-12-04",
                                       "--json"]), 0)
        report = json.loads(output.getvalue())
        flagged = [item for item in report["findings"]
                   if item["rule"] == hos.RULE_SHORT_HAUL]
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]["severity"], "warning")


class TestCycleRule(unittest.TestCase):
    def test_cycle_exactly_at_limit_passes(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 cycle8="70.0",
                                                 break_min="30"))
        self.assertEqual(errors(findings), [])

    def test_cycle_over_limit_fails(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 cycle8="70.5",
                                                 break_min="30"))
        self.assertEqual(rules(errors(findings)), [hos.RULE_CYCLE])
        self.assertEqual(errors(findings)[0].over_minutes, 30)

    def test_restart_resets_cycle(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 cycle8="75.0",
                                                 break_min="30",
                                                 restart="yes"))
        self.assertEqual(errors(findings), [])

    def test_cycle_60_uses_7day_column(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 cycle7="61.0",
                                                 break_min="30",
                                                 limit="60"),
                               cycle=60)
        self.assertEqual(rules(errors(findings)), [hos.RULE_CYCLE])

    def test_cycle_70_ignores_7day_column(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 cycle7="61.0",
                                                 cycle8="50.0",
                                                 break_min="30"),
                               cycle=70)
        self.assertEqual(errors(findings), [])

    def test_row_cycle_limit_overrides_flag(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 cycle7="61.0",
                                                 break_min="30",
                                                 limit="60"),
                               cycle=70)
        self.assertEqual(rules(errors(findings)), [hos.RULE_CYCLE])

    def test_cycle_within_5_hours_warns(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 cycle8="68.5",
                                                 break_min="30"))
        self.assertEqual(errors(findings), [])
        self.assertEqual(len(warnings(findings)), 1)
        self.assertEqual(warnings(findings)[0].rule, hos.RULE_CYCLE)


class TestMissingLogsAndCertification(unittest.TestCase):
    def test_missing_day_in_range_is_error(self):
        content = HEADER
        content += day_row(log_date="2026-12-02", driving="8.0",
                           on_duty="10.0", break_min="30")
        content += day_row(log_date="2026-12-04", driving="8.0",
                           on_duty="10.0", break_min="30")
        _, findings, _ = audit(content)
        missing = [item for item in errors(findings)
                   if item.rule == hos.RULE_LOG]
        self.assertEqual(len(missing), 1)
        self.assertEqual(str(missing[0].log_date), "2026-12-03")

    def test_no_missing_days_when_complete(self):
        content = HEADER
        for day in ("2026-12-02", "2026-12-03", "2026-12-04"):
            content += day_row(log_date=day, driving="8.0", on_duty="10.0",
                               break_min="30")
        _, findings, _ = audit(content)
        self.assertEqual(errors(findings), [])

    def test_uncertified_day_is_error(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 break_min="30",
                                                 certified="no"))
        self.assertEqual(rules(errors(findings)), [hos.RULE_CERT])

    def test_blank_certified_is_uncertified(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 break_min="30",
                                                 certified=""))
        self.assertEqual(rules(errors(findings)), [hos.RULE_CERT])

    def test_stale_log_warns_when_as_of_is_far_ahead(self):
        content = HEADER + day_row(log_date="2026-12-01", driving="8.0",
                                   on_duty="10.0", break_min="30")
        _, findings, _ = audit(content, as_of=date(2026, 12, 4))
        stale = [item for item in warnings(findings)
                 if "no log since" in item.message]
        self.assertEqual(len(stale), 1)

    def test_no_stale_warning_one_day_after_last_log(self):
        content = HEADER + day_row(log_date="2026-12-03", driving="8.0",
                                   on_duty="10.0", break_min="30")
        _, findings, _ = audit(content, as_of=date(2026, 12, 4))
        stale = [item for item in warnings(findings)
                 if "no log since" in item.message]
        self.assertEqual(stale, [])


class TestImpossibleDays(unittest.TestCase):
    def test_driving_plus_on_duty_over_24_fails(self):
        _, findings, _ = audit(HEADER + day_row(driving="12.0",
                                                 on_duty="13.0",
                                                 break_min="30"))
        record = [item for item in errors(findings)
                  if item.rule == hos.RULE_RECORD
                  and "over 24 hours" in item.message]
        self.assertEqual(len(record), 1)

    def test_driving_with_zero_on_duty_fails(self):
        _, findings, _ = audit(HEADER + day_row(driving="5.0",
                                                 on_duty="0",
                                                 break_min="30"))
        record = [item for item in errors(findings)
                  if item.rule == hos.RULE_RECORD
                  and "zero on-duty" in item.message]
        self.assertEqual(len(record), 1)

    def test_overlapping_events_fail(self):
        content = HEADER
        content += event_row(start="06:00", end="12:00")
        content += event_row(start="11:00", end="15:00",
                             status="on_duty_not_driving")
        _, findings, _ = audit(content)
        record = [item for item in errors(findings)
                  if item.rule == hos.RULE_RECORD
                  and "overlap" in item.message]
        self.assertEqual(len(record), 1)

    def test_24_hour_boundary_passes(self):
        _, findings, _ = audit(HEADER + day_row(driving="11.0",
                                                 on_duty="13.0",
                                                 break_min="30"))
        record = [item for item in errors(findings)
                  if item.rule == hos.RULE_RECORD]
        self.assertEqual(record, [])


class TestBadData(unittest.TestCase):
    def test_negative_hours_is_error(self):
        _, findings, _ = audit(HEADER + day_row(driving="-1.0",
                                                 on_duty="10.0",
                                                 break_min="30"))
        bad = [item for item in errors(findings)
               if "negative" in item.message]
        self.assertEqual(len(bad), 1)

    def test_end_before_start_is_error(self):
        content = HEADER + event_row(start="08:00", end="07:00")
        _, findings, _ = audit(content)
        bad = [item for item in errors(findings)
               if "not after event_start" in item.message]
        self.assertEqual(len(bad), 1)

    def test_unknown_duty_status_is_error(self):
        content = HEADER + event_row(status="waiting")
        _, findings, _ = audit(content)
        bad = [item for item in errors(findings)
               if "unknown duty_status" in item.message]
        self.assertEqual(len(bad), 1)

    def test_missing_cycle_limit_is_error(self):
        _, findings, _ = audit(HEADER + day_row(driving="8.0",
                                                 on_duty="10.0",
                                                 break_min="30",
                                                 limit=""))
        bad = [item for item in errors(findings)
               if "missing cycle_limit" in item.message]
        self.assertEqual(len(bad), 1)

    def test_unparseable_log_date_is_error(self):
        _, findings, _ = audit(HEADER + day_row(log_date="not-a-date",
                                                 driving="8.0",
                                                 on_duty="10.0",
                                                 break_min="30"))
        bad = [item for item in errors(findings)
               if "unparseable log_date" in item.message]
        self.assertEqual(len(bad), 1)

    def test_missing_driver_id_is_error(self):
        _, findings, _ = audit(HEADER + day_row(driver="", driving="8.0",
                                                 on_duty="10.0",
                                                 break_min="30"))
        bad = [item for item in errors(findings)
               if "no driver_id" in item.message]
        self.assertEqual(len(bad), 1)

    def test_bad_row_never_crashes_the_run(self):
        content = HEADER
        content += day_row(log_date="garbage", driving="8.0")
        content += day_row(log_date="2026-12-04", driving="8.0",
                           on_duty="10.0", break_min="30")
        _, findings, rows = audit(content)
        self.assertEqual(rows, 2)
        self.assertEqual(len(errors(findings)), 1)


class TestSummaryAndOutput(unittest.TestCase):
    def test_repeat_offender_ranking(self):
        content = HEADER
        content += day_row(driver="D001", log_date="2026-12-04",
                           driving="12.0", on_duty="13.0", break_min="30")
        content += day_row(driver="D002", log_date="2026-12-04",
                           driving="8.0", on_duty="10.0", cycle8="75.0",
                           break_min="30")
        content += day_row(driver="D002", log_date="2026-12-03",
                           driving="8.0", on_duty="10.0", cycle8="72.0",
                           break_min="30")
        days, findings, rows = audit(content)
        summary = hos.summarize(days, findings, rows)
        self.assertEqual(summary["rows"], 3)
        self.assertEqual(summary["drivers"], 2)
        self.assertEqual(summary["days"], 3)
        self.assertEqual(summary["per_driver"][0]["driver_id"], "D002")
        self.assertEqual(summary["per_driver"][0]["errors"], 2)
        self.assertEqual(summary["per_driver"][0]["over_minutes"], 420)
        self.assertEqual(summary["per_driver"][0]["worst_day"],
                         "2026-12-04")
        self.assertEqual(summary["per_driver"][1]["driver_id"], "D001")
        self.assertEqual(summary["per_driver"][1]["over_minutes"], 60)

    def test_json_output_shape(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        days, findings, rows = hos.parse_csv(path)
        findings = list(findings)
        findings.extend(hos.audit(days, AS_OF))
        summary = hos.summarize(days, findings, rows)
        report = json.loads(hos.render_json(days, findings, summary))
        self.assertEqual(report["rows"], 25)
        self.assertEqual(report["errors"], 12)
        self.assertEqual(report["warnings"], 2)
        self.assertEqual(len(report["findings"]), 14)
        self.assertEqual(report["findings"][0]["rule"], hos.RULE_RECORD)
        self.assertEqual(report["per_driver"][0]["driver_id"], "D002")

    def test_check_exit_codes(self):
        clean = os.path.join(EXAMPLES, "clean.csv")
        sample = os.path.join(EXAMPLES, "sample.csv")
        warnings_only = os.path.join(EXAMPLES, "warnings-only.csv")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(hos.main([clean, "--as-of", "2026-12-04",
                                       "--check"]), 0)
            self.assertEqual(hos.main([clean, "--check"]), 0)
            self.assertEqual(hos.main([sample, "--as-of", "2026-12-04",
                                       "--check"]), 1)
            self.assertEqual(hos.main([warnings_only, "--as-of",
                                       "2026-12-04", "--check"]), 0)
            self.assertEqual(hos.main([warnings_only, "--as-of",
                                       "2026-12-04", "--check",
                                       "--strict"]), 1)
            self.assertEqual(hos.main([warnings_only, "--check"]), 0)
            self.assertEqual(hos.main([warnings_only, "--check",
                                       "--strict"]), 1)

    def test_out_flag_writes_file(self):
        clean = os.path.join(EXAMPLES, "clean.csv")
        handle = tempfile.NamedTemporaryFile("w", suffix=".txt",
                                             delete=False)
        handle.close()
        with redirect_stdout(io.StringIO()):
            code = hos.main([clean, "--as-of", "2026-12-04",
                             "--out", handle.name])
        self.assertEqual(code, 0)
        with open(handle.name, encoding="utf-8") as saved:
            self.assertIn("All logs clean.", saved.read())

    def test_bad_as_of_returns_2(self):
        clean = os.path.join(EXAMPLES, "clean.csv")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(hos.main([clean, "--as-of", "not-a-date"]), 2)

    def test_missing_file_returns_2(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(hos.main(["/nonexistent/logs.csv"]), 2)


class TestExamples(unittest.TestCase):
    def test_driver_filter(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(hos.main([path, "--as-of", "2026-12-04", "--json",
                                       "--drivers", "D001"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["drivers"], 1)
        self.assertEqual(report["days"], 5)
        self.assertEqual(report["errors"], 5)
        self.assertEqual([d["driver_id"] for d in report["per_driver"]], ["D001"])

    def test_sample_counts(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        days, findings, rows = hos.parse_csv(path)
        findings = list(findings)
        findings.extend(hos.audit(days, AS_OF))
        summary = hos.summarize(days, findings, rows)
        self.assertEqual(summary["rows"], 25)
        self.assertEqual(summary["drivers"], 3)
        self.assertEqual(summary["days"], 17)
        self.assertEqual(summary["errors"], 12)
        self.assertEqual(summary["warnings"], 2)
        self.assertEqual(summary["violations_by_rule"], {
            "395.3(a)(2)": 1,
            "395.3(a)(3)(i)": 2,
            "395.3(a)(3)(ii)": 1,
            "395.3(b)": 2,
            "395.30": 1,
            "395.8(a)": 4,
            "395.8(k)(2)": 1,
        })

    def test_clean_counts(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        days, findings, rows = hos.parse_csv(path)
        findings = list(findings)
        findings.extend(hos.audit(days, AS_OF))
        summary = hos.summarize(days, findings, rows)
        self.assertEqual((summary["rows"], summary["drivers"],
                          summary["days"], summary["errors"],
                          summary["warnings"]), (6, 2, 6, 0, 0))

    def test_warnings_only_counts(self):
        path = os.path.join(EXAMPLES, "warnings-only.csv")
        days, findings, rows = hos.parse_csv(path)
        findings = list(findings)
        findings.extend(hos.audit(days, AS_OF))
        summary = hos.summarize(days, findings, rows)
        self.assertEqual((summary["rows"], summary["drivers"],
                          summary["days"], summary["errors"],
                          summary["warnings"]), (8, 2, 6, 0, 9))

    def test_over_limit_minutes_by_rule_table(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        days, findings, rows = hos.parse_csv(path)
        findings = list(findings)
        findings.extend(hos.audit(days, AS_OF))
        summary = hos.summarize(days, findings, rows)
        text = hos.render_text(days, findings, summary)
        self.assertIn("Over-limit minutes by rule:", text)
        self.assertIn("395.3(a)(3)(i)  90", text)
        self.assertIn("395.3(a)(2)  30", text)
        self.assertIn("395.3(a)(3)(ii)  60", text)
        self.assertIn("395.3(b)  180", text)


if __name__ == "__main__":
    unittest.main()
