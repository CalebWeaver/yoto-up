import pytest

from yoto_up import track_ops as ops
from yoto_up.models import (
    Card,
    CardContent,
    CardMedia,
    CardMetadata,
    Chapter,
    ChapterDisplay,
    TrackDisplay,
    Track,
    TranscodedAudio,
)


def _track(title, sha, key="01", duration=100):
    return Track(
        title=title,
        key=key,
        trackUrl=f"yoto:#{sha}",
        type="audio",
        format="mp3",
        duration=duration,
        fileSize=1000,
        channels="stereo",
        overlayLabel="1",
        display=TrackDisplay(icon16x16="yoto:#icon-" + title),
    )


def _chapter(title, sha, key, duration=100):
    return Chapter(
        title=title,
        key=key,
        tracks=[_track(title, sha, duration=duration)],
        duration=duration,
        display=ChapterDisplay(icon16x16="yoto:#chicon-" + title),
    )


def _card(*chapters, card_id="c1", title="June's Favorites"):
    return Card(
        cardId=card_id,
        title=title,
        content=CardContent(chapters=list(chapters)),
        metadata=CardMetadata(media=CardMedia(duration=sum(c.duration for c in chapters))),
    )


@pytest.fixture
def card():
    return _card(
        _chapter("Circle of Life", "aaa", "k1", 247),
        _chapter("Hakuna Matata", "bbb", "k2", 167),
        _chapter("Shiny", "ccc", "k3", 204),
    )


def _transcode(sha, duration=240, channels=2):
    return TranscodedAudio.model_validate(
        {
            "transcodedSha256": sha,
            "transcodedInfo": {
                "duration": duration,
                "fileSize": 5000,
                "channels": channels,
                "format": "mp3",
            },
        }
    )


# --- track_hash ------------------------------------------------------------


def test_track_hash_strips_prefix(card):
    assert ops.track_hash(card.content.chapters[0].tracks[0]) == "aaa"


# --- find_track ------------------------------------------------------------


def test_find_track_exact_match_ignores_case(card):
    assert ops.find_track(card, "circle of life") == (0, 0)


def test_find_track_unique_partial_match(card):
    assert ops.find_track(card, "hakuna") == (1, 0)


def test_find_track_by_number(card):
    assert ops.find_track(card, "3") == (2, 0)


def test_find_track_no_match_lists_titles(card):
    with pytest.raises(LookupError, match="Shiny"):
        ops.find_track(card, "Let It Go")


def test_find_track_ambiguous_partial_match():
    c = _card(_chapter("Be Prepared", "a", "k1"), _chapter("Be Our Guest", "b", "k2"))
    with pytest.raises(LookupError, match="more than one"):
        ops.find_track(c, "be ")


# --- replace_track_audio ---------------------------------------------------


def test_replace_swaps_audio_and_keeps_name_icon_and_order(card):
    old = ops.replace_track_audio(card, 0, 0, _transcode("new", duration=240))
    ch = card.content.chapters[0]
    tr = ch.tracks[0]
    assert old == "aaa"
    assert tr.trackUrl == "yoto:#new"
    assert (tr.duration, tr.fileSize, tr.channels, tr.format) == (240, 5000, "stereo", "mp3")
    assert (tr.title, tr.key, tr.display.icon16x16) == ("Circle of Life", "01", "yoto:#icon-Circle of Life")
    assert (ch.title, ch.key, ch.display.icon16x16) == ("Circle of Life", "k1", "yoto:#chicon-Circle of Life")
    assert [c.title for c in card.content.chapters] == ["Circle of Life", "Hakuna Matata", "Shiny"]


def test_replace_updates_chapter_and_card_duration(card):
    ops.replace_track_audio(card, 2, 0, _transcode("new", duration=176))
    assert card.content.chapters[2].duration == 176
    assert card.metadata.media.duration == 247 + 167 + 176


def test_replace_maps_mono_channels(card):
    ops.replace_track_audio(card, 0, 0, _transcode("new", channels=1))
    assert card.content.chapters[0].tracks[0].channels == "mono"


# --- title matching for sync -------------------------------------------------


@pytest.mark.parametrize(
    "filename, track_title",
    [
        ("The Lion King - Circle of Life.mp3", "Circle of Life"),
        ("Bluey - Bluey Theme Tune (Extended).mp3", "Bluey Theme Tune"),
        ("Pentatonix - Mary, Did You Know.mp3", "Mary, Did You Know?"),
        ("07 - Shiny.m4a", "Shiny"),
        ("Shiny.mp3", "SHINY"),
    ],
)
def test_filename_matches_track_title(filename, track_title):
    assert ops.match_key(track_title) in ops.filename_keys(filename)


def test_match_files_to_tracks(card):
    files = ["/m/The Lion King - Circle of Life.mp3", "/m/Moana - Shiny.mp3", "/m/Frozen - Let It Go.mp3"]
    matched, unmatched = ops.match_files_to_tracks(card, files)
    assert matched == {
        "/m/The Lion King - Circle of Life.mp3": (0, 0),
        "/m/Moana - Shiny.mp3": (2, 0),
    }
    assert unmatched == ["/m/Frozen - Let It Go.mp3"]


def test_match_files_never_assigns_two_files_to_one_track(card):
    files = ["/a/Shiny.mp3", "/b/Moana - Shiny.mp3"]
    matched, unmatched = ops.match_files_to_tracks(card, files)
    assert list(matched.values()) == [(2, 0)]
    assert len(unmatched) == 1


def test_title_from_filename():
    assert ops.title_from_filename("/m/Frozen - Let It Go.mp3") == "Let It Go"
    assert ops.title_from_filename("/m/03 - Let It Go.mp3") == "Let It Go"
    assert ops.title_from_filename("/m/Let It Go.mp3") == "Let It Go"


# --- find_duplicates ---------------------------------------------------------


def test_find_duplicates_across_and_within_cards():
    a = _card(_chapter("Shiny", "s1", "k1"), _chapter("Shiny again", "s1", "k2"), card_id="A", title="Card A")
    b = _card(_chapter("Shiny", "s1", "k1"), _chapter("Unique", "u1", "k2"), card_id="B", title="Card B")
    dups = ops.find_duplicates([a, b])
    assert list(dups) == ["s1"]
    assert [(p.card_id, p.chapter_title) for p in dups["s1"]] == [
        ("A", "Shiny"),
        ("A", "Shiny again"),
        ("B", "Shiny"),
    ]


def test_find_duplicates_none():
    assert ops.find_duplicates([_card(_chapter("X", "x", "k1"))]) == {}


# --- append_chapter ----------------------------------------------------------


def test_append_chapter_gets_free_key_next_label_and_updates_length(card):
    new = _chapter("Let It Go", "new", "01", 200)
    new.key, new.overlayLabel, new.duration = "01", "1", None
    card.content.chapters[0].key = "04"  # make the obvious next key already taken
    ops.append_chapter(card, new)
    assert card.content.chapters[-1] is new
    assert new.key not in {c.key for c in card.content.chapters[:-1]}
    assert new.overlayLabel == "4"
    assert new.duration == 200
    assert card.metadata.media.duration == 247 + 167 + 204 + 200
