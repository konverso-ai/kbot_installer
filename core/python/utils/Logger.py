"""KBot logger."""  # noqa: N999

import datetime as dt
import importlib
import io
import logging
import os
import sys
import time
import traceback
import warnings
from collections.abc import KeysView
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from pythonjsonlogger.json import JsonFormatter
from typing_extensions import override

if TYPE_CHECKING:
    from errors.base import ErrorCode

try:
    glevel = int(os.environ["KBOTDEBUG"])
except (KeyError, ValueError):
    glevel = 1

FINE = 9
FINEST = 8

levels = {
    0: logging.CRITICAL,
    1: logging.WARNING,
    2: logging.INFO,
    3: logging.DEBUG,
    4: FINE,
    5: FINEST,
}

name_to_level = {
    "error": 0,
    "warning": 1,
    "info": 2,
    "debug": 3,
    "fine": 4,
    "finest": 5,
}


MAX_LEVEL = max(levels)


def normalize_level(level: int) -> int:
    """Normalize level value."""
    if level < 0:
        level = 0
    elif level > MAX_LEVEL:
        level = MAX_LEVEL
    return level


glevel = normalize_level(glevel)

# Any stack frame living in this file is a logging wrapper, not a real call
# site: findCaller() below skips them so records always report the actual
# caller regardless of how many KbotLogger/KbotPackageLogger layers are crossed.       vv v v v v v v vvvvvvvvvvvvvvvvvvvvvvvv
_srcfile = os.path.normcase(normalize_level.__code__.co_filename)


