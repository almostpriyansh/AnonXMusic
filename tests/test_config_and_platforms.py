from config import Config
from anony.core.platforms import Platforms


def test_config_accepts_empty_numeric_env(monkeypatch):
    monkeypatch.setenv("API_ID", "")
    monkeypatch.setenv("LOGGER_ID", "")
    monkeypatch.setenv("OWNER_ID", "")
    cfg = Config()
    assert cfg.API_ID == 0
    assert cfg.LOGGER_ID == 0


def test_cookies_url_accepts_non_batbin(monkeypatch):
    monkeypatch.setenv("COOKIES_URL", "https://example.com/cookies.txt https://batbin.me/abc")
    cfg = Config()
    assert "https://example.com/cookies.txt" in cfg.COOKIES_URL
    assert "https://batbin.me/abc" in cfg.COOKIES_URL


def test_platform_url_detection():
    p = Platforms()
    assert p.matches("https://open.spotify.com/track/abc123")
    assert p.matches("https://music.apple.com/us/album/song/1?i=2")
    assert p.matches("https://soundcloud.com/artist/track")
    assert not p.matches("https://youtube.com/watch?v=dQw4w9WgXcQ")
