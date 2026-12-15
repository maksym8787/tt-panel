import base64

from services.credentials import deeplink_compat_v1
from routes.transport_routes import _assemble


def _tlv(*pairs):
    out = b""
    for tag, val in pairs:
        out += bytes([tag, len(val)]) + val
    return "tt://?" + base64.urlsafe_b64encode(out).decode().rstrip("=")


def _version(link):
    p = link[len("tt://?"):]
    return base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))[2]


def test_deeplink_v2_with_hostname_becomes_v1():
    link = _tlv((0x00, b"\x02"), (0x01, b"s1.example.com"), (0x0C, b"s1"))
    out = deeplink_compat_v1(link)
    assert _version(out) == 1
    assert out != link and len(out) == len(link)


def test_subscription_only_link_stays_v2():
    link = _tlv((0x00, b"\x02"), (0x0E, b"https://s1.example.com/sub"))
    assert deeplink_compat_v1(link) == link


def test_garbage_is_left_alone():
    assert deeplink_compat_v1("tt://?!!notbase64") == "tt://?!!notbase64"
    assert deeplink_compat_v1("") == ""


def test_header_body_round_trip():
    body = '{"note":"Шлюз 🙂"}'.encode()
    enc = base64.urlsafe_b64encode(body).decode().rstrip("=")
    chunks = [enc[i:i + 5] for i in range(0, len(enc), 5)]
    headers = [(b"x-tt-b", str(len(chunks)).encode())] + \
              [(b"x-tt-b%d" % i, c.encode()) for i, c in enumerate(chunks)]
    assert _assemble(headers) == body


def test_header_body_rejects_missing_chunk():
    import pytest
    with pytest.raises(ValueError):
        _assemble([(b"x-tt-b", b"2"), (b"x-tt-b0", b"YWJj")])


def test_control_characters_in_passwords_round_trip(tt_dir):
    import tomllib
    from services.credentials import _toml_escape
    pw = 'a\x01b\x7fc"d\\e\nf\tg'
    doc = 'password = "%s"\n' % _toml_escape(pw)
    assert tomllib.loads(doc)["password"] == pw


def test_placeholder_is_not_a_valid_username():
    from routes.user_routes import _valid_username
    assert _valid_username("alice") and not _valid_username("__no_users__")
