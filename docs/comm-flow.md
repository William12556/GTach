# GTach Communication Control Flow

Created: 2026 12 15

## Table of Contents

- [1.0 Overview](#10-overview)
- [2.0 Components](#20-components)
- [3.0 Threads and Shared State](#30-threads-and-shared-state)
- [4.0 Flow: Start-up](#40-flow-start-up)
- [5.0 Flow: Connect and Supervise](#50-flow-connect-and-supervise)
- [6.0 Flow: Adapter Initialisation](#60-flow-adapter-initialisation)
- [7.0 Flow: RPM Sample to Gauge](#70-flow-rpm-sample-to-gauge)
- [8.0 Flow: Link Loss and Recovery](#80-flow-link-loss-and-recovery)
- [9.0 Flow: Discovery and Pairing](#90-flow-discovery-and-pairing)
- [10.0 Observations](#100-observations)
- [11.0 Glossary](#110-glossary)
- [Version History](#version-history)

---

## 1.0 Overview

### 1.1 Purpose

This document traces the control flow of `src/gtach/comm/` as a sequence of procedural steps. Each step names the function that performs it, so a reader can follow a path through the class structure without tracing inheritance, callbacks and threads by hand.

### 1.2 How to Read

- Steps are numbered in execution order. `→` means "calls".
- `Class.method` names the method; the file is given in §2.0.
- Long methods carry matching step labels in the source (`# 1.`, `# 2.`, ...). The numbers in §5.0–§9.0 match those labels.
- This document describes behaviour as read from the source on its creation date. The source is authoritative where the two differ.

[Return to Table of Contents](#table-of-contents)

---

## 2.0 Components

| File | Role |
|---|---|
| `transport.py` | `OBDTransport` base class: connect, send/receive, timeout counting, link supervision (`reconnect_indefinitely`). `select_transport` factory. |
| `rfcomm.py` | `RFCOMMTransport`: Bluetooth socket primitives (`_open`, `_close`, `_write`, `_read`). |
| `tcp_transport.py` | `TCPTransport`: TCP socket primitives, for the ELM327 emulator. |
| `serial_transport.py` | `SerialTransport`: pyserial primitives and serial port discovery. |
| `sim_transport.py` | `SimTransport`: overrides the whole transport and returns synthetic ELM327 replies. |
| `obd.py` | `OBDProtocol`: adapter initialisation and the RPM polling loop. |
| `models.py` | `BluetoothDevice`: the persisted device record. |
| `device_store.py` | `DeviceStore`: saved devices and the primary device; shared instance via `get_device_store()`. |
| `pairing.py` | `BluetoothPairing`: discovery and pairing, used by setup. |
| `system_bluetooth.py` | `hcitool` / `bluetoothctl` back end for `pairing.py` when PyBluez is absent. |
| `sim_bluetooth.py` | `SimBluetoothPairing`: simulated discovery and pairing for `--transport simbt`. |

### 2.1 Class Structure

`OBDTransport` holds the full connection logic. A subclass supplies only four primitives: how to open, close, write and read a handle. When the base class calls `self._open()`, control goes to the subclass in use (`RFCOMMTransport`, `TCPTransport` or `SerialTransport`). `SimTransport` is the exception: it replaces `connect`, `disconnect`, `send_command` and `is_connected` entirely.

[Return to Table of Contents](#table-of-contents)

---

## 3.0 Threads and Shared State

### 3.1 Threads

| Thread (ThreadManager name) | Runs | Stopped by |
|---|---|---|
| `transport` | `OBDTransport.reconnect_indefinitely` | `OBDTransport.disconnect` |
| `obd_protocol` | `OBDProtocol._protocol_loop` | `OBDProtocol._signal_stop` |
| `display` | `DisplayManager._display_loop` (outside comm) | `DisplayManager.stop` |

Each thread reports a heartbeat to `ThreadManager`; `WatchdogMonitor` acts on a missing heartbeat (warning at 15 s).

### 3.2 Shared State Between Threads

The threads do not call each other. They communicate only through the following:

| State | Written by | Read by | Meaning |
|---|---|---|---|
| `OBDTransport._state` / `_handle` | `transport` thread; `obd_protocol` on I/O failure | all | Whether a link is open. Read through `is_connected()`. |
| `OBDTransport._last_failure_cause` | `transport` and `obd_protocol` threads | `display` | Text shown on the DISCONNECTED screen. |
| `ThreadManager.message_queue` (max 5) | `obd_protocol` | `display` | RPM samples (`OBDResponse`). |
| `OBDProtocol._vehicle_silent_ts` | `obd_protocol` | `display` | Evidence for the Engine off state. |
| `OBDTransport._shutdown` | `disconnect()` | `transport` thread | Ends the transport's life. |

The display reaches the transport and protocol only through callbacks that `app.py` injects (`_link_connected_callback`, `_link_cause_callback`, `_vehicle_silent_callback`, `_retry_interval_callback`).

[Return to Table of Contents](#table-of-contents)

---

## 4.0 Flow: Start-up

### 4.1 Normal Mode (a primary device is saved, or `--transport tcp|serial|simtcp`)

1. `GTachApplication.start` → `_start_normal_mode`.
2. Create and start `DisplayManager` (splash screen).
3. `select_transport(platform, args)` chooses the transport:
   - `simtcp` / `simbt` → `SimTransport`
   - `tcp` → `TCPTransport(host, port)`
   - `serial` → `SerialTransport(port)`
   - `rfcomm`, or no argument on a Raspberry Pi → `_get_rfcomm` → `RFCOMMTransport(primary device MAC)`; raises `TransportError` if no device is saved.
4. Create `OBDProtocol(transport, thread_manager)`; this registers the `obd_protocol` thread.
5. Start the watchdog.
6. Start the `transport` thread on `reconnect_indefinitely` (§5.0).
7. Start the `obd_protocol` thread on `_protocol_loop` (§6.0, §7.0).

### 4.2 Setup Mode (no primary device, or `--transport rfcomm|simbt`)

1. `GTachApplication.start` → `_start_setup_mode`.
2. Setup screens run discovery and pairing (§9.0).
3. On completion, `SetupDisplayManager` calls `GTachApplication._on_setup_complete` → `_start_obd`.
4. `_start_obd` repeats §4.1 steps 3–7, with two differences:
   - The poll interval is 0.02 s for transports in `TRANSPORT_FAST`, otherwise 0.05 s.
   - `adapter_pre_initialised` is True if setup already reset the adapter with ATZ; initialisation then skips ATZ (§6.0 step 1).

[Return to Table of Contents](#table-of-contents)

---

## 5.0 Flow: Connect and Supervise

Thread: `transport`. Function: `OBDTransport.reconnect_indefinitely`. It returns only when `disconnect()` sets `_shutdown`.

1. **Try to connect** → `connect()`:
   1. Mark the state CONNECTING.
   2. Open a handle → `self._open()` (subclass). None means no device was found.
   3. Publish the handle and mark CONNECTED, unless `disconnect()` was called during the open.
   4. On an I/O error, classify the cause from errno (`_classify_connect_error`). Count consecutive failures. After 6 failures with a controller present, report `bluetooth wedged - reset required` (RFCOMM only).
   5. Discard the handle and store the cause in `_last_failure_cause`.
2. **Connected**: poll `is_connected()` every 1.0 s and send a heartbeat, until the link drops.
3. **Link lost**: wait `retry_delay` (5.0 s), then return to step 1.
4. **Connect failed**: wait `retry_delay`, then return to step 1.

All waits use `wait_for_event` on `_shutdown`, so a shutdown is observed within one wait slice.

[Return to Table of Contents](#table-of-contents)

---

## 6.0 Flow: Adapter Initialisation

Thread: `obd_protocol`. Function: `OBDProtocol._initialize_protocol`, called from `_protocol_loop` step 2.

1. **Reset**: send `ATZ` (5 s timeout). If setup already reset the adapter, skip `ATZ` and settle for 1.5 s instead.
2. **Configure**: `ATE0` (echo off), `ATL0` (line feeds off), `ATS0` (spaces off), `ATSP0` (automatic protocol).
3. **Ask the vehicle**: send `0100` (5 s timeout) → `_classify_0100`.
   - Reply contains `4100` → the vehicle answered.
   - Any other reply (`NO DATA`, `?`, `7F ...`) → the vehicle is silent; set `_vehicle_silent_ts`; log at most once per 60 s.
   - No reply and the link is down → link lost, not a silent vehicle.
4. **Success**: clear the silent-vehicle state and set `_adapter_initialised`.

On failure, `_protocol_loop` waits 2.0 s and tries again.

Every command passes through `OBDProtocol._send_command` → `OBDTransport.send_command`:

1. Capture the handle under the lock; return None if not connected.
2. Encode the command as ASCII with a trailing CR.
3. Discard stale bytes left by an earlier command (`_discard_input`).
4. Set the timeout and write the command (`_write`, subclass).
5. Read (`_read`, subclass) until the `>` prompt or the deadline (timeout + 1.0 s).
6. Cut the reply at the prompt, decode it, and reset the consecutive-timeout count.
7. Failure paths: a timeout → `_record_timeout` (§8.0); an I/O error → mark disconnected and discard the handle.

[Return to Table of Contents](#table-of-contents)

---

## 7.0 Flow: RPM Sample to Gauge

Thread: `obd_protocol`. Function: `OBDProtocol._protocol_loop`.

1. **Wait for the link**: while `transport.is_connected()` is False, sleep 0.1 s.
2. **Initialise** the adapter (§6.0).
3. **Poll while connected**, once per poll interval:
   1. Request one sample → `_request_rpm` → `send_command("010C")`. A reply is accepted only if it decodes to mode `41`, PID `0C` and at least two data bytes.
   2. No sample: if none has arrived for 2.0 s, re-check the vehicle with `0100` only (`_recheck_vehicle`), repeated every 2.0 s until it answers.
   3. Sample: clear `_vehicle_silent_ts` and put the `OBDResponse` on `message_queue`. If the queue is full, drop the oldest sample first.
4. **Link lost or stop requested**: clear `_adapter_initialised`, so the next connection runs the full initialisation.

Thread: `display`. Function: `DisplayManager._drain_samples`, called once per frame.

5. Take every sample from `message_queue`; keep only the latest.
6. Compute RPM = (256 × A + B) / 4 from the two data bytes.
7. Record the arrival time (`_note_sample`); the gauge then smooths and draws the value.

[Return to Table of Contents](#table-of-contents)

---

## 8.0 Flow: Link Loss and Recovery

### 8.1 Detection

The comm layer detects a lost link by three routes. Each closes the handle and sets `_last_failure_cause`:

| Route | Where | Cause shown |
|---|---|---|
| Peer closed the connection (empty read on a socket) | `send_command` → `drop_link` | `adapter closed the connection` |
| 5 consecutive command timeouts (about 5.4 s) | `_record_timeout` → `drop_link` | `adapter stopped responding` |
| I/O error on the live handle | `send_command` exception handler | errno-derived cause |

Independently, the display declares the link lost when no sample has arrived for 2.0 s (`LINK_LOSS_TIMEOUT`), and shows the DISCONNECTED screen or the Engine off symbol.

### 8.2 Recovery

1. `is_connected()` turns False.
2. `transport` thread: the supervising poll in §5.0 step 2 ends; wait 5.0 s; reconnect (§5.0 step 1).
3. `obd_protocol` thread: the polling loop in §7.0 step 3 ends; `_adapter_initialised` is cleared; the loop waits for the link (§7.0 step 1) and then runs the full initialisation, including `ATZ`.
4. `display` thread: the link counts as recovered after 2 samples arrive within 2.0 s of each other.

### 8.3 `drop_link` Versus `disconnect`

- `drop_link()` closes the current link only. `reconnect_indefinitely` keeps running and reconnects.
- `disconnect()` sets `_shutdown`, which nothing clears. The `transport` thread exits. It is used at shutdown and when re-entering setup from the DISCONNECTED screen.

[Return to Table of Contents](#table-of-contents)

---

## 9.0 Flow: Discovery and Pairing

These run during setup, on worker threads started by `display/setup_components/bluetooth/interface.py`. `pairing.py` uses PyBluez when installed; otherwise it uses `system_bluetooth.py`. `--transport simbt` substitutes `SimBluetoothPairing`.

### 9.1 Discovery — `BluetoothPairing.discover_elm327_devices`

1. Normalise the timeout (default 30 s).
2. Split the scan into chunks of up to 4 s, so progress can be reported.
3. For each chunk: report progress; scan (`bluetooth.discover_devices`); classify each device by name (`_classify_device`); report each new device.
4. Stop early once a device classified as highly likely ELM327 is found.
5. On cancel, return at once. Otherwise, if no ELM327-like device was found, offer the named devices classified UNKNOWN instead.

### 9.2 Pairing — `BluetoothPairing.pair_device`

1. Open an RFCOMM socket to the device on channel 1 (10 s timeout).
2. Verify the adapter (`_test_basic_communication`): `ATZ` must answer with `ELM`; then `ATE0`; then `ATSP0` must answer `OK`.
3. Close the socket. On success, setup saves the device as primary in `DeviceStore`.

### 9.3 Post-pairing Check

`interface.py` (`verify_obd_connection`) then opens an `RFCOMMTransport` and sends `ATZ`. A reply sets the flag that lets `OBDProtocol` skip `ATZ` later (§4.2, §6.0 step 1). Causes `bluetooth link busy` and `connection reset by adapter` are retried.

[Return to Table of Contents](#table-of-contents)

---

## 10.0 Observations

Found while tracing the flow. Recorded for review; no change has been made.

1. **`data_available` is set but not read.** `OBDProtocol._protocol_loop` sets `ThreadManager.data_available` for each sample. A search of `src/gtach` found no wait on, or clear of, this event. The display polls `message_queue` once per frame instead. Confidence: high (search evidence).
2. **The fast poll interval does not reach `tcp` or `simtcp`.** `TRANSPORT_FAST` lists `simbt`, `simtcp` and `tcp` at 0.02 s. Only `_start_obd` (setup path) applies it. `tcp` and `simtcp` are forced transports and start through `_start_normal_mode`, which uses the 0.05 s default. In practice only `simbt` polls at 0.02 s. Confidence: high (read from `app.py`); verifiable by logging `poll_interval_s` at start-up.
3. **`_request_rpm` is called with the default 1.0 s timeout**, while `send_command` defaults to 2.0 s. This is consistent with the `_MAX_CONSECUTIVE_TIMEOUTS` rationale (1.0 s per command), and is noted only so readers do not assume the 2.0 s default applies.

[Return to Table of Contents](#table-of-contents)

---

## 11.0 Glossary

| Term | Meaning |
|---|---|
| ELM327 | OBD-II adapter chip that accepts AT commands and OBD requests over a serial link. |
| AT command | ELM327 configuration command (`ATZ` reset, `ATE0` echo off, `ATSP0` automatic protocol). |
| `0100` / `4100` | Request for supported PIDs / positive reply. Used as the "vehicle is answering" test. |
| `010C` / `410C` | Engine RPM request / reply. RPM = (256 × A + B) / 4. |
| Handle | The open socket or serial port held by a transport. |
| Heartbeat | Periodic liveness report from a thread to `ThreadManager`. |
| RFCOMM | Bluetooth serial-port protocol used by the ELM327 adapter. |

[Return to Table of Contents](#table-of-contents)

---

## Version History

| Version | Date | Notes |
|---|---|---|
| 1.0 | 2026-12-15 | Initial document: comm module control flow, threads, shared state and observations |

---

Copyright (c) 2026 William Watson. MIT License.
