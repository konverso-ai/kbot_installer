"""Immutable URL value built on furl.

Every URL built, parsed or compared in kbot_installer, kbot and the products goes through `Url`; furl and
urllib.parse are not imported elsewhere (ruff TID251).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast
from urllib.parse import parse_qsl, unquote, urlencode

from furl import furl
from typing_extensions import override

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

QueryValue = str | int | float
# Leading `scheme:` (RFC 3986), except `host:port` where only digits follow the colon.
_LEADING_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:(?!\d+(?:[/?#]|$))")
REDACTED = "REDACTED"
SECRET_QUERY_PARAMS = frozenset(
    {"access_token", "api_key", "apikey", "client_secret", "key", "password", "secret", "sig", "token"}
)


class Url:
    """Immutable URL: every modifier returns a new `Url`.

    Path values passed to `/` are literal paths (several segments); values passed to `joinpath` are single
    segments, escaped so that an id containing `/` stays one segment.
    """

    __slots__ = ("_furl",)

    def __init__(self, value: str | Url, *, default_scheme: str | None = None) -> None:
        """Parse a URL.

        Args:
            value: URL to parse.
            default_scheme: Scheme to add when `value` does not start with one; a scheme-less value is then
                read as a host (`"h.com"` gives `https://h.com` instead of the path `h.com`), `host:port` included.

        """
        text = str(value)
        if default_scheme and not text.startswith("/") and not _LEADING_SCHEME.match(text):
            text = f"//{text}"
        parsed = furl(text)
        if default_scheme and not parsed.scheme:
            parsed.scheme = default_scheme
        self._furl = parsed

    @classmethod
    def _wrap(cls, parsed: furl) -> Url:
        url = object.__new__(cls)
        url._furl = parsed
        return url

    @property
    def scheme(self) -> str | None:
        """Lowercased scheme, None when absent."""
        return cast("str | None", self._furl.scheme)

    @property
    def host(self) -> str | None:
        """Lowercased host, None when absent."""
        return cast("str | None", self._furl.host)

    @property
    def port(self) -> int | None:
        """Explicit port, or the default port of the scheme."""
        return cast("int | None", self._furl.port)

    @property
    def origin(self) -> str:
        """`scheme://host[:port]`, the port only when not the scheme default."""
        return str(self._furl.origin)

    @property
    def path(self) -> str:
        """Decoded path."""
        return unquote(str(self._furl.path))

    @property
    def segments(self) -> tuple[str, ...]:
        """Decoded non-empty path segments."""
        return tuple(unquote(segment) for segment in str(self._furl.path).split("/") if segment)

    @property
    def last_segment(self) -> str:
        """Last non-empty decoded path segment, empty string when the path is empty."""
        segments = self.segments
        return segments[-1] if segments else ""

    @property
    def query(self) -> Mapping[str, str]:
        """Query parameters; the last value wins for a repeated name."""
        items = cast("Iterable[tuple[str, str | None]]", self._furl.args.iterallitems())
        return {name: value or "" for name, value in items}

    def query_values(self, name: str) -> list[str]:
        """Return every value of a query parameter, in order.

        Args:
            name: Parameter name.

        Returns:
            The values, empty when the parameter is absent.

        """
        return [value or "" for value in cast("list[str | None]", self._furl.args.getlist(name))]

    @property
    def fragment(self) -> str:
        """Fragment, empty string when absent."""
        return str(self._furl.fragment)

    def __truediv__(self, path: str) -> Url:
        """Append a literal path; a leading slash does not reset the current path.

        Args:
            path: Path to append, `/` separating segments.

        Returns:
            The new URL.

        """
        return Url._wrap(self._furl / path)

    def joinpath(self, *segments: str | int) -> Url:
        """Append segments, each one escaped as a single segment (safe for ids).

        Args:
            *segments: Segments to append; a `/` inside a value is encoded as `%2F`.

        Returns:
            The new URL.

        """
        parsed = self._furl.copy()
        parsed.path.add([str(segment) for segment in segments])
        return Url._wrap(parsed)

    def with_path(self, path: str) -> Url:
        """Replace the path.

        Args:
            path: New path.

        Returns:
            The new URL.

        """
        return Url._wrap(self._furl.copy().set(path=path))

    def with_trailing_slash(self, *, enabled: bool = True) -> Url:
        """Add or remove the trailing slash of the path.

        Args:
            enabled: True to end the path with `/`, False to strip trailing slashes.

        Returns:
            The new URL.

        """
        path = str(self._furl.path)
        if enabled == path.endswith("/"):
            return self
        parsed = self._furl.copy()
        parsed.path = f"{path}/" if enabled else path.rstrip("/")
        return Url._wrap(parsed)

    def with_query(self, params: Mapping[str, QueryValue | None] | None = None, /, **kwargs: QueryValue | None) -> Url:
        """Set query parameters, replacing existing values; None removes a parameter.

        Args:
            params: Parameters to set, for names that are not Python identifiers (`$filter`).
            **kwargs: Parameters to set.

        Returns:
            The new URL.

        """
        parsed = self._furl.copy()
        for name, value in _merge(params, kwargs):
            if value is None:
                parsed.args.poplist(name, [])
            else:
                parsed.args[name] = str(value)
        return Url._wrap(parsed)

    def add_query(self, params: Mapping[str, QueryValue] | None = None, /, **kwargs: QueryValue) -> Url:
        """Append query parameters, keeping existing values of the same name.

        Args:
            params: Parameters to append, for names that are not Python identifiers.
            **kwargs: Parameters to append.

        Returns:
            The new URL.

        """
        parsed = self._furl.copy()
        for name, value in _merge(params, kwargs):
            parsed.args.add(name, str(value))
        return Url._wrap(parsed)

    def without_query(self, *names: str) -> Url:
        """Remove query parameters.

        Args:
            *names: Parameters to remove; none removes the whole query.

        Returns:
            The new URL.

        """
        parsed = self._furl.copy()
        if not names:
            parsed.args.clear()
        for name in names:
            parsed.args.poplist(name, [])
        return Url._wrap(parsed)

    def with_fragment(self, value: str | None) -> Url:
        """Replace the fragment.

        Args:
            value: New fragment; None or empty removes it.

        Returns:
            The new URL.

        """
        parsed = self._furl.copy()
        parsed.fragment = value or ""
        return Url._wrap(parsed)

    def resolve(self, href: str | Url) -> Url:
        """Resolve a reference against this URL (RFC 3986), as a browser resolves a link.

        Args:
            href: Absolute or relative reference (`../x`, `/x`, `x`, `?q=1`, `//host/x`).

        Returns:
            The resolved URL.

        """
        return Url._wrap(self._furl.copy().join(str(href)))

    def same_origin(self, other: str | Url) -> bool:
        """Tell whether both URLs share scheme, host and port.

        Args:
            other: URL to compare with.

        Returns:
            True when the origins match.

        """
        other_url = other if isinstance(other, Url) else Url(other)
        return (self.scheme, self.host, self.port) == (other_url.scheme, other_url.host, other_url.port)

    def with_credentials(self, username: str, password: str | None = None) -> Url:
        """Set the user info, escaping reserved characters (`@`, `:`, `/`).

        Args:
            username: User name.
            password: Password or token, None for none.

        Returns:
            The new URL.

        """
        parsed = self._furl.copy()
        parsed.username = username
        parsed.password = password
        return Url._wrap(parsed)

    def without_credentials(self) -> Url:
        """Remove the user info.

        Returns:
            The new URL.

        """
        return Url._wrap(self._furl.copy().remove(username=True, password=True))

    def redacted(self, *secret_params: str) -> str:
        """Return the URL for logs, with the password and secret query values masked.

        Args:
            *secret_params: Extra query parameter names to mask, besides `SECRET_QUERY_PARAMS`
                (case-insensitive).

        Returns:
            The masked URL string.

        """
        secrets = SECRET_QUERY_PARAMS.union(name.lower() for name in secret_params)
        parsed = self._furl.copy()
        if parsed.password:
            parsed.password = REDACTED
        for name in {name for name in parsed.args if name.lower() in secrets}:
            parsed.args[name] = REDACTED
        return str(parsed.url)

    @override
    def __str__(self) -> str:
        """Return the encoded URL."""
        return str(self._furl.url)

    @override
    def __repr__(self) -> str:
        """Return a representation with secrets masked."""
        return f"Url({self.redacted()!r})"

    @override
    def __eq__(self, other: object) -> bool:
        """Compare two `Url` by their encoded string; a `str` never equals a `Url`."""
        if not isinstance(other, Url):
            return NotImplemented
        return str(self) == str(other)

    @override
    def __hash__(self) -> int:
        """Hash the encoded string."""
        return hash(str(self))


def _merge(
    params: Mapping[str, QueryValue | None] | None, kwargs: Mapping[str, QueryValue | None]
) -> list[tuple[str, QueryValue | None]]:
    return [*(params or {}).items(), *kwargs.items()]


def encode_form(params: Mapping[str, QueryValue]) -> str:
    """Encode parameters as an `application/x-www-form-urlencoded` body.

    Args:
        params: Parameters to encode.

    Returns:
        The encoded body (`a=1&b=x+y`).

    """
    return urlencode(params)


def decode_form(body: str) -> dict[str, str]:
    """Decode an `application/x-www-form-urlencoded` body; the last value wins for a repeated name.

    Args:
        body: Encoded body.

    Returns:
        The parameters, blank values kept.

    """
    return dict(parse_qsl(body, keep_blank_values=True))
