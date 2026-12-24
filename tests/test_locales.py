import json
from pathlib import Path


def test_english_play_queued_html_balanced():
    data = json.loads(Path("anony/locales/en.json").read_text())
    text = data["play_queued"]
    assert text.count("<b>") == text.count("</b>")
    assert text.count("<u>") == text.count("</u>")


def test_all_locales_have_english_keys():
    en = json.loads(Path("anony/locales/en.json").read_text())
    for path in Path("anony/locales").glob("*.json"):
        data = json.loads(path.read_text())
        missing = set(en) - set(data)
        assert not missing, f"{path.name} missing {sorted(missing)[:8]}"
