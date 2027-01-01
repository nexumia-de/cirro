"""Place store: persistence, fallbacks and the own location."""

import json

import pytest

gi = pytest.importorskip("gi")

from cirro.places import OWN, PlaceStore, coordinates  # noqa: E402


def test_missing_file_gives_only_the_own_location(tmp_path):
    store = PlaceStore(tmp_path / "places.json")
    assert store.model.get_n_items() == 1
    assert store.own.own and store.own.position is None
    assert store.own.title == "My Location"
    assert store.default is store.own
    assert not (tmp_path / "places.json").exists()


def test_round_trip(tmp_path):
    path = tmp_path / "cirro" / "places.json"
    store = PlaceStore(path)
    berlin = store.add(52.52, 13.405, default_name="Berlin")
    home = store.add(48.0, 8.0, custom_name="Home")
    store.default = home
    store.update_own(50.0, 9.0)

    again = PlaceStore(path)
    assert [p.title for p in again.places()] == ["Berlin", "Home"]
    assert again.places()[0].id == berlin.id
    assert again.default.id == home.id
    assert again.own.position == (50.0, 9.0)
    assert again.location_enabled
    assert json.loads(path.read_text())["version"] == 1


def test_title_falls_back_to_coordinates(tmp_path):
    store = PlaceStore(tmp_path / "places.json")
    place = store.add(52.5, -13.25)
    assert place.title == coordinates(52.5, -13.25) == "52.50° N, 13.25° W"
    place.default_name = "Somewhere"
    assert place.title == "Somewhere"
    place.custom_name = "Mine"
    assert place.title == "Mine"
    assert store.unnamed() == []


def test_corrupt_file_is_kept_aside(tmp_path):
    path = tmp_path / "places.json"
    path.write_text("{not json")
    store = PlaceStore(path)
    assert store.model.get_n_items() == 1
    assert (tmp_path / "places.json.bad").read_text() == "{not json"


def test_unknown_version_is_not_read(tmp_path):
    path = tmp_path / "places.json"
    path.write_text(
        json.dumps({"version": 99, "places": [{"id": "a", "latitude": 1, "longitude": 2}]})
    )
    assert PlaceStore(path).places() == []


def test_broken_place_is_skipped(tmp_path):
    path = tmp_path / "places.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "places": [
                    {"latitude": 1, "longitude": 2},
                    {"id": "b", "latitude": 3, "longitude": 4},
                ],
            }
        )
    )
    assert [p.id for p in PlaceStore(path).places()] == ["b"]


GOOD = {"id": "b", "latitude": 3, "longitude": 4}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "null",
        "5",
        '"places"',
        "{}",
        '{"version": []}',
        pytest.param("[" * 100_000, id="deep"),
        "\udcff",
    ],
)
def test_unusable_file_is_moved_aside(tmp_path, text):
    path = tmp_path / "places.json"
    path.write_text(text, errors="surrogateescape")
    before = path.read_bytes()
    store = PlaceStore(path)
    assert store.places() == [] and store.default is store.own
    assert not path.exists()
    assert (tmp_path / "places.json.bad").read_bytes() == before


@pytest.mark.parametrize("places", [5, None, "ab", {"b": GOOD}, True])
def test_places_of_the_wrong_shape_keep_the_rest(tmp_path, places):
    path = tmp_path / "places.json"
    own = {"id": "own", "latitude": 51.0, "longitude": 10.0}
    path.write_text(json.dumps({"version": 1, "own": own, "places": places}))
    before = path.read_text()
    store = PlaceStore(path)
    assert store.places() == [] and store.own.position == (51.0, 10.0)
    store.add(1.0, 2.0)
    assert (tmp_path / "places.json.bad").read_text() == before


@pytest.mark.parametrize(
    "broken",
    [
        None,
        5,
        "text",
        [],
        {},
        {**GOOD, "id": None},
        {**GOOD, "latitude": "north"},
        {**GOOD, "latitude": None},
        {**GOOD, "latitude": [1]},
        {**GOOD, "latitude": 91},
        {**GOOD, "longitude": float("nan")},
        {**GOOD, "longitude": float("inf")},
        {**GOOD, "longitude": 10**400},
    ],
)
def test_good_places_survive_a_broken_one(tmp_path, broken):
    path = tmp_path / "places.json"
    good = [GOOD, {**GOOD, "id": "c", "name": "Home"}]
    path.write_text(
        json.dumps({"version": 1, "default": "c", "places": [good[0], broken, good[1]]})
    )
    before = path.read_text()
    store = PlaceStore(path)
    assert [p.id for p in store.places()] == ["b", "c"]
    assert store.default.title == "Home"
    # Nothing is lost before or after the next save.
    assert path.read_text() == before
    store.add(1.0, 2.0)
    assert len(PlaceStore(path).places()) == 3
    assert (tmp_path / "places.json.bad").read_text() == before