class KbotLogger(logging.Logger):
    """Logger for Kbot."""

    # `opentelemetry.trace`, set by kbot's `utils.tracing.init()` while kbot tracing is on: records then carry the
    # current span's ids. Never imported here (other libraries load it whether or not kbot traces).
    otel_trace: Any = None

    def __init__(self, name: str, level: int = logging.NOTSET) -> None:
        """Initialize the logger with empty package filters and registries.

        Args:
            name: Logger name, forwarded to ``logging.Logger``.
            level: Initial logging level, forwarded to ``logging.Logger``.

        """
        super().__init__(name, level)

        # key: a package name
        # value: a KbotPackageLogger object
        self.__packages: dict[str, KbotPackageLogger] = {}

        # key: a package name ('all' is the catch-all bucket)
        # value: the minimum level enabled for that package
        self.__filters: dict[str, int] = {}

    @property
    def packages(self) -> KeysView[str]:
        """Return an iterator over all the registered package names."""
        return self.__packages.keys()

    @override
    def setLevel(self, level: int) -> None:
        self.add_package("all", level)

    def fine(self, msg: str, *args, **kwargs) -> None:
        """FINE debug level."""
        self._log(FINE, msg, args, **kwargs)

    def finest(self, msg: str, *args, **kwargs) -> None:
        """FINEST debug level."""
        self._log(FINEST, msg, args, **kwargs)

    @override
    def debug(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.DEBUG, msg, args, **kwargs)

    @override
    def info(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.INFO, msg, args, **kwargs)

    @override
    def warning(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.WARNING, msg, args, **kwargs)

    @override
    def warn(self, msg: str, *args, **kwargs) -> None:
        warnings.warn(
            "The 'warn' method is deprecated, use 'warning' instead",
            DeprecationWarning,
            2,
        )
        self.warning(msg, *args, **kwargs)

    @override
    def error(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.ERROR, msg, args, **kwargs)

    @override
    def exception(self, msg: str, *args, exc_info: bool = True, **kwargs) -> None:
        self.error(msg, *args, exc_info=exc_info, **kwargs)

    @override
    def critical(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.CRITICAL, msg, args, **kwargs)

    @override
    def isEnabledFor(self, level: int, package: str = "all") -> bool:
        if package not in self.__filters:
            package = "all"
        return level >= self.__filters[package]

    @override
    def _log(
        self,
        level: int,
        msg: str,
        args: tuple[object, ...],
        exc_info: bool | None = None,
        extra: dict[str, object] | None = None,
        stack_info: bool = False,
        stacklevel: int = 1,
        package: str = "",
    ) -> None:
        if not self.isEnabledFor(level, package or "all"):
            return

        merged_extra = dict(extra or {})
        merged_extra["package"] = package
        otel_trace = self.otel_trace
        if otel_trace is not None:
            ctx = otel_trace.get_current_span().get_span_context()
            if ctx.is_valid:
                merged_extra["trace_id"] = format(ctx.trace_id, "032x")
                merged_extra["span_id"] = format(ctx.span_id, "016x")
        super()._log(
            level,
            msg,
            args,
            exc_info=exc_info,
            extra=merged_extra,
            stack_info=stack_info,
            stacklevel=stacklevel,
        )

    @override
    def findCaller(
        self, stack_info: bool = False, stacklevel: int = 1
    ) -> tuple[str, int, str, str | None]:
        # stdlib's Logger._log() already traps the ValueError this raises when
        # the stack isn't deep enough (e.g. some IronPython versions). Same
        # private API stdlib's own Logger.findCaller() relies on.
        f = sys._getframe(4)  # noqa: SLF001
        # f's frame and everything below it up to here belongs to this module
        # (KbotLogger/KbotPackageLogger wrapper layers), regardless of how many
        # of them were crossed: skip them all to reach the real call site.
        while f is not None:
            co = f.f_code
            if os.path.normcase(co.co_filename) == _srcfile:
                f = f.f_back
                continue
            sinfo = None
            if stack_info:
                sio = io.StringIO()
                sio.write("Stack (most recent call last):\n")
                traceback.print_stack(f, file=sio)
                sinfo = sio.getvalue()
                if sinfo[-1] == "\n":
                    sinfo = sinfo[:-1]
                sio.close()
            return co.co_filename, cast("int", f.f_lineno), co.co_name, sinfo
        return "(unknown file)", 0, "(unknown function)", None

    def get_package_logger(self, name: str) -> "KbotPackageLogger":
        """Get package logger."""
        if name not in self.__packages:
            self.__packages[name] = KbotPackageLogger(name, self)
        return self.__packages[name]

    def getPackageLogger(self, name: str) -> "KbotPackageLogger":  # noqa: N802 - camelCase alias kept for the kbot callers
        """Alias of :meth:`get_package_logger`, spelled the way kbot calls it."""
        return self.get_package_logger(name)

    def add_package(self, name: str, level: int) -> None:
        """Log this package."""
        self.__filters[name] = level

    def rem_package(self, name: str) -> None:
        """Remove this package from logging."""
        if name == "all":
            return
        self.__filters.pop(name, None)

    def addPackage(self, name: str, level: int) -> None:  # noqa: N802 - camelCase alias kept for the kbot callers
        """Alias of :meth:`add_package`, spelled the way kbot callers use it."""
        self.add_package(name, level)

    def remPackage(self, name: str) -> None:  # noqa: N802 - camelCase alias kept for the kbot callers
        """Alias of :meth:`rem_package`, spelled the way kbot callers use it."""
        self.rem_package(name)

    def build_handler(self, _level: int, _path: str | None = None) -> None:
        """Build handlers according the entry point.

        GetProducts generates a side effect, the logs are deactivated
        if the code is launched from there.

        If RunBot (RunBot.py or its kbot-run console script) or uvicorn (the
        ASGI REST process), we use two handlers
            one for kbot with 10 backup files
            one for datadog with 1 backup file
        uvicorn's own server and access loggers then write to the same files.

        Any process but RunBot also logs to stdout (docker logs for kbot-run
        and uvicorn). RunBot does not: bin/core.sh already redirects its
        stdout to the same log file.

        Handlers carry no level: filtering is done per package by
        :meth:`isEnabledFor`, so a package override more verbose than the
        global level (``debug add <pkg> <level>``) still reaches the output.
        """
        script = Path(sys.argv[0]).name
        if script.startswith("GetProduct"):
            self.addHandler(logging.NullHandler())
            return

        if script.startswith(("RunBot", "kbot-run", "uvicorn")):
            instance_name = _instance_name()
            datadog_handler = RotatingFileHandler(
                Path(os.environ["KBOT_HOME"]) / "logs" / f"{instance_name}.json",
                maxBytes=5 * 1024 * 1024,
                backupCount=1,
            )
            datadog_handler.setFormatter(DataDogFormatter())
            self.addHandler(datadog_handler)

            kbot_handler = RotatingFileHandler(
                Path(os.environ["KBOT_HOME"]) / "logs" / f"{instance_name}.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=10,
            )
            kbot_handler.setFormatter(KbotFormatter())
            self.addHandler(kbot_handler)

            # Before the stdout handler: uvicorn already prints its own records to docker logs
            for name in ("uvicorn", "uvicorn.access"):
                logging.getLogger(name).addHandler(datadog_handler)
                logging.getLogger(name).addHandler(kbot_handler)

        if not script.startswith("RunBot"):
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(KbotFormatter())
            self.addHandler(handler)

    def buildHandler(self, level: int, path: str | None = None) -> None:  # noqa: N802 - camelCase alias kept for the kbot callers
        """Alias of :meth:`build_handler`, spelled the way kbot calls it."""
        self.build_handler(level, path)


