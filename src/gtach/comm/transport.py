"""
OBD Transport Abstraction Layer

This module defines the abstract base class for OBD transport implementations,
including state management, error handling, and a factory function for selecting
the appropriate transport based on platform and arguments.

Copyright (c) 2025 William Watson. This work is licensed under the MIT License.
"""

import argparse
import errno as _errno
import logging
import os
import select
import threading
import time
from abc import ABC
from enum import Enum, auto
from typing import Any, Callable, Optional, Tuple

from ..utils.platform import PlatformType
from ..utils.waits import wait_for_event
from .device_store import get_device_store

# The transport name set and its classifications, defined once and read
# by main.py, app.py and select_transport below.
TRANSPORT_NAMES = ("tcp", "serial", "rfcomm", "simtcp", "simbt")

# Forced transports skip setup mode. simtcp is forced while simbt routes
# through setup, which serves the pairing-simulation design.
TRANSPORT_FORCED = ("tcp", "serial", "simtcp")

# Fast transports poll at 0.02 s rather than 0.05 s.
TRANSPORT_FAST = ("simbt", "simtcp", "tcp")


# Connect failure causes by errno, so an adapter fault and a missing OBD
# dongle are told apart in the log and on the DISCONNECTED screen
# (issue-5e7a03c4).
#
# Every value is 40 characters or fewer so it renders on the 480x480
# display without truncation. A test asserts that bound over the whole
# mapping; keep any addition within it.
#
# Public so callers can recognise a link-busy failure without
# duplicating the literal.
LINK_BUSY_CAUSE = "bluetooth link busy - may need reset"

# A connect issued just after pairing can be reset (ECONNRESET) or
# aborted (ECONNABORTED) by the adapter while the pairing link closes;
# public so the post-pairing check can retry it (issue-146491ba).
LINK_RESET_CAUSE = "connection reset by adapter"

_CONNECT_FAULT_CAUSES = {
    _errno.EBUSY: LINK_BUSY_CAUSE,
    _errno.ETIMEDOUT: "connection timed out",
    _errno.EHOSTDOWN: "adapter not reachable",
    _errno.EHOSTUNREACH: "adapter not reachable",
    _errno.ENODEV: "no bluetooth controller",
    _errno.ENETDOWN: "bluetooth controller down",
    _errno.ECONNREFUSED: "connection refused by adapter",
    _errno.ECONNRESET: LINK_RESET_CAUSE,
    _errno.ECONNABORTED: LINK_RESET_CAUSE,
}

# The peer answered or was paged, so the controller is working; a
# connect failing with one of these causes is no sign of a wedge
# (issue-76ef5387).
_CONTROLLER_WORKING_CAUSES: Tuple[str, ...] = (
    _CONNECT_FAULT_CAUSES[_errno.ECONNREFUSED],
    _CONNECT_FAULT_CAUSES[_errno.EHOSTDOWN],
)

# Recorded when a link is torn down for sustained silence rather than
# failing to open, so the DISCONNECTED screen explains a mid-session
# loss (issue-5e7a03c4).
_SILENT_LINK_CAUSE = "adapter stopped responding"

# Recorded when the peer closes the link (EOF read) (issue-907de6de).
_PEER_CLOSED_CAUSE = "adapter closed the connection"

# Reported after sustained consecutive connect failures with a
# controller present. No single errno identifies a wedged controller;
# persistence is the only signal available, and it is second-order —
# which is why this is an escalation rather than a mapping entry.
_WEDGED_LINK_CAUSE = "bluetooth wedged - reset required"

# Sysfs path listing Bluetooth controllers; PlatformDetector reads it too.
_BLUETOOTH_SYSFS = "/sys/class/bluetooth"


