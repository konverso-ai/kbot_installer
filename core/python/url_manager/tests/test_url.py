"""Tests for url_manager.url module."""

import pytest

from url_manager.url import Url, decode_form, encode_form
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("value", "default_scheme", "expected"),
    [
        ("https://h.com/a", None, "https://h.com/a"),
        ("h.com", "https", "https://h.com"),
        ("localhost:8081", "http", "http://localhost:8081"),
        ("//h.com/x", "https", "https://h.com/x"),
        ("http://h.com", "https", "http://h.com"),
        ("h.com:8443/x", "https", "https://h.com:8443/x"),
        ("mailto:user@h.com", "https", "mailto:user@h.com"),
    ],
)
def test_init_valid_parses_with_default_scheme(value: str, default_scheme: str | None, expected: str) -> None:
    """Test a scheme-less value becomes a host when a default scheme is given, and an existing scheme is kept."""
    assert compare("eq", str(Url(value, default_scheme=default_scheme)), expected)


def test_init_valid_default_scheme_ignores_scheme_inside_query() -> None:
    """Test a `://` later in the value does not count as a scheme: the value is still read as a host."""
    url = Url("example.com/path?next=https://other.com", default_scheme="https")
    assert compare("eq", url.host, "example.com")


def test_init_valid_without_default_scheme_reads_scheme_less_value_as_path() -> None:
    """Test furl's behaviour is kept: "h.com" alone has no host."""
    assert compare("eq", Url("h.com").host, None)


def test_init_valid_accepts_url() -> None:
    """Test a Url is accepted as input."""
    assert compare("eq", Url(Url("https://h/a")), Url("https://h/a"))


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ("scheme", "https"),
        ("host", "host.com"),
        ("port", 8443),
        ("origin", "https://host.com:8443"),
        ("path", "/a/b c/"),
        ("segments", ("a", "b c")),
        ("last_segment", "b c"),
        ("query", {"x": "2", "y": ""}),
        ("fragment", "frag"),
    ],
)
def test_accessors_valid(attribute: str, expected: object) -> None:
    """Test the read-only accessors decode the URL parts."""
    url = Url("HTTPS://user:pwd@Host.com:8443/a/b%20c/?x=1&x=2&y#frag")
    assert compare("eq", getattr(url, attribute), expected)


def test_port_valid_defaults_to_scheme_port() -> None:
    """Test port falls back on the default port of the scheme."""
    assert compare("eq", Url("https://h/").port, 443)


def test_last_segment_valid_empty_path() -> None:
    """Test last_segment of a host-only URL is empty."""
    assert compare("eq", Url("https://h").last_segment, "")


def test_segments_valid_keeps_encoded_slash_in_one_segment() -> None:
    """Test a %2F stays inside its segment."""
    assert compare("eq", Url("https://h/a%2Fb/c").segments, ("a/b", "c"))


@pytest.mark.parametrize(
    ("name", "expected"),
    [("a", ["1", "2"]), ("missing", [])],
)
def test_query_values_valid(name: str, expected: list[str]) -> None:
    """Test query_values returns every value of a repeated parameter."""
    assert compare("eq", Url("https://h/?a=1&a=2").query_values(name), expected)


@pytest.mark.parametrize(
    ("base", "path", "expected"),
    [
        ("https://h/base", "api/x", "https://h/base/api/x"),
        ("https://h/base", "/api/x", "https://h/base/api/x"),
        ("https://h/base/", "api/x/", "https://h/base/api/x/"),
        ("https://h", "a b", "https://h/a%20b"),
        ("https://h/b?q=1", "x", "https://h/b/x?q=1"),
    ],
)
def test_truediv_valid_appends_literal_path(base: str, path: str, expected: str) -> None:
    """Test / appends a path without resetting the base path (unlike urljoin)."""
    assert compare("eq", str(Url(base) / path), expected)


@pytest.mark.parametrize(
    ("segments", "expected"),
    [
        (("users", "a/b"), "https://h/api/users/a%2Fb"),
        (("items", 42), "https://h/api/items/42"),
        (("é ?#",), "https://h/api/%C3%A9%20%3F%23"),
    ],
)
def test_joinpath_valid_escapes_each_segment(segments: tuple[str | int, ...], expected: str) -> None:
    """Test each joinpath argument stays one escaped segment."""
    assert compare("eq", str(Url("https://h/api/").joinpath(*segments)), expected)


def test_with_path_valid_replaces_path_and_keeps_query() -> None:
    """Test with_path replaces the whole path."""
    assert compare("eq", str(Url("https://h/old/p?q=1").with_path("/new")), "https://h/new?q=1")


@pytest.mark.parametrize(
    ("value", "enabled", "expected"),
    [
        ("https://h/a", True, "https://h/a/"),
        ("https://h/a/", True, "https://h/a/"),
        ("https://h", True, "https://h/"),
        ("https://h/a//", False, "https://h/a"),
        ("https://h/a", False, "https://h/a"),
        ("https://h/a%2Fb", True, "https://h/a%2Fb/"),
    ],
)
def test_with_trailing_slash_valid(value: str, enabled: bool, expected: str) -> None:  # noqa: FBT001
    """Test the trailing slash is added or stripped once."""
    assert compare("eq", str(Url(value).with_trailing_slash(enabled=enabled)), expected)