@pytest.mark.parametrize(
    ("own", "title"),
    [
        (5, "My Location"),
        (["latitude"], "My Location"),
        ({"latitude": "x", "longitude": 1, "name": "Me"}, "Me"),
        ({"latitude": {}, "longitude": 1, "name": None}, "My Location"),
    ],
)
def test_broken_own_location_waits_for_a_fix(tmp_path, own, title):
    path = tmp_path / "places.json"
    path.write_text(json.dumps({"version": 1, "own": own, "places": [GOOD]}))
    store = PlaceStore(path)
    assert store.own.position is None and store.own.title == title
    assert [p.id for p in store.places()] == ["b"]
    assert (tmp_path / "places.json.bad").exists()


@pytest.mark.parametrize("default", [5, None, ["b"], {}, "gone", "\ud800"])
def test_unusable_default_is_the_own_location(tmp_path, default):
    path = tmp_path / "places.json"
    path.write_text(json.dumps({"version": 1, "default": default, "places": [GOOD]}))
    store = PlaceStore(path)
    assert store.default is store.own
    store.save()
    assert [p.id for p in PlaceStore(path).places()] == ["b"]


def test_default_and_id_as_numbers_still_match(tmp_path):
    path = tmp_path / "places.json"
    path.write_text(json.dumps({"version": 1, "default": 5, "places": [{**GOOD, "id": 5}]}))
    store = PlaceStore(path)
    assert store.default is store.places()[0]


@pytest.mark.parametrize("text", ['{"version": 1, "places": [5]}', "[]"])
def test_a_broken_file_is_not_overwritten_before_it_is_kept(tmp_path, text):
    path = tmp_path / "places.json"
    path.write_text(text)
    bad = tmp_path / "places.json.bad"
    bad.mkdir()  # stands in for a full disk: the file cannot be kept
    store = PlaceStore(path)
    store.add(1.0, 2.0)
    assert path.read_text() == text
    bad.rmdir()
    store.add(3.0, 4.0)
    assert bad.read_text() == text
    assert len(PlaceStore(path).places()) == 2


def test_saving_goes_on_when_the_broken_file_is_gone(tmp_path):
    path = tmp_path / "places.json"
    path.write_text("[]")
    (tmp_path / "places.json.bad").mkdir()
    store = PlaceStore(path)
    path.unlink()
    store.add(1.0, 2.0)
    assert len(PlaceStore(path).places()) == 1


def test_names_of_the_wrong_shape_keep_the_place(tmp_path):
    path = tmp_path / "places.json"
    names = {"name": None, "default_name": "A\ud800"}
    path.write_text(json.dumps({"version": 1, "places": [{**GOOD, **names}]}))
    store = PlaceStore(path)
    assert store.places()[0].title == "A?"
    store.save()
    assert PlaceStore(path).places()[0].title == "A?"


def test_read_only_store_leaves_a_broken_file_alone(tmp_path):
    path = tmp_path / "places.json"
    for text in ("[]", '{"version": 1, "places": [5]}'):
        path.write_text(text)
        assert PlaceStore(path, read_only=True).places() == []
        assert [p.name for p in tmp_path.iterdir()] == ["places.json"]


def test_deleted_default_falls_back_to_own(tmp_path):
    path = tmp_path / "places.json"
    store = PlaceStore(path)
    place = store.add(1.0, 2.0)
    store.default = place
    store.remove(place)
    assert store.default is store.own
    assert PlaceStore(path).default.id == OWN


def test_remove_and_restore(tmp_path):
    store = PlaceStore(tmp_path / "places.json")
    a, b, c = (store.add(i, i) for i in range(3))
    position = store.remove(b)
    assert store.places() == [a, c]
    store.restore(b, position)
    assert store.places() == [a, b, c]
    with pytest.raises(ValueError):
        store.remove(store.own)


def test_reorder(tmp_path):
    path = tmp_path / "places.json"
    store = PlaceStore(path)
    a, b, c = (store.add(i, i) for i in range(3))
    store.reorder(c, 1)
    assert store.places() == [c, a, b]
    store.reorder(c, 99)
    assert store.places() == [a, b, c]
    store.reorder(store.own, 3)
    assert store.model.get_item(0) is store.own
    assert [p.id for p in PlaceStore(path).places()] == [a.id, b.id, c.id]


def test_old_manual_flag_is_ignored(tmp_path):
    # Files from 0.2.x may mark the own location as set by hand.
    path = tmp_path / "places.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "own": {"id": "own", "latitude": 51.0, "longitude": 10.0, "manual": True},
            }
        )
    )
    store = PlaceStore(path)
    assert store.own.position == (51.0, 10.0)
    store.update_own(50.0, 9.0)
    assert "manual" not in json.loads(path.read_text())["own"]


def test_small_moves_keep_the_own_name(tmp_path):
    store = PlaceStore(tmp_path / "places.json")
    store.update_own(50.0, 9.0)
    store.own.default_name = "Fulda"
    assert not store.update_own(50.003, 9.003)
    assert store.own.default_name == "Fulda"
    assert store.update_own(50.1, 9.0)
    assert store.own.default_name == ""


def test_read_only_store_never_writes(tmp_path):
    path = tmp_path / "places.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "places": [{"id": "a", "latitude": 1, "longitude": 2, "default_name": "A"}],
            }
        )
    )
    before = path.read_text()
    store = PlaceStore(path, read_only=True)
    store.add(3.0, 4.0)
    store.update_own(5.0, 6.0)
    assert path.read_text() == before