def _bluetooth_adapter_present() -> bool:
    """Report whether a Bluetooth controller is present.

    Reads sysfs only. The transport reports faults and never acts on
    the host: no adapter reset, rfkill cycle, hciuart restart or module
    reload, and no shell invocation of any kind (issue-5e7a03c4).

    Returns:
        True if any controller is listed, False if the directory
        exists and is empty, and True if the check cannot be performed
        at all. The unknown case is deliberately optimistic: an
        unreadable sysfs must never be reported to the operator as a
        hardware fault.
    """
    try:
        if not os.path.isdir(_BLUETOOTH_SYSFS):
            return True
        return bool(os.listdir(_BLUETOOTH_SYSFS))
    except Exception:
        return True


class TransportState(Enum):
    """Enumeration of transport connection states."""

    DISCONNECTED = auto()
    """Transport is disconnected."""

    CONNECTING = auto()
    """Transport is in the process of connecting."""

    CONNECTED = auto()
    """Transport is connected and ready for communication."""

    ERROR = auto()
    """Transport encountered an error."""


class TransportError(Exception):
    """Base exception for transport-related errors."""

    pass


class TransportConnectionError(TransportError):
    """Exception raised for connection-related errors."""

    pass


class TransportTimeoutError(TransportError):
    """Exception raised for timeout-related errors."""

    pass


class ProtocolError(TransportError):
    """Exception raised for protocol-related errors."""

    pass


