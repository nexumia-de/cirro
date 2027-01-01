"""CAP warnings per place, with DWD's recorded status of 2026-11-22
04:38 UTC (tests/data/cap, docs/data-sources.md section 4)."""

import io
import os
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from cirro.warnings import cap, text

ZIP = (
    Path(__file__).parent
    / "data"
    / "cap"
    / "Z_CAP_C_EDZW_LATEST_PVW_STATUS_PREMIUMDWD_COMMUNEUNION_EN.zip"
)
NOW = datetime(2026, 11, 22, 4, 45, tzinfo=UTC)


@pytest.fixture(scope="module")
def warnings():
    return cap.parse_zip(ZIP.read_bytes())


def test_parses_every_warning(warnings):
    assert len(warnings) == 50
    assert {w.severity for w in warnings} == {"Minor"}
    assert {w.event for w in warnings} == {"icy surfaces", "fog", "frost", "near gale"}
    assert all(w.level == 1 and w.level_name == "Minor" for w in warnings)


def test_sea_warnings_have_no_polygon(warnings):
    sea = [w for w in warnings if w.event == "near gale"]
    assert len(sea) == 2
    assert all(not w.areas and w.expires is None for w in sea)
    assert sea[0].names in (("Östlich Fehmarn bis Rügen",), ("Östlich Rügen",))


def test_fields_and_times(warnings):
    warning = next(
        w
        for w in warnings
        if w.identifier.startswith("2.49.0.0.276.0.DWD.PVW.1795260780000.f33da1d1")
    )
    assert warning.event == "frost"
    assert warning.onset == datetime(2026, 11, 21, 20, 0, tzinfo=UTC)
    assert warning.expires == datetime(2026, 11, 22, 8, 0, tzinfo=UTC)
    assert warning.colour == (255, 235, 59)
    assert warning.headline == "Official WARNING of FROST"
    assert warning.description
    assert any(area.holes for area in warning.areas)


def test_point_in_area_and_hole():
    square = ((0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0), (0.0, 0.0))
    hole = ((4.0, 4.0), (4.0, 6.0), (6.0, 6.0), (6.0, 4.0), (4.0, 4.0))
    area = cap.Area(square, (hole,))
    assert area.contains(2, 2)
    assert not area.contains(5, 5)
    assert not area.contains(11, 5)


def test_warnings_at_a_place(warnings):
    # Freiburg: fog, frost and icy surfaces; Berlin Mitte: none.
    found = cap.at_point(warnings, 47.99, 7.85, NOW)
    assert cap.short(found) == "3 warnings: Fog, frost, icy surfaces"
    assert cap.at_point(warnings, 52.52, 13.40, NOW) == []


def test_expired_warnings_are_left_out(warnings):
    later = NOW + timedelta(days=2)
    assert cap.at_point(warnings, 47.99, 7.85, later) == []


def test_most_severe_first():
    def warning(severity, onset):
        return cap.Warning(
            "x",
            "Alert",
            severity.lower(),
            severity,
            "",
            "",
            "",
            "",
            "",
            "",
            onset,
            None,
            None,
            (cap.Area(((0, 0), (0, 1), (1, 1), (1, 0))),),
        )

    early, late = NOW, NOW + timedelta(hours=1)
    found = cap.at_point(
        [
            warning("Minor", early),
            warning("Severe", late),
            warning("Minor", late - timedelta(hours=2)),
        ],
        0.5,
        0.5,
        NOW,
    )
    assert [w.severity for w in found] == ["Severe", "Minor", "Minor"]
    assert found[1].onset < found[2].onset


def test_cancel_and_test_messages_are_skipped():
    alert = (
        b'<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">'
        b"<status>%s</status><msgType>%s</msgType><info/></alert>"
    )
    assert cap.parse_alert(alert % (b"Test", b"Alert")) is None
    assert cap.parse_alert(alert % (b"Actual", b"Cancel")) is None


def change_one(old, new, every=False):
    """The recorded status with `old` replaced in its first alert that
    contains it, or in every alert."""
    out, changed = io.BytesIO(), 0
    with zipfile.ZipFile(ZIP) as recorded, zipfile.ZipFile(out, "w") as archive:
        for name in recorded.namelist():
            data = recorded.read(name)
            if old in data and (every or not changed):
                data = data.replace(old, new, 1)
                changed += 1
            archive.writestr(name, data)
    assert changed
    return out.getvalue()


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"</alert>", b""),
        (b"<polygon>", b"<polygon>north,"),
        (b"<altitude>", b"<altitude>about "),
        (b"<onset>", b"<onset>soon "),
        (b"+01:00</expires>", b"</expires>"),  # no offset: cannot be compared
    ],
)
def test_a_malformed_alert_is_left_out_alone(old, new, caplog):
    found = cap.parse_zip(change_one(old, new))
    assert len(found) == 49
    assert len([r for r in caplog.records if "left out" in r.message]) == 1
    cap.at_point(found, 47.99, 7.85, NOW)


@pytest.mark.parametrize(
    ("old", "new", "bad"),
    [(b"</alert>", b"", 50), (b"<polygon>", b"<polygon>north,", 48)],  # 48: all but the sea's
)
def test_mostly_unreadable_alerts_are_not_no_warnings(old, new, bad):
    with pytest.raises(ValueError, match=f"{bad} of 50"):
        cap.parse_zip(change_one(old, new, every=True))


