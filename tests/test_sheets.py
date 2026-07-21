import pytest

from scout import sheets

SHEET = "https://docs.google.com/spreadsheets/d/ABC123_x-y/edit?gid=42#gid=42"


def test_csv_export_url_keeps_id_and_gid():
    assert sheets.csv_export_url(SHEET) == (
        "https://docs.google.com/spreadsheets/d/ABC123_x-y/export?format=csv&gid=42"
    )


def test_csv_export_url_defaults_gid_to_zero():
    url = sheets.csv_export_url("https://docs.google.com/spreadsheets/d/ABC/edit")
    assert url.endswith("gid=0")


def test_csv_export_url_rejects_other_links():
    with pytest.raises(ValueError):
        sheets.csv_export_url("https://example.com/table")


@pytest.mark.parametrize(
    "cell,expected",
    [
        ("https://www.instagram.com/demo.blogger?igsh=abc==", "demo.blogger"),
        ("https://instagram.com/demoblogger", "demoblogger"),
        ("https://www.instagram.com/12.demo/profilecard/?igsh=x", "12.demo"),
        ("https://www.instagram.com/demo_r", "demo_r"),
        ("", None),
        ("просто текст", None),
        ("https://www.instagram.com/p/CxYz123/", None),
    ],
)
def test_extract_handle(cell, expected):
    assert sheets.extract_handle(cell) == expected


def test_parse_csv_skips_blanks_and_duplicates():
    csv_text = (
        "1,https://www.instagram.com/one?igsh=q\n"
        ",\n"
        ",\n"
        "2,https://instagram.com/two\n"
        "3,https://www.instagram.com/ONE\n"
        "4,заметка без ссылки\n"
    )
    assert sheets.parse_csv(csv_text) == ["one", "two"]
