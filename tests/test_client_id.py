import pytest

from yoto_up import client_id as cid


@pytest.fixture
def id_file(tmp_path, monkeypatch):
    path = tmp_path / "client_id.txt"
    monkeypatch.setattr(cid, "CLIENT_ID_FILE", path)
    monkeypatch.delenv(cid.ENV_VAR, raising=False)
    return path


def test_falls_back_to_default(id_file):
    assert cid.resolve_client_id() == cid.DEFAULT_CLIENT_ID


def test_reads_file(id_file):
    id_file.write_text("  tpc_from_file \n")
    assert cid.resolve_client_id() == "tpc_from_file"


def test_file_ignores_comments_and_blank_lines(id_file):
    id_file.write_text("# my Yoto key\n\ntpc_from_file\n")
    assert cid.resolve_client_id() == "tpc_from_file"


def test_empty_file_falls_back(id_file):
    id_file.write_text("\n  \n")
    assert cid.resolve_client_id() == cid.DEFAULT_CLIENT_ID


def test_env_beats_file(id_file, monkeypatch):
    id_file.write_text("tpc_from_file")
    monkeypatch.setenv(cid.ENV_VAR, " tpc_from_env ")
    assert cid.resolve_client_id() == "tpc_from_env"


def test_explicit_beats_env(id_file, monkeypatch):
    monkeypatch.setenv(cid.ENV_VAR, "tpc_from_env")
    assert cid.resolve_client_id("tpc_explicit") == "tpc_explicit"


def test_blank_explicit_is_ignored(id_file):
    id_file.write_text("tpc_from_file")
    assert cid.resolve_client_id("  ") == "tpc_from_file"



def test_save_client_id_round_trips(id_file):
    cid.save_client_id(" tpc_saved ")
    assert cid.resolve_client_id() == "tpc_saved"
    assert id_file.read_text() == "tpc_saved\n"


def test_save_client_id_rejects_blank(id_file):
    with pytest.raises(ValueError):
        cid.save_client_id("   ")


def test_explain_auth_error_adds_help_for_rejected_key():
    msg = cid.explain_auth_error('{"error":"unauthorized_client"}')
    assert "set-client-id" in msg and "dashboard.yoto.dev" in msg


def test_explain_auth_error_leaves_other_errors_alone():
    assert cid.explain_auth_error("invalid_grant") == "invalid_grant"