class OBDTransport(ABC):
    """Abstract base class for OBD transport implementations.

    Holds the connection skeleton for RFCOMM, TCP and serial. A
    subclass supplies how a handle is opened, closed, written to and
    read from; everything else is concrete here.

    send_command captures the handle under the lock once and uses that
    reference throughout, so a concurrent disconnect() produces the I/O
    error the handlers expect rather than an AttributeError on None.
    """

    # Errors a subclass's I/O raises when the handle or the peer fails.
    # Caught by connect and send_command, which mark the transport
    # disconnected and discard the handle.
    _IO_ERRORS: tuple = (OSError,)

    # Errors meaning "no response within the timeout". Logged and
    # returning None WITHOUT marking the transport disconnected. Caught
    # before _IO_ERRORS because socket.timeout is an OSError subclass.
    _TIMEOUT_ERRORS: tuple = ()

    # Whether an empty read means the peer closed the connection.
    # True for stream sockets. False for pyserial, whose read_until
    # returns b'' on timeout with the port still open.
    _EMPTY_READ_IS_EOF: bool = True

    # Consecutive read timeouts that constitute a dead peer. A command
    # timeout is 1.0 s and the observed failure cycled at ~1.07 s, so
    # five trips the threshold at ~5.4 s: above any single slow adapter
    # response, and below WatchdogMonitor's 15 s warning threshold, so
    # the link is dropped and reconnection is under way before the
    # watchdog has anything to say about it (issue-9c2f41d8).
    _MAX_CONSECUTIVE_TIMEOUTS: int = 5

    # Slack beyond the command timeout for the whole read loop. A peer
    # that keeps sending without a '>' prompt (ELM327 'SEARCHING...')
    # cannot extend one command indefinitely, which bounds the OBD
    # thread's heartbeat gap.
    _READ_DEADLINE_MARGIN_S: float = 1.0

    # Consecutive CONNECT failures after which a controller that is
    # present but never usable is reported as wedged. At the 5.0 s
    # retry interval this is ~30 s of sustained failure: above any
    # transient, and below the point an operator would reasonably keep
    # waiting without being told something is wrong.
    #
    # Deliberately separate from _MAX_CONSECUTIVE_TIMEOUTS above. That
    # counts read timeouts on an ESTABLISHED link; this counts failures
    # to establish one. Different events, different thresholds, and
    # merging them would make either one's tuning change the other's
    # behaviour.
    _MAX_CONSECUTIVE_CONNECT_FAILURES: int = 6

    # Only Bluetooth transports may report adapter faults ('no
    # bluetooth controller', the wedge cause) (audit A05). RFCOMM opts in.
    _ADAPTER_CHECKS: bool = False

    def __init__(self) -> None:
        # OBDTransport is abstract. The handle primitives below are not
        # @abstractmethod because SimTransport overrides the whole
        # skeleton and supplies none of them; this guard keeps direct
        # instantiation an error.
        if type(self) is OBDTransport:
            raise TypeError("OBDTransport is abstract and cannot be instantiated")
        self._shutdown = threading.Event()
        self._lock = threading.RLock()
        # The handle's type is per transport: socket, serial.Serial, ...
        self._handle: Any = None
        self._state = TransportState.DISCONNECTED
        self._consecutive_timeouts = 0
        self._consecutive_connect_failures = 0
        self._last_failure_cause: Optional[str] = None

    def _open(self) -> Any:
        """Open and return a connected handle.

        Returns:
            The handle, or None if no device could be resolved.
        """
        raise NotImplementedError(f"{type(self).__name__} must implement _open")

    def _close(self, handle: Any) -> None:
        """Close the given handle."""
        raise NotImplementedError(f"{type(self).__name__} must implement _close")

    def _write(self, handle: Any, data: bytes) -> None:
        """Write bytes to the given handle."""
        raise NotImplementedError(f"{type(self).__name__} must implement _write")

    def _read(self, handle: Any, n: int) -> bytes:
        """Read up to n bytes from the given handle."""
        raise NotImplementedError(f"{type(self).__name__} must implement _read")

    def _set_timeout(self, handle: Any, timeout: float) -> None:
        """Apply a read timeout to the handle. Override if it differs."""
        handle.settimeout(timeout)

    # Upper bound on reads per discard, so a peer that streams without
    # pause cannot hold a command in the discard step.
    _DISCARD_MAX_READS: int = 64

    def _discard_input(self, handle: Any) -> int:
        """Discard bytes already waiting on the handle.

        Called by send_command before each write. A reply that arrived
        after its own command timed out would otherwise be read as the
        reply to the next command, and every later command would read
        its predecessor's reply (issue-dc52c4e4). Nothing for the new
        command can be pending before it is written, so only stale
        bytes are discarded.

        The default suits stream sockets: read while select() reports
        the handle readable without waiting. An empty read means the
        peer closed; it is left for the read loop to detect. Handles
        that select() cannot take (test doubles, a closed socket)
        discard nothing. Override where the handle offers its own
        buffer reset.

        Args:
            handle: The handle captured by send_command.

        Returns:
            The number of bytes discarded.
        """
        discarded = 0
        try:
            for _ in range(self._DISCARD_MAX_READS):
                readable, _, _ = select.select([handle], [], [], 0)
                if not readable:
                    break
                data = handle.recv(4096)
                if not data:
                    break
                discarded += len(data)
        except (TypeError, ValueError, AttributeError, OSError):
            pass
        return discarded

    def _describe(self) -> str:
        """Describe the endpoint, for log messages."""
        return self.__class__.__name__

    def _acquire_handle(self) -> Any:
        """Return the handle captured under the lock.

        is_connected() reads the state under the lock and releases it,
        so a caller acting on its result is acting on a stale answer.
        Capturing the reference means a closed handle fails as an I/O
        error, which the callers handle.

        Returns:
            The handle, or None if not connected.
        """
        with self._lock:
            return self._handle

    def _discard_handle(self) -> None:
        """Close and clear the handle, acquiring the lock."""
        with self._lock:
            self._discard_handle_locked()

    def _discard_handle_locked(self) -> None:
        """Close and clear the handle. The caller holds the lock."""
        handle = self._handle
        self._handle = None
        if handle is not None:
            try:
                self._close(handle)
            except self._IO_ERRORS:
                pass

    @property
    def last_failure_cause(self) -> Optional[str]:
        """Why the most recent connect attempt failed.

        Read from the display thread while :meth:`connect` writes it
        from the transport thread, so both go through ``_lock``.

        Returns:
            A short cause string, or None when no connect has failed
            since the last success.
        """
        with self._lock:
            return self._last_failure_cause

    def _classify_connect_error(self, exc: OSError) -> str:
        """Resolve a connect failure to a named cause.

        A missing controller overrides whatever errno reported: it is
        the more specific and more actionable fact, and errno alone
        cannot discriminate a controller that is absent from a peer
        that is merely unreachable.

        Never raises, for any input including an exception carrying no
        errno at all — a diagnostic must not become a new failure
        source.

        Args:
            exc: The exception raised by the connect attempt.

        Returns:
            A short cause string, never empty.
        """
        try:
            if self._ADAPTER_CHECKS and not _bluetooth_adapter_present():
                return "no bluetooth controller"

            code = getattr(exc, "errno", None)
            if code in _CONNECT_FAULT_CAUSES:
                return _CONNECT_FAULT_CAUSES[code]
            if code is not None:
                # Unmapped: the errno NAME is still far more use than
                # discarding it, which is what happened before.
                named = _errno.errorcode.get(code)
                if named:
                    return named
            return str(exc) or "unknown connection failure"
        except Exception:
            return "unknown connection failure"

    def connect(self) -> bool:
        """Establish a connection to the OBD device.

        Returns:
            bool: True if the connection was successful, False otherwise.
        """
        logger = logging.getLogger(self.__class__.__name__)
        # 1. Mark the transport CONNECTING.
        with self._lock:
            self._state = TransportState.CONNECTING

        try:
            # 2. Open a handle (subclass primitive); None means no device.
            handle = self._open()
            if handle is None:
                with self._lock:
                    self._state = TransportState.DISCONNECTED
                return False

            # 3. Publish the handle, unless a disconnect() arrived meanwhile.
            # A disconnect() during a blocking _open() found no handle to
            # close; the handle is published only if none happened (A01).
            with self._lock:
                rejected = self._shutdown.is_set()
                if rejected:
                    self._state = TransportState.DISCONNECTED
                else:
                    self._handle = handle
                    self._state = TransportState.CONNECTED
                    self._last_failure_cause = None
                    self._consecutive_connect_failures = 0
            if rejected:
                # Never assigned to _handle, so closed here, outside the lock.
                try:
                    self._close(handle)
                except self._IO_ERRORS:
                    pass
                logger.info(
                    "Connect to %s completed after disconnect - link closed",
                    self._describe(),
                )
                return False
            logger.info("Connected to %s", self._describe())
            return True
        except self._IO_ERRORS as e:
            # 4. Failure: classify the cause, count it, escalate to wedge.
            cause = self._classify_connect_error(e)
            # A refused or unreachable peer shows a working controller, so
            # it does not count towards the wedge diagnosis (issue-76ef5387).
            controller_working = cause in _CONTROLLER_WORKING_CAUSES
            with self._lock:
                if not controller_working:
                    self._consecutive_connect_failures += 1
                failures = self._consecutive_connect_failures

            # Escalate to a wedge diagnosis once failure has persisted.
            # Guarded on the controller being present: if it is
            # genuinely absent, that is the more specific fact and must
            # not be masked. _bluetooth_adapter_present touches the
            # filesystem, so it is called outside the lock.
            #
            # The counter is NOT reset here. Unlike the read-timeout
            # counter, this one latches: the condition persists until a
            # connect succeeds, and the cause should keep reporting it.
            #
            # Causes showing a working controller are excluded: the peer
            # answered or was paged (issue-76ef5387).
            if (
                self._ADAPTER_CHECKS
                and failures >= self._MAX_CONSECUTIVE_CONNECT_FAILURES
                and cause != "no bluetooth controller"
                and cause not in _CONTROLLER_WORKING_CAUSES
                and _bluetooth_adapter_present()
            ):
                cause = _WEDGED_LINK_CAUSE

            # Append the cause only when it says something the
            # exception text does not (an errno-less socket.timeout).
            if cause != str(e):
                logger.error(
                    "Failed to connect to %s: %s (%s)", self._describe(), e, cause
                )
            else:
                logger.error("Failed to connect to %s: %s", self._describe(), e)

            # 5. Discard the handle and record the cause for the display.
            self._discard_handle()
            with self._lock:
                self._state = TransportState.DISCONNECTED
                # Set in both branches: the display has no other source.
                self._last_failure_cause = cause
            return False
        except Exception as e:
            logger.error(
                "Unexpected error during connection to %s: %s",
                self._describe(),
                e,
                exc_info=True,
            )
            self._discard_handle()
            with self._lock:
                self._state = TransportState.ERROR
            return False

    def disconnect(self) -> None:
        """Close the connection to the OBD device."""
        logger = logging.getLogger(self.__class__.__name__)
        self._shutdown.set()
        with self._lock:
            self._discard_handle_locked()
            self._state = TransportState.DISCONNECTED
        logger.info("Disconnected from %s", self._describe())

    def drop_link(self, cause: Optional[str] = None) -> None:
        """Close the current link while leaving reconnection possible.

        Records why, so the DISCONNECTED screen has an explanation in
        the mid-session case (issue-5e7a03c4).

        ``disconnect()`` ends the transport's life: it sets
        ``_shutdown``, which :meth:`reconnect_indefinitely` loops on and
        which nothing clears. ``drop_link()`` closes only the current
        link, so the supervising loop observes ``is_connected()`` go
        False and re-establishes it.

        Safe to call when nothing is connected: ``_discard_handle_locked``
        tolerates a None handle.

        Args:
            cause: Why the link was dropped. Defaults to
                ``_SILENT_LINK_CAUSE``.
        """
        logger = logging.getLogger(self.__class__.__name__)
        with self._lock:
            self._discard_handle_locked()
            self._state = TransportState.DISCONNECTED
            self._last_failure_cause = cause or _SILENT_LINK_CAUSE
        logger.info("Link to %s dropped - will attempt to reconnect", self._describe())

    def send_command(self, command: str, timeout: float = 2.0) -> Optional[str]:
        """Send a command to the OBD device and receive the response.

        Args:
            command: The OBD command to send.
            timeout: Timeout in seconds for the response.

        Returns:
            Optional[str]: The response from the device, or None if the command failed.
        """
        logger = logging.getLogger(self.__class__.__name__)
        # 1. Capture the handle; stop if not connected.
        # Captured once, before the receive loop, and used throughout.
        handle = self._acquire_handle()
        if handle is None:
            logger.warning("Cannot send command: transport is not connected")
            return None

        try:
            # 2. Encode the command (ASCII, CR-terminated).
            # Prepare the command
            encoded_cmd = (command.strip() + "\r").encode("ascii")
            logger.debug("TX: %r", encoded_cmd)

            # 3. Discard stale input left by an earlier command.
            # Discard any late reply to an earlier command, so this
            # command reads only its own reply. Known limit: a reply that
            # arrives after this discard is read as this command's reply;
            # the caller's PID check rejects one for another PID
            # (issue-dc52c4e4).
            stale = self._discard_input(handle)
            if stale:
                logger.debug("Discarded %d stale bytes before %r", stale, command)

            # 4. Bound the I/O and write the command.
            # Set timeout for response, before the write so the write
            # itself is bounded too.
            self._set_timeout(handle, timeout)
            self._write(handle, encoded_cmd)

            # 5. Read until the '>' prompt or the deadline.
            # Read response until '>' prompt is received, within a
            # monotonic deadline.
            deadline = time.monotonic() + timeout + self._READ_DEADLINE_MARGIN_S
            buf = b""
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._record_timeout(command, timeout)
                    return None
                self._set_timeout(handle, min(timeout, remaining))
                data = self._read(handle, 1024)
                if not data:
                    if self._EMPTY_READ_IS_EOF:
                        # Connection closed by the other end: close the
                        # handle and record why (issue-907de6de).
                        self.drop_link(cause=_PEER_CLOSED_CAUSE)
                        logger.error("Connection closed by device")
                        return None
                    # A timed-out read on an open port. With nothing
                    # buffered it is a timeout, so serial dead-peer
                    # detection works (issue-907de6de); otherwise return
                    # what arrived, as the serial implementation always did.
                    if not buf:
                        self._record_timeout(command, timeout)
                        return None
                    break
                buf += data
                if b">" in buf:
                    break

            # 6. Trim at the prompt, decode, reset the timeout count.
            # The reply ends at the first prompt. Bytes after it belong
            # to no command and are dropped (issue-dc52c4e4).
            prompt = buf.find(b">")
            if prompt >= 0:
                if buf[prompt + 1 :].strip():
                    logger.debug(
                        "Dropped %r after prompt for %r", buf[prompt + 1 :], command
                    )
                buf = buf[:prompt]

            # Decode and strip the response
            response = buf.decode("ascii", errors="ignore").strip()
            # Remove the trailing '>' prompt
            response = response.rstrip(">").strip()
            logger.debug("RX: %r", response)
            # Any answer at all means the peer is alive. The threshold
            # counts CONSECUTIVE silences, so an occasional slow
            # response never accumulates towards a drop.
            with self._lock:
                self._consecutive_timeouts = 0
            return response
        # 7. Failure paths: a timeout counts towards a link drop; an
        # I/O error on the live handle drops the link at once.
        except self._TIMEOUT_ERRORS:
            self._record_timeout(command, timeout)
            return None
        except self._IO_ERRORS as e:
            # A handle this process closed (disconnect() or drop_link())
            # is no fault; state and cause are left as the closer set
            # them (issue-76ef5387).
            if self._acquire_handle() is not handle:
                logger.debug("Command %r ended by link close: %s", command, e)
                return None
            logger.error("Error communicating with device: %s", e)
            cause = self._classify_connect_error(e)
            with self._lock:
                self._state = TransportState.DISCONNECTED
                self._last_failure_cause = cause
            self._discard_handle()
            return None
        except Exception as e:
            logger.error("Unexpected error during command send: %s", e, exc_info=True)
            return None

    def _record_timeout(self, command: str, timeout: float) -> None:
        """Count a command timeout and drop the link at the threshold.

        Args:
            command: The command that timed out.
            timeout: The command timeout in seconds.

        Returns:
            None, so send_command can return the result directly.
        """
        logger = logging.getLogger(self.__class__.__name__)
        logger.warning(
            "Timeout waiting for response from device " "(cmd=%r, timeout=%.1fs)",
            command,
            timeout,
        )
        with self._lock:
            self._consecutive_timeouts += 1
            _dead = self._consecutive_timeouts >= self._MAX_CONSECUTIVE_TIMEOUTS
            if _dead:
                # Reset here, under the same lock that observed the
                # trip, so the next silence starts a fresh count and
                # a sixth timeout cannot drop the link a second time.
                _count = self._consecutive_timeouts
                self._consecutive_timeouts = 0
        if _dead:
            logger.error(
                "No response from %s after %d consecutive timeouts " "- dropping link",
                self._describe(),
                _count,
            )
            # OUTSIDE the lock: drop_link takes _lock itself. The
            # decision is captured above and acted on here.
            self.drop_link()
        return None

    @property
    def retry_delay(self) -> float:
        """Seconds between reconnect attempts (issue-4005360c).

        Returns:
            The transport's configured delay, 5.0 if it has none.
        """
        return getattr(self, "_retry_delay", 5.0)

    def is_connected(self) -> bool:
        """Check if the transport is currently connected.

        Returns:
            bool: True if connected, False otherwise.
        """
        with self._lock:
            return self._state == TransportState.CONNECTED

    @property
    def state(self) -> TransportState:
        """Get the current state of the transport.

        Returns:
            TransportState: The current state.
        """
        with self._lock:
            return self._state

    def reconnect_indefinitely(
        self, retry_delay: float = 5.0, heartbeat: Optional[Callable[[], None]] = None
    ) -> None:
        """Supervise the link for the life of the process.

        Connects, then watches the established link and reconnects
        whenever it drops. This method does NOT return on a successful
        connect; its only exit is ``_shutdown`` being set. Both call
        sites run it on a daemon thread registered with ThreadManager
        as 'transport' (issue-9c2f41d8).

        Every wait uses ``wait_for_event`` on ``_shutdown``, which a
        backward wall-clock step cannot extend (issue-4f671d09), so a
        shutdown while connected or mid-retry is observed within one
        poll slice rather than after the remaining delay.

        Args:
            retry_delay: Delay in seconds between retry attempts.
            heartbeat: Optional zero-argument callable invoked at each
                point in the loop where liveness can be asserted — on
                entry to every iteration, on either side of the
                connect() outcome, and on every supervising poll while
                connected. Supplied by the caller to report thread
                liveness to a monitor; failures are logged and
                swallowed so that reconnection is never stopped by a
                faulty observer.
        """
        logger = logging.getLogger(self.__class__.__name__)

        def _beat() -> None:
            if heartbeat is None:
                return
            try:
                heartbeat()
            except Exception as e:
                logger.debug("Heartbeat callback failed: %s", e, exc_info=True)

        # Loop until disconnect() sets _shutdown.
        while not self._shutdown.is_set():
            _beat()
            # 1. Try to connect.
            if self.connect():
                _beat()
                # 2. Connected: supervise until the link drops.
                # Supervise the established link. The 1.0 s poll bounds
                # how long after a drop_link the loop notices, and it
                # keeps the 'transport' heartbeat flowing while
                # connected, which the ThreadManager registration
                # requires — without it the thread would look stalled
                # for as long as the link stayed healthy.
                while self.is_connected() and not self._shutdown.is_set():
                    _beat()
                    wait_for_event(self._shutdown, 1.0)
                if self._shutdown.is_set():
                    return
                # 3. Link lost: wait retry_delay, then retry.
                # The link dropped. Fall through to the next outer
                # iteration, which retries from connect() — but only
                # after retry_delay. A link that drops immediately on
                # every connect would otherwise spin this loop at full
                # speed; the wait is on _shutdown, so it costs nothing
                # at shutdown.
                logger.info(
                    "Link lost - resuming reconnection attempts " "in %.1f seconds",
                    retry_delay,
                )
                wait_for_event(self._shutdown, retry_delay)
                continue
            # 4. Connect failed: wait retry_delay, then retry.
            _beat()
            logger.warning(
                "Failed to connect, retrying in %.1f seconds...", retry_delay
            )
            wait_for_event(self._shutdown, retry_delay)


