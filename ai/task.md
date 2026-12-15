Created: 2026 July 29

# Task List

All open work: open triples, items not yet raised as a triple, and
deferred or parked items (governance P00.20). A row is removed once its
outcome is recorded (a closed triple, or an explicit drop).

| ID | Item | Status | References |
| --- | --- | --- | --- |
| — | In-car normal use (audit-36b6ea95 Session I); vehicle not yet prepared. General regression check on version 0.5.0 or later | Deferred (2026-11-12) — in-car tests not possible yet | `ai/workspace/test/closed/test-36b6ea95-on-device-verification.md` §4.9 |
| — | New work: automatic recovery from the stuck Bluetooth state. After an out-of-range link loss (2026-10-08 13:45) every reconnect failed with EBUSY ('Device or resource busy') for 2.5 min, including after the adapter was back in range; GTach correctly reported 'bluetooth wedged - reset required', but only a Pi reset restored the link. Scope (e.g. controller reset via btmgmt/hciconfig, or RFCOMM/ACL release, before falling back to operator reset) to be decided | Deferred — after 1.0; reverses the issue-5e7a03c4 host-action constraint; needs owner design decision and device reproduction (proposal-f8d0064b D3). Not reproduced in device sessions A and B (2026-11-12). An adapter whose radio is off no longer escalates to "wedged" (`change-76ef5387`, closed) | `comm/transport.py`, `comm/rfcomm.py`; related `issue-5e7a03c4`; evidence `logs/error.log` 2026-10-08 13:45–13:48 |
| — | Existing `black`, `isort` and `flake8` findings in `tests/` (3 files to reformat, 1 import order, 5 × F401, 1 × E731); `src/` is clean | Deferred — after 1.0; out of scope of run f8d0064b (D7); one mechanical formatting change | `report-f8d0064b-run-log` §2.0 |
| — | Validation hook (governance P00.18) is not provisioned: `.claude/settings.json` and `.claude/hooks/run-tests.sh` do not exist; the canonical hook assumes `tests/<component>/`, GTach tests are flat | Deferred — owner decision (D8): provision an adapted hook, or record a standing exemption. Progressive validation (P15.15) is run manually meanwhile | `proposal-f8d0064b` D8 |
| — | `requirements-gtach-master.md` predates the source in places (macOS development mode, layout switching by swipe, BluetoothManager-era wording); the traceability matrix therefore has no requirement rows | Deferred — after 1.0; owner review of the requirements baseline (P11.6), then populate matrix §2.0 and §3.0 | `ai/workspace/trace/trace-traceability-matrix-master.md` §1.0 |
| — | `src/devop.md`: stale notes inside `src/` (version 0.2.2, removed log files); not packaged | Deferred — after 1.0; owner decides: delete, or move to `docs/` | `audit-bce0d69a` L04 |
| — | `display/manager.py`: three comments cite `issue-<pending>`; the long-press handler logs 'Double tap handling error' | Deferred — after 1.0; cosmetic `src/` change | `audit-bce0d69a` L06 |
| — | Updates directory, probation marker and stack-dump default path are fixed under `/opt/gtach` and do not follow `GTACH_HOME` | Deferred — after 1.0; needs a matching change of `bin/gtach-preflight.sh` | `audit-bce0d69a` L07 |
| — | No tests for `utils/ack_state.py`; updater covered for version ordering and staging only | Deferred — after 1.0 | `audit-bce0d69a` L08 |
| — | `bin/build.sh` accepts only X.Y.Z at its version prompt (a pre-release is kept with Enter); README §3.1 'Updates' installs the head of `main`, not the latest release | Deferred — after 1.0 | `audit-bce0d69a` L09 |
| — | `pyproject.toml`: `project.license` table and license classifier are deprecated by setuptools (builds unsupported after 2027-02-18); classifier `Development Status :: 4 - Beta` | Deferred — after 1.0 and before 2027-02-18: SPDX `license = "MIT"`, `setuptools>=77`; owner decides the status classifier at 1.0.0 | `audit-bce0d69a` L05, L10 |
| — | Status dot (240, 60) and, from v2.2, the reconnect indicator overlap the 4000 RPM tick and numeral on gauges with an 8000 RPM full scale (profiles `generic_turbo_4cyl`, `generic_na_4cyl`); `abarth_595_turismo` (7000) is clear | Open — not yet raised as a triple | `design-b8c9d0e1` §5.7 |
| — | `ThreadManager.data_available` is set by `OBDProtocol._protocol_loop` for every sample but never waited on or cleared anywhere in `src/gtach`; the display polls `message_queue` per frame instead. Apparently a dead signal | Open — not yet raised as a triple; found by static reading (ripgrep), confidence high | `comm/obd.py`, `core/thread.py`; `docs/comm-flow.md` §10.0 item 1 |
| — | The 0.02 s fast poll interval (`TRANSPORT_FAST`: `simbt`, `simtcp`, `tcp`) is applied only by `app.py` `_start_obd` (setup path). `tcp` and `simtcp` are forced transports and start through `_start_normal_mode`, which uses the 0.05 s default; only `simbt` polls at 0.02 s | Open — not yet raised as a triple; found by static reading, confidence high; verify by logging `poll_interval_s` at start-up against the emulator | `app.py`, `comm/transport.py`; `docs/comm-flow.md` §10.0 item 2 |

---

Copyright (c) 2026 William Watson. MIT License.
