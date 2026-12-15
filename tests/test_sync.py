"""Two in-memory "servers" exchanging account records through services.sync."""
import copy

import pytest

import services.sync as sync


class Server:
    def __init__(self, name, users):
        self.name = name
        self.db = {"panel_settings": {}, "cluster": {"sync_enabled": True, "key": "k" * 43, "peers": []}}
        self.clients = [{"username": u, "password": p, "enabled": True, "created_at": "2026-01-01T00:00:00"}
                        for u, p in users.items()]
        self.reloads = []

    def usernames(self):
        return sorted(c["username"] for c in self.clients)


@pytest.fixture
def world(monkeypatch):
    cur = {}

    def use(server):
        cur["s"] = server

    def load():
        return copy.deepcopy(cur["s"].db)

    def update(fn):
        d = cur["s"].db
        return fn(d)

    monkeypatch.setattr("auth.load_panel_db", load)
    monkeypatch.setattr("auth.update_panel_db", update)
    monkeypatch.setattr("services.credentials.parse_credentials", lambda: copy.deepcopy(cur["s"].clients))
    monkeypatch.setattr("services.credentials.write_credentials",
                        lambda rows: setattr(cur["s"], "clients", copy.deepcopy(rows)))
    monkeypatch.setattr(sync, "me", lambda: cur["s"].name)
    monkeypatch.setattr("services.reload.schedule_reload", lambda d="": cur["s"].reloads.append(d))
    return use


def exchange(use, src, dst):
    use(src)
    state = sync.export_state()["accounts"]
    use(dst)
    return sync.merge(state, src.name)


def test_new_server_receives_everything(world):
    a = Server("a", {"x": "px", "y": "py"})
    b = Server("b", {})
    assert sorted(exchange(world, a, b)) == ["x", "y"]
    assert b.usernames() == ["x", "y"] and b.reloads


def test_add_change_delete_propagate_both_ways(world):
    a, b = Server("a", {"x": "px", "y": "py"}), Server("b", {"x": "px", "y": "py"})
    exchange(world, a, b)
    exchange(world, b, a)
    assert not b.reloads, "identical servers must not restart each other"
    a.clients.append({"username": "z", "password": "pz", "enabled": True, "created_at": ""})
    a.clients[0]["password"] = "px2"
    assert sorted(exchange(world, a, b)) == ["x", "z"]
    assert {c["username"]: c["password"] for c in b.clients} == {"x": "px2", "y": "py", "z": "pz"}
    b.clients = [c for c in b.clients if c["username"] != "y"]
    assert exchange(world, b, a) == ["y"]
    assert a.usernames() == ["x", "z"]
    # The tombstone keeps y deleted even though nothing else changed.
    assert exchange(world, a, b) == []
    assert b.usernames() == ["x", "z"]


def test_newer_change_wins(world, monkeypatch):
    a, b = Server("a", {"x": "p0"}), Server("b", {"x": "p0"})
    exchange(world, a, b)
    clock = [1000.0]
    monkeypatch.setattr(sync.time, "time", lambda: clock[0])
    a.clients[0]["password"] = "from-a"
    world(a); sync.export_state()
    clock[0] = 2000.0
    b.clients[0]["password"] = "from-b"
    world(b); sync.export_state()
    exchange(world, b, a)
    exchange(world, a, b)
    assert a.clients[0]["password"] == b.clients[0]["password"] == "from-b"


def test_mass_disappearance_pauses_instead_of_spreading(world):
    a = Server("a", {u: "p" for u in "abcdef"})
    b = Server("b", {u: "p" for u in "abcdef"})
    exchange(world, a, b)
    world(a); sync.export_state()
    a.clients = a.clients[:1]          # e.g. a reinstall with an almost empty file
    world(a)
    state = sync.export_state()["accounts"]
    assert a.db["cluster"].get("paused") == "local_mass_delete"
    assert sum(1 for r in state.values() if not r.get("d")) == 6
    world(b)
    assert sync.merge(state, "a") == []
    assert b.usernames() == sorted("abcdef")


def test_invalid_records_are_ignored(world):
    b = Server("b", {"x": "px"})
    world(b)
    bad = {"../etc": {"p": "x", "t": 9e9}, "ok-user": {"p": "", "t": 9e9}, "__no_users__": {"p": "x", "t": 9e9}}
    assert sync.merge(bad, "evil") == []
    assert b.usernames() == ["x"]


def test_signature_round_trip(world, monkeypatch):
    a = Server("a", {})
    world(a)

    class Req:
        def __init__(self, headers):
            self.headers = {k.lower(): v for k, v in headers.items()}

    hdrs = sync.sign_headers(a.db["cluster"]["key"], "/api/sync/state")
    assert sync.verify_request(Req(hdrs), "/api/sync/state") == "a"
    assert sync.verify_request(Req(hdrs), "/api/sync/state") is None        # replay
    hdrs2 = sync.sign_headers(a.db["cluster"]["key"], "/api/sync/state")
    assert sync.verify_request(Req(hdrs2), "/api/sync/nudge") is None       # other path
    a.db["cluster"]["key"] = "x" * 43
    hdrs3 = sync.sign_headers("k" * 43, "/api/sync/state")
    assert sync.verify_request(Req(hdrs3), "/api/sync/state") is None       # wrong key


def test_note_change_does_not_restart_peers(world, monkeypatch):
    a, b = Server("a", {"x": "px"}), Server("b", {"x": "px"})
    exchange(world, a, b)
    exchange(world, b, a)
    clock = [sync.time.time() + 10]
    monkeypatch.setattr(sync.time, "time", lambda: clock[0])
    a.db["user_notes"] = {"x": "laptop"}
    assert exchange(world, a, b) == ["x"]
    assert b.db["user_notes"] == {"x": "laptop"}
    assert not b.reloads, "a note is not in credentials.toml"


def test_future_and_infinite_timestamps_are_rejected(world):
    b = Server("b", {"x": "px"})
    world(b)
    bad = {"x": {"p": "evil", "e": True, "t": float("inf")}, "y": {"p": "py", "t": sync.time.time() + 86400},
           "z": {"p": "a\x01b", "t": 1}}
    assert sync.merge(bad, "evil") == []
    assert {c["username"]: c["password"] for c in b.clients} == {"x": "px"}