@pytest.mark.parametrize(
    ("params", "kwargs", "expected"),
    [
        (None, {"a": 3}, "https://h/?a=3&b=2"),
        (None, {"a": None}, "https://h/?b=2"),
        (None, {"missing": None}, "https://h/?a=1&a=2&b=2"),
        ({"$filter": "x eq 'y'"}, {}, "https://h/?a=1&a=2&b=2&%24filter=x+eq+%27y%27"),
        (None, {"c": "a b&c"}, "https://h/?a=1&a=2&b=2&c=a+b%26c"),
    ],
)
def test_with_query_valid_sets_or_removes(params: dict | None, kwargs: dict, expected: str) -> None:
    """Test with_query replaces every value of a name, None removes it, values are escaped."""
    assert compare("eq", str(Url("https://h/?a=1&a=2&b=2").with_query(params, **kwargs)), expected)


def test_add_query_valid_appends_duplicate() -> None:
    """Test add_query keeps existing values."""
    assert compare("eq", str(Url("https://h/?a=1").add_query({"a": 2}, b="x")), "https://h/?a=1&a=2&b=x")


@pytest.mark.parametrize(
    ("names", "expected"),
    [(("a",), "https://h/?b=2"), (("missing",), "https://h/?a=1&b=2"), ((), "https://h/")],
)
def test_without_query_valid(names: tuple[str, ...], expected: str) -> None:
    """Test without_query removes the named parameters, or the whole query without names."""
    assert compare("eq", str(Url("https://h/?a=1&b=2").without_query(*names)), expected)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("top", "https://h/#top"), (None, "https://h/"), ("", "https://h/")],
)
def test_with_fragment_valid(value: str | None, expected: str) -> None:
    """Test with_fragment replaces or removes the fragment."""
    assert compare("eq", str(Url("https://h/#old").with_fragment(value)), expected)


@pytest.mark.parametrize(
    ("href", "expected"),
    [
        ("c", "https://h/a/c"),
        ("../c", "https://h/c"),
        ("/c", "https://h/c"),
        ("?q=1", "https://h/a/b?q=1"),
        ("//other/x", "https://other/x"),
        ("http://other/x", "http://other/x"),
    ],
)
def test_resolve_valid_follows_rfc3986(href: str, expected: str) -> None:
    """Test resolve resolves references like a browser."""
    assert compare("eq", str(Url("https://h/a/b").resolve(href)), expected)


@pytest.mark.parametrize(
    ("other", "expected"),
    [
        ("https://H.com:443/other", True),
        (Url("https://h.com/x"), True),
        ("http://h.com/", False),
        ("https://h.com:8443/", False),
        ("https://sub.h.com/", False),
    ],
)
def test_same_origin_valid(other: str | Url, expected: bool) -> None:  # noqa: FBT001
    """Test same_origin compares scheme, host and port."""
    assert compare("eq", Url("https://h.com/a").same_origin(other), expected)


def test_with_credentials_valid_escapes_reserved_characters() -> None:
    """Test user info with reserved characters cannot change the host."""
    url = Url("https://github.com/org/repo.git").with_credentials("u@x", "p:a/s@s")
    assert compare("eq", url.host, "github.com")


def test_with_credentials_valid_encodes() -> None:
    """Test user info is percent-encoded in the string."""
    url = Url("https://github.com/r.git").with_credentials("u", "p@s")
    assert compare("eq", str(url), "https://u:p%40s@github.com/r.git")


def test_without_credentials_valid() -> None:
    """Test without_credentials strips user and password."""
    assert compare("eq", str(Url("https://u:p@h/x").without_credentials()), "https://h/x")


@pytest.mark.parametrize(
    ("value", "extra", "expected"),
    [
        ("https://u:pwd@h/", (), "https://u:REDACTED@h/"),
        ("https://h/?Key=s&q=1&access_token=t", (), "https://h/?Key=REDACTED&q=1&access_token=REDACTED"),
        ("https://h/?code=s&q=1", ("CODE",), "https://h/?code=REDACTED&q=1"),
        ("https://h/?key=a&key=b", (), "https://h/?key=REDACTED"),
    ],
)
def test_redacted_valid_masks_secrets(value: str, extra: tuple[str, ...], expected: str) -> None:
    """Test redacted masks the password and secret query values."""
    assert compare("eq", Url(value).redacted(*extra), expected)


def test_repr_valid_masks_secrets() -> None:
    """Test repr never shows the password."""
    assert compare("eq", repr(Url("https://u:pwd@h/")), "Url('https://u:REDACTED@h/')")


def test_modifiers_valid_leave_original_unchanged() -> None:
    """Test modifiers return a new Url."""
    url = Url("https://h/a?q=1")
    url.joinpath("b").with_query(q=2).with_fragment("f")
    assert compare("eq", str(url), "https://h/a?q=1")


def test_itruediv_valid_rebinds_name_only() -> None:
    """Test /= rebinds the name and leaves other references unchanged."""
    url = Url("https://h/a")
    alias = url
    url /= "b"
    assert compare("eq", str(alias), "https://h/a")


@pytest.mark.parametrize(
    ("other", "expected"),
    [(Url("https://h/a"), True), (Url("https://h/b"), False), ("https://h/a", False)],
)
def test_eq_valid(other: object, expected: bool) -> None:  # noqa: FBT001
    """Test equality compares Url to Url only."""
    assert compare("eq", Url("https://h/a") == other, expected)


def test_hash_valid_matches_equal_urls() -> None:
    """Test equal URLs collapse in a set."""
    assert compare("eq", len({Url("https://h/a"), Url("https://h/a")}), 1)


def test_encode_form_valid() -> None:
    """Test encode_form builds a form-encoded body."""
    assert compare("eq", encode_form({"a": 1, "b": "x y&z"}), "a=1&b=x+y%26z")


def test_decode_form_valid_keeps_blank_and_last_value() -> None:
    """Test decode_form keeps blank values and the last repeated value."""
    assert compare("eq", decode_form("a=1&a=2&b=&c=x+y"), {"a": "2", "b": "", "c": "x y"})
