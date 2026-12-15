import pytest


def test_rules_accept_mask_and_auth_key(tt_dir):
    from services import toml_settings as ts
    ts.save_rules_structured([
        {"cidr": "10.0.0.5/8", "client_random_prefix": "a0b0/f0f0", "action": "allow"},
        {"client_random_auth_key": "00112233445566778899aabbccddeeff", "action": "allow"},
        {"cidr": "", "client_random_prefix": "", "action": "deny"},   # empty rule dropped
    ])
    rules = ts.parse_rules_structured()
    assert len(rules) == 2
    assert rules[0]["cidr"] == "10.0.0.0/8"
    assert rules[0]["client_random_prefix"] == "a0b0/f0f0"
    assert rules[1]["client_random_auth_key"] == "00112233445566778899aabbccddeeff"


def test_rules_reject_bad_hex(tt_dir):
    from services import toml_settings as ts
    with pytest.raises(ValueError):
        ts.save_rules_structured([{"client_random_prefix": "xyz", "action": "allow"}])
    with pytest.raises(ValueError):
        ts.save_rules_structured([{"client_random_auth_key": "abcd", "action": "allow"}])


GOOD_VPN = '''listen_address = "0.0.0.0:443"
credentials_file = "credentials.toml"

[reverse_proxy]
server_address = "127.0.0.1:2053"
path_mask = "/proxybee"
'''


def test_vpn_without_panel_proxy_is_refused():
    from services.reload import validate_vpn_text
    assert validate_vpn_text(GOOD_VPN) == ""
    # What install.sh actually writes: the proxy hands every path to the panel.
    assert validate_vpn_text(GOOD_VPN.replace('path_mask = "/proxybee"', 'path_mask = "/"')) == ""
    assert "reverse_proxy" in validate_vpn_text(GOOD_VPN.replace('path_mask = "/proxybee"', 'path_mask = "/other"'))
    assert "reverse_proxy" in validate_vpn_text(GOOD_VPN.split("[reverse_proxy]")[0])
    assert "reverse_proxy" in validate_vpn_text(GOOD_VPN.replace("2053", "9999"))
    assert validate_vpn_text("listen_address = ") != ""
    assert "credentials_file" in validate_vpn_text('listen_address = "0.0.0.0:443"\n')


def test_structured_save_keeps_unknown_sections(tt_dir):
    from services import toml_settings as ts
    (tt_dir / "vpn.toml").write_text(GOOD_VPN + '\n[icmp]\ninterface_name = "eth0"\n')
    ts.save_vpn_structured({"core": {"ipv6_available": False}})
    text = (tt_dir / "vpn.toml").read_text()
    assert "[icmp]" in text and "ipv6_available = false" in text and "[reverse_proxy]" in text


def test_prometheus_sums_label_series():
    from collector import parse_prometheus_metrics
    m = parse_prometheus_metrics('# HELP x\nclient_sessions{protocol_type="HTTP2"} 2\nclient_sessions{protocol_type="HTTP3"} 3\n')
    assert m["client_sessions"] == 5
