# CLAUDE.md — Project conventions for AI assistants

## Data provenance rule

**Never fabricate, invent, or assume external values. Never write a "verified by user" claim
that the user did not explicitly give.**

Every value that comes from the real world (timetables, measurements, stop positions, run times,
etc.) must carry:

```yaml
value: <the value>
source: <filename, URL, or primary document>
retrieved: <YYYY-MM-DD>
verified: true   # or false if you are not certain
```

If the source or date is unknown, leave it null and say so. Do not fill it with a "typical" or
"plausible" value and label it verified.

**Specific prohibitions:**
- Do not add a `verified by user` annotation unless the user wrote those words in this session.
- Do not populate a list (timetable departures, stop names, route edges, etc.) with invented or
  "typical" values. Missing data stays null.
- Do not label a value `source: "verified"` unless you have a document reference for it.
- Any result that depends on a null or nominal value must be stamped **PROVISIONAL** and must not
  be used for performance evaluation.

## Code conventions

- No training in evaluation/analysis scripts. `DO NOT train` in a task description is absolute.
- SUMO route files generated with `--provisional-length` or unverified parameters are always
  stamped PROVISIONAL in their XML header comment.
- Negative SUMO departure times are rejected at runtime even with `--xml-validation.routes never`.
  For vehicles that would have negative departure, insert on the approach lane directly.

## Background-job polling rule

- Never wait on `pgrep -f <script name>` (or any grep of a process's own command line):
  a polling loop like `until [ $(pgrep -f launch.sh) -eq 0 ]; do sleep …; done` matches
  ITSELF (and sibling pollers), so it never exits and leaks stuck shells. Instead:
  track the child PIDs you started (`kill -0 "$pid"`) or count expected output files
  (e.g. `ls results/x/*.csv | wc -l` against the known total). Launch scripts must record
  their child PIDs (e.g. to a pids file) and check completion by PID or output count.
