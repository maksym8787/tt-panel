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


def test_changes_that_cancel_out_skip_the_restart(tt_dir, monkeypatch):
    import os
    from services import reload as rl
    for f in rl.CONFIG_FILES:
        f.write_text("# %s\n" % f.name)
    pid = str(os.getpid())  # a live process, so /proc-style start time exists on Linux
    monkeypatch.setattr(rl, "service_state", lambda: ("active", pid))
    started = {"t": 0.0}
    real_stat = os.stat
    monkeypatch.setattr(rl.os, "stat", lambda p, *a, **k: type("S", (), {"st_mtime": started["t"]})()
                        if str(p).startswith("/proc/") else real_stat(p, *a, **k))
    restarts = []
    monkeypatch.setattr(rl, "restart_safely", lambda: restarts.append(1) or (True, "", False))
    rl.snapshot_last_good()

    rl._set_pending("user_add:x, user_delete:x")
    assert rl._apply("config_change").get("noop") is True
    assert not restarts and not rl.is_reload_pending()

    # a log level change is not in the files: it still restarts
    rl._set_pending("log_level:info")
    rl._apply("config_change")
    assert restarts == [1]

    # a real difference restarts
    rl.CREDS_TOML.write_text("# changed\n")
    rl._set_pending("user_add:y")
    rl._apply("config_change")
    assert restarts == [1, 1]

    # a snapshot older than the running process is not trusted
    rl.CREDS_TOML.write_text("# %s\n" % rl.CREDS_TOML.name)
    started["t"] = 4e9
    rl._set_pending("user_delete:y")
    rl._apply("config_change")
    assert restarts == [1, 1, 1]


def test_rollback_keeps_accounts_when_other_files_suffice(tt_dir, monkeypatch):
    from services import reload as rl
    for f in rl.CONFIG_FILES:
        f.write_text("# good %s\n" % f.name)
    rl.snapshot_last_good()
    rl.VPN_TOML.write_text("# broken\n")
    rl.CREDS_TOML.write_text("# new accounts\n")
    monkeypatch.setattr(rl, "validate_all", lambda: "")
    monkeypatch.setattr(rl, "_systemctl", lambda *a, **k: (True, ""))
    health = iter([False, True])                     # fails with new files, fine after step 1
    monkeypatch.setattr(rl, "_wait_healthy", lambda *a, **k: next(health))
    monkeypatch.setattr("services.notify.notify_event", lambda *a, **k: None)
    paused = []
    monkeypatch.setattr("services.sync.pause_for_rollback", lambda: paused.append(1))
    ok, err, rolled = rl.restart_safely()
    assert not ok and rolled
    assert rl.VPN_TOML.read_text() == "# good vpn.toml\n"
    assert rl.CREDS_TOML.read_text() == "# new accounts\n", "accounts must survive"
    assert not paused


def test_rollback_of_accounts_pauses_sync(tt_dir, monkeypatch):
    from services import reload as rl
    for f in rl.CONFIG_FILES:
        f.write_text("# good %s\n" % f.name)
    rl.snapshot_last_good()
    rl.CREDS_TOML.write_text("# new accounts\n")
    monkeypatch.setattr(rl, "validate_all", lambda: "")
    monkeypatch.setattr(rl, "_systemctl", lambda *a, **k: (True, ""))
    health = iter([False, True])                     # step 1 has nothing to restore
    monkeypatch.setattr(rl, "_wait_healthy", lambda *a, **k: next(health))
    monkeypatch.setattr("services.notify.notify_event", lambda *a, **k: None)
    paused = []
    monkeypatch.setattr("services.sync.pause_for_rollback", lambda: paused.append(1))
    ok, err, rolled = rl.restart_safely()
    assert rolled and paused == [1]
    assert rl.CREDS_TOML.read_text() == "# good credentials.toml\n"