def select_transport(
    platform_type: PlatformType, args: argparse.Namespace
) -> OBDTransport:
    """Select the appropriate transport based on platform and arguments.

    Args:
        platform_type: The platform type (e.g., RASPBERRY_PI).
        args: Command-line arguments namespace.

    Returns:
        OBDTransport: An instance of the appropriate transport class.

    Raises:
        TransportError: If the platform is unsupported or no paired device is found.
    """
    from .serial_transport import SerialTransport
    from .tcp_transport import TCPTransport

    transport_arg = getattr(args, "transport", None)

    # Simulation transports for hardware-free testing. SimTransport
    # serves both simtcp and simbt; they differ only in forcing.
    _simulated = tuple(n for n in TRANSPORT_NAMES if n.startswith("sim"))
    if transport_arg in _simulated:
        from .sim_transport import SimTransport

        return SimTransport()

    if transport_arg == "tcp":
        host = getattr(args, "obd_host", "localhost")
        port = getattr(args, "obd_port", 35000)
        return TCPTransport(host=host, port=port)

    elif transport_arg == "serial":
        port = getattr(args, "serial_port", None)
        return SerialTransport(port=port)

    elif transport_arg == "rfcomm":
        return _get_rfcomm()

    # Auto-detect based on platform if no transport argument is provided
    if platform_type.name.startswith("RASPBERRY_PI"):
        return _get_rfcomm()
    else:
        raise TransportError("Unsupported platform")


def _get_rfcomm() -> OBDTransport:
    """Helper function to create an RFCOMM transport using the primary device.

    Returns:
        RFCOMMTransport: An instance of RFCOMMTransport.

    Raises:
        TransportError: If no paired device is found.
    """
    from .rfcomm import RFCOMMTransport

    ds = get_device_store()
    dev = ds.get_primary_device()
    if not dev:
        raise TransportError("No paired device found")
    return RFCOMMTransport(mac_address=dev.mac_address)