def test_an_alert_that_unpacks_too_large_is_left_out_alone(monkeypatch, caplog):
    sizes = sorted(info.file_size for info in zipfile.ZipFile(ZIP).infolist())
    monkeypatch.setattr(cap, "ALERT_LIMIT", sizes[-2])
    assert sizes[-2] < sizes[-1]
    assert len(cap.parse_zip(ZIP.read_bytes())) == 49
    assert "left out" in caplog.text


def test_a_status_that_unpacks_too_large_is_refused(monkeypatch):
    monkeypatch.setattr(cap, "STATUS_LIMIT", 1000)
    with pytest.raises(ValueError, match="unpacks to"):
        cap.parse_zip(ZIP.read_bytes())


@pytest.mark.parametrize("colour", [b"255 235", b"255 235 999", b"yellow"])
def test_a_malformed_colour_costs_only_the_colour(colour):
    found = cap.parse_zip(change_one(b"255 235 59", colour))
    assert len(found) == 50
    assert [w.colour for w in found].count(None) == 1


def test_as_of():
    checked = datetime(2026, 11, 22, 12, 0).astimezone()
    assert text.as_of(checked, checked + timedelta(hours=2)) == "as of 12:00"
    assert text.as_of(checked, checked + timedelta(days=1)) == "as of Sun 12:00"
    assert text.as_of(checked, checked + timedelta(days=9)) == "as of 22 Nov"
    assert text.none_known(checked, checked) == "No warnings as of 12:00"
    assert text.none_known(checked, checked, True) == "Warnings not available since 12:00"
    assert text.none_known(None, checked) == "Warnings not available"


def test_short_line():
    assert cap.short([]) == ""


def test_texts(warnings):
    warning = next(w for w in warnings if w.expires and w.onset)
    assert text.level(warning) == "Level 1 of 4 · Minor"
    assert text.period(warning, warning.onset).startswith("Now until ")
    before = warning.onset - timedelta(hours=1)
    assert text.period(warning, before).startswith("From ")
    sea = next(w for w in warnings if w.expires is None)
    assert text.period(sea, NOW) == "Now, until further notice"


def test_heights():
    assert text.heights(cap.Area((), (), 0.0, None)) == ""
    assert text.heights(cap.Area((), (), 1000.0, None)) == "Above 1000 m"
    assert text.heights(cap.Area((), (), 0.0, 800.0)) == "Below 800 m"


def test_all_heights_parse_as_no_limit(warnings):
    area = next(w for w in warnings if w.areas).areas[0]
    assert area.altitude_m == 0.0 and area.ceiling_m is None


def test_disk_cache_round_trip(tmp_path):
    from cirro.warnings.source import DiskCache

    cache = DiskCache(tmp_path / "w")
    assert cache.load() == (None, None, None)
    cache.save(b"zip", '"abc"', NOW)
    assert cache.load() == (b"zip", '"abc"', NOW)
    later = NOW + timedelta(minutes=10)
    cache.confirm('"abc"', later)
    assert cache.load() == (b"zip", '"abc"', later)
    cache.confirm('"newer, not saved"', later + timedelta(minutes=10))
    assert cache.load() == (b"zip", '"abc"', later)


@pytest.mark.parametrize("checked", [None, "", "yesterday", "2026-11-22T04:45:00"])
def test_a_cache_without_a_usable_time_dates_from_its_download(tmp_path, checked):
    """Version 0.9.1 and older saved no time."""
    from cirro.warnings.source import DiskCache

    (tmp_path / "status-EN.zip").write_bytes(b"zip")
    (tmp_path / "status-EN.etag").write_text('"abc"')
    os.utime(tmp_path / "status-EN.zip", (NOW.timestamp(), NOW.timestamp()))
    if checked is not None:
        (tmp_path / "status-EN.checked").write_text(checked)
    assert DiskCache(tmp_path).load() == (b"zip", '"abc"', NOW)


def test_detail_page_shows_the_instruction_as_body_text(warnings):
    gi = pytest.importorskip("gi")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk

    from cirro.warnings.view import INSTRUCTION_HEADING, WarningsDialog
    from tests.widgets import descendants

    if not Gtk.init_check():
        pytest.skip("no display")
    Adw.init()
    warning = next(w for w in warnings if w.instruction)
    labels = descendants(WarningsDialog([warning])._detail_page(warning), Gtk.Label)
    heading = next(label for label in labels if label.get_label() == INSTRUCTION_HEADING)
    advice = next(label for label in labels if label.get_label() == warning.instruction)
    assert heading.has_css_class("heading")
    assert not advice.has_css_class("dimmed")
    assert labels.index(heading) + 1 == labels.index(advice)


def test_a_warning_is_titled_with_its_event(warnings):
    gi = pytest.importorskip("gi")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk

    from cirro.warnings.view import WarningsDialog
    from tests.widgets import descendants

    if not Gtk.init_check():
        pytest.skip("no display")
    Adw.init()
    frost = next(w for w in warnings if w.event == "frost")
    fog = next(w for w in warnings if w.event == "fog")
    dialog = WarningsDialog([frost, fog])
    rows = descendants(dialog._list_page([frost, fog]), Adw.ActionRow)
    assert [row.get_title() for row in rows] == ["Frost", "Fog"]
    assert rows[0].get_subtitle().startswith("Level 1 of 4 · Minor\n")
    # The official headline is on the detail page.
    page = dialog._detail_page(frost)
    assert page.get_title() == "Frost"
    assert frost.headline in [label.get_label() for label in descendants(page, Gtk.Label)]
