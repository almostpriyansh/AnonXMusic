from anony.helpers._utilities import Utilities

utils = Utilities()


def test_to_seconds_handles_bad_values():
    assert utils.to_seconds(None) == 0
    assert utils.to_seconds("LIVE") == 0
    assert utils.to_seconds("") == 0
    assert utils.to_seconds("3:45") == 225
    assert utils.to_seconds("1:02:03") == 3723


def test_safe_stream_url_blocks_private_targets():
    assert utils.is_safe_stream_url("file:///etc/passwd") is False
    assert utils.is_safe_stream_url("http://127.0.0.1/stream.m3u8") is False
    assert utils.is_safe_stream_url("http://localhost/live.m3u8") is False
    assert utils.is_safe_stream_url("http://192.168.1.10/a.m3u8") is False
    assert utils.is_safe_stream_url("https://1.1.1.1/live.m3u8") is True


def test_format_duration():
    assert utils.format_duration(65) == "1:05"
    assert utils.format_duration(3723) == "1:02:03"