def _instance_name() -> str:
    """Return the name of the running kbot instance, used to name its log files.

    kbot's ``kprocess`` module only exists inside a kbot workarea; elsewhere,
    fall back to the same default it computes: the lowercased script name.
    """
    try:
        # Resolved at runtime: kprocess is shipped by kbot, not by the installer.
        kprocess = importlib.import_module("kprocess")
    except ImportError:
        return Path(sys.argv[0]).stem.lower()
    return cast("str", kprocess.get_instance_name())


class KbotLogEntry:
    """Track a one-time log message and how many times it has recurred."""

    def __init__(self, message: str) -> None:
        """Initialize the entry with a first occurrence at the current time.

        Args:
            message: The expanded log message being tracked.

        """
        self.message = message
        self.ts = time.time()
        self.count = 1

    def increase(self) -> None:
        """Increment the number of times this message has recurred."""
        self.count += 1


class KbotPackageLogger:
    """Per-package logging façade delegating to the shared `KbotLogger`."""

    def __init__(self, name: str, klogger: "KbotLogger") -> None:
        """Initialize the package logger.

        Args:
            name: Name of the package this logger reports on behalf of.
            klogger: Shared `KbotLogger` instance to delegate log calls to.

        """
        self.name = name
        self.logger = klogger

        # key: message hash
        # value: Instance of KbotLogEntry
        self.ONE_TIME_MESSAGES = {}

    def isEnabledFor(self, level: int) -> bool:  # noqa: N802 - mirrors logging.Logger.isEnabledFor
        """Tell whether a message at ``level`` would be emitted for this package.

        Lets callers skip building costly log payloads when they would be dropped.
        """
        return self.logger.isEnabledFor(level, package=self.name)

    def fine(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the FINE debug level for this package."""
        return self._log("fine", msg, *args, **kwargs)

    def finest(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the FINEST debug level for this package."""
        return self._log("finest", msg, *args, **kwargs)

    def debug(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the DEBUG level for this package."""
        return self._log("debug", msg, *args, **kwargs)

    def info(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the INFO level for this package."""
        return self._log("info", msg, *args, **kwargs)

    def warning(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the WARNING level for this package."""
        return self._log("warning", msg, *args, **kwargs)

    def warn(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the WARNING level for this package (deprecated alias)."""
        return self._log("warn", msg, *args, **kwargs)

    def error(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the ERROR level for this package."""
        return self._log("error", msg, *args, **kwargs)

    def exception(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the ERROR level for this package, including exception info."""
        return self._log("exception", msg, *args, **kwargs)

    def critical(self, msg: str, *args, **kwargs) -> None:
        """Log a message at the CRITICAL level for this package."""
        return self._log("critical", msg, *args, **kwargs)

    def log(
        self,
        error: "ErrorCode",
        message: str | None = None,
        *args,
        exc_info: Exception | None = None,
        level: str | None = None,
        **kwargs,
    ) -> None:
        """Log an `ErrorCode`, falling back to its own level and message.

        Args:
            error: Error code describing the event to log.
            message: Message to log instead of ``error.message``, if provided.
            *args: Positional arguments forwarded to the underlying log call.
            exc_info: Exception info to attach to the log record.
            level: Level to log at instead of ``error.level``, if provided.
            **kwargs: Additional keyword arguments forwarded to the underlying log call.

        """
        # Log messages are NOT DESIGNED TO BE EXCLUDED
        # Not checking for the isEnabledFor

        self._log(level or error.level, message or error.message, *args, exc_info=exc_info, **kwargs)

    def log_and_raise(
        self,
        error: "ErrorCode",
        message: str | None = None,
        *args,
        exc_info: Exception | None = None,
        level: str | None = None,
        **kwargs,
    ) -> None:
        """Log an `ErrorCode` then raise it.

        Args:
            error: Error code to log and subsequently raise.
            message: Message to log instead of ``error.message``, if provided.
            *args: Positional arguments forwarded to the underlying log call.
            exc_info: Exception info to attach to the log record.
            level: Level to log at instead of ``error.level``, if provided.
            **kwargs: Additional keyword arguments forwarded to the underlying log call.

        Raises:
            ErrorCode: Always re-raises ``error`` after logging it.

        """
        self.log(error, message, *args, exc_info=exc_info, level=level, **kwargs)
        raise error

    def _log(self, func: str, msg: str, *args, **kwargs) -> None:
        kwargs["package"] = self.name
        getattr(self.logger, func)(msg, *args, **kwargs)

    def one_time(self, level: str, msg: str, *args, **kwargs) -> None:
        """Log a message once per unique expanded content, then only count repeats.

        Args:
            level: Name of the level method to call (e.g. ``"warning"``) the
                first time this message is seen.
            msg: Message format string, expanded with ``args`` via ``%``.
            *args: Values interpolated into ``msg`` via ``%``.
            **kwargs: Additional keyword arguments forwarded to the level method.

        """
        expanded_message = msg % args
        message_hash = hash(expanded_message)

        message_log_entry = self.ONE_TIME_MESSAGES.get(message_hash)
        if message_log_entry:
            message_log_entry.increase()
        else:
            self.ONE_TIME_MESSAGES[message_hash] = KbotLogEntry(expanded_message)

            # Get the related level function ("def warn" for example) and call it
            getattr(self, level)(msg, *args, **kwargs)

    def oneTime(self, level: str, msg: str, *args, **kwargs) -> None:  # noqa: N802 - camelCase alias kept for the kbot callers
        """Alias of :meth:`one_time`, spelled the way kbot calls it."""
        self.one_time(level, msg, *args, **kwargs)


def _derive_kmodule(record: logging.LogRecord) -> str:
    """Turn '__init__' records into '<parent_package>.__init__' for readability."""
    if record.module == "__init__":
        return f"{Path(record.pathname).parent.name}.{record.module}"
    return record.module


class KbotFormatter(logging.Formatter):
    """Kbot formatter."""

    def __init__(self) -> None:
        """Initialize the formatter with the Kbot log line layout."""
        super().__init__(
            "%(asctime)s - %(kmodule)s::%(funcName)s(%(lineno)s) - %(package)s - %(levelname)s - %(threadName)s%(conversation)s%(trace)s - %(message)s"
        )

    @override
    def format(self, record: logging.LogRecord) -> str:
        record.kmodule = _derive_kmodule(record)
        # Records from non-kbot loggers (uvicorn) carry no package
        if not hasattr(record, "package"):
            record.package = record.name
        record.conversation = _conversation_tag(record)
        trace_id = getattr(record, "trace_id", None)
        record.trace = f" - trace_id={trace_id} span_id={getattr(record, 'span_id', '')}" if trace_id else ""
        return super().format(record)


def _conversation_tag(record: logging.LogRecord) -> str:
    """Return the conversation and topic of a record logged in a dialog, so its lines can be found by uuid.

    kbot's core sets them on its records (None outside a dialog); the other loggers' records have none.
    """
    conversation_uuid = getattr(record, "conversation_uuid", None)
    if not conversation_uuid:
        return ""
    topic_id = getattr(record, "topic_id", None)
    return f" - conversation={conversation_uuid}" + (f" topic={topic_id}" if topic_id is not None else "")


class DataDogFormatter(JsonFormatter):
    """JSON formatter producing DataDog-compatible log records."""

    @override
    def format(self, record: logging.LogRecord) -> str:
        record.kmodule = _derive_kmodule(record)
        return super().format(record)

    @override
    def add_fields(
        self,
        log_data: dict[str, Any],
        record: logging.LogRecord,
        message_dict: dict[str, Any],
    ) -> None:
        super().add_fields(log_data, record, message_dict)
        if not log_data.get("timestamp"):
            # this doesn't use record.created, so it is slightly off
            now = dt.datetime.now(dt.timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%fZ"
            )
            log_data["timestamp"] = now
        log_data["level"] = (log_data.get("level") or record.levelname).upper()


logging.addLevelName(FINE, "FINE")
logging.addLevelName(FINEST, "FINEST")
logging.setLoggerClass(KbotLogger)
log = cast("KbotLogger", logging.getLogger("kbot"))
# WARNING: This might not be a real fix but a work-around.
# I did not find the root cause of the log duplication.
log.propagate = False
log.build_handler(levels[glevel])
log.setLevel(levels[glevel])
logger: KbotLogger = log
logging.setLoggerClass(logging.Logger)

mylogger = logger.get_package_logger("utils")

#
# Here we have the custom code to be able to manage levels at runtime
#


def update_level(new_level: int) -> None:
    """Update the global ('all') logging level; per-package overrides are kept."""
    logger.setLevel(levels[normalize_level(new_level)])


_ADD_COMMAND_TOKEN_COUNT = 2


def _parse_debug_command(cmd: str) -> tuple[str, list[str], int] | None:
    """Parse a runtime 'add <packages>[,...] <level>' or 'rem <packages>[,...]' command.

    Returns a (mode, package_names, level) tuple, or None when malformed.
    ``level`` is unused (0) for 'rem'.
    """
    mode, _, rest = cmd.partition(" ")
    mode = mode.strip()
    if mode not in ("add", "rem") or not rest:
        return None

    tokens = rest.split(" ")
    packages = [p.strip() for p in tokens[0].strip().split(",")]

    if mode == "rem":
        return mode, packages, 0

    if len(tokens) < _ADD_COMMAND_TOKEN_COUNT:
        return None
    try:
        level = int(tokens[1])
    except ValueError:
        return None
    return mode, packages, level


def _apply_debug_command(mode: str, package: str, level: int) -> None:
    """Add or remove a single package's debug override, swallowing errors."""
    try:
        if mode == "add":
            mylogger.debug(
                "Addpackage(%s, %s)", package, levels[normalize_level(level)]
            )
            logger.add_package(package, levels[normalize_level(level)])
        else:
            mylogger.debug("Rempackage(%s)", package)
            logger.rem_package(package)
    except Exception:
        mylogger.exception(
            "Failed to apply debug command (mode=%s, package=%s)", mode, package
        )


def update_supported_packages(cmd: str) -> None:
    """Apply a runtime 'add <packages>[,...] <level>' or 'rem <packages>[,...]' command.

    Args:
        cmd: Raw debug command string to parse and apply.

    """
    mylogger.debug("update_supported_packages: '%s'", cmd)

    parsed = _parse_debug_command(cmd)
    if parsed is None:
        mylogger.warning("Invalid logger command")
        return

    mode, packages, level = parsed
    for package in packages:
        _apply_debug_command(mode, package, level)


def NormalizeLevel(level: int) -> int:  # noqa: N802 - camelCase alias kept for the kbot callers
    """Alias of :func:`normalize_level`, spelled the way kbot callers use it."""
    return normalize_level(level)


def UpdateLevel(new_level: int) -> None:  # noqa: N802 - camelCase alias kept for the kbot callers
    """Alias of :func:`update_level`, spelled the way kbot calls it."""
    update_level(new_level)


def UpdateSupportedPackages(cmd: str) -> None:  # noqa: N802 - camelCase alias kept for the kbot callers
    """Alias of :func:`update_supported_packages`, spelled the way kbot calls it."""
    update_supported_packages(cmd)
