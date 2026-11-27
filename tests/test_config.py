import pytest
from smsfin import config

def test_load_missing_env_key_raises_named_error(tmp_path):
    (tmp_path / ".env").write_text("TELEGRAM_CHAT_ID=1\n")
    (tmp_path / "settings.toml").write_text("")
    with pytest.raises(config.ConfigError, match="TELEGRAM_BOT_TOKEN"):
        config.load(tmp_path)

def test_load_reads_env_and_settings(tmp_path):
    (tmp_path / ".env").write_text("TELEGRAM_BOT_TOKEN=t\nTELEGRAM_CHAT_ID=\nPDF_PASS_NRB=9750\n")
    (tmp_path / "settings.toml").write_text('[ebl]\ndue_day = 15\n')
    c = config.load(tmp_path)
    assert c.telegram_token == "t" and c.chat_id == ""
    assert c.pdf_passwords["NRB"] == "9750" and c.pdf_passwords.get("DBBL", "") == ""
    assert c.ebl_due_day == 15
