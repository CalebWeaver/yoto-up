"""Card edits that don't talk to the network: find, swap and match tracks.

The CLI commands ``replace-track``, ``sync-folder`` and ``find-duplicates``
do the uploading and saving; everything here works on Card models only, so
it can be tested without a Yoto account.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from yoto_up.models import Card, Chapter, Track, TranscodedAudio

_YOTO_PREFIX = "yoto:#"
_LEADING_NUMBER = re.compile(r"^\s*\d{1,3}\s*[-_.)\]]*\s+")
_BRACKETED = re.compile(r"[(\[][^)\]]*[)\]]")
_NON_ALNUM = re.compile(r"[^0-9a-z]+")


def track_hash(track: Track) -> str | None:
    url = track.trackUrl or ""
    return url[len(_YOTO_PREFIX):] if url.startswith(_YOTO_PREFIX) else None


def _positions(card: Card):
    for ci, ch in enumerate(card.content.chapters or []):
        for ti, tr in enumerate(ch.tracks):
            yield ci, ti, ch, tr


def _titles(ch, tr) -> set[str]:
    return {ch.title.casefold(), tr.title.casefold()}


def _label(ch, tr) -> str:
    return ch.title if len(ch.tracks) == 1 else f"{ch.title} / {tr.title}"


def find_track(card: Card, query: str) -> tuple[int, int]:
    """Locate one track by its title (exact, then unique partial) or 1-based number."""
    positions = list(_positions(card))
    q = query.strip().casefold()
    if q.isdigit() and 1 <= int(q) <= len(positions):
        ci, ti, _, _ = positions[int(q) - 1]
        return ci, ti
    exact = [(ci, ti) for ci, ti, ch, tr in positions if q in _titles(ch, tr)]
    if len(exact) == 1:
        return exact[0]
    partial = exact or [
        (ci, ti) for ci, ti, ch, tr in positions if any(q in t for t in _titles(ch, tr))
    ]
    if len(partial) == 1:
        return partial[0]
    if partial:
        names = ", ".join(_label(*card_pos(card, ci, ti)) for ci, ti in partial)
        raise LookupError(f"'{query}' matches more than one track: {names}")
    names = ", ".join(f"{n}. {_label(ch, tr)}" for n, (_, _, ch, tr) in enumerate(positions, 1))
    raise LookupError(f"No track matches '{query}'. Tracks on this card: {names}")


def card_pos(card: Card, ci: int, ti: int):
    ch = card.content.chapters[ci]
    return ch, ch.tracks[ti]


def replace_track_audio(card: Card, ci: int, ti: int, transcoded: TranscodedAudio) -> str | None:
    """Point one track at new transcoded audio, keeping its title, key, icon and position.

    Returns the track's previous audio hash.
    """
    ch, tr = card_pos(card, ci, ti)
    old = track_hash(tr)
    info = transcoded.transcodedInfo
    tr.trackUrl = _YOTO_PREFIX + transcoded.transcodedSha256
    if info:
        if info.duration is not None:
            tr.duration = info.duration
        if info.fileSize is not None:
            tr.fileSize = info.fileSize
        if info.format:
            tr.format = info.format
        if info.channels is not None:
            tr.channels = {1: "mono", 2: "stereo"}.get(info.channels, info.channels)
    _recompute_durations(card)
    return old


def append_chapter(card: Card, chapter: Chapter) -> None:
    """Add a chapter at the end with a key and number that don't clash with existing ones."""
    chapters = card.content.chapters
    used = {c.key for c in chapters}
    n = len(chapters) + 1
    while f"{n:02d}" in used:
        n += 1
    chapter.key = f"{n:02d}"
    chapter.overlayLabel = str(len(chapters) + 1)
    chapter.duration = sum(t.duration or 0 for t in chapter.tracks)
    chapters.append(chapter)
    _recompute_durations(card)


def _recompute_durations(card: Card) -> None:
    for ch in card.content.chapters or []:
        if ch.duration is not None:
            ch.duration = sum(t.duration or 0 for t in ch.tracks)
    media = card.metadata.media if card.metadata else None
    if media and media.duration is not None:
        media.duration = sum(t.duration or 0 for _, _, _, t in _positions(card))


def match_key(title: str) -> str:
    """Comparison form of a title: no brackets, punctuation, spacing or case."""
    return _NON_ALNUM.sub("", _BRACKETED.sub("", title.casefold()))


def filename_keys(path: str) -> set[str]:
    """Match keys a file name could stand for: the whole name and the part after 'Artist - '."""
    stem = _LEADING_NUMBER.sub("", Path(path).stem)
    keys = {match_key(stem), match_key(stem.rsplit(" - ", 1)[-1])}
    keys.discard("")
    return keys


def title_from_filename(path: str) -> str:
    stem = _LEADING_NUMBER.sub("", Path(path).stem)
    return stem.rsplit(" - ", 1)[-1].strip() or stem


def match_files_to_tracks(card: Card, files: list[str]):
    """Pair each file with at most one track by title. Returns (matched, unmatched)."""
    by_key: dict[str, tuple[int, int]] = {}
    for ci, ti, ch, tr in _positions(card):
        for title in (ch.title, tr.title):
            by_key.setdefault(match_key(title), (ci, ti))
    matched: dict[str, tuple[int, int]] = {}
    unmatched: list[str] = []
    taken: set[tuple[int, int]] = set()
    for f in files:
        pos = next((by_key[k] for k in filename_keys(f) if k in by_key), None)
        if pos is None or pos in taken:
            unmatched.append(f)
        else:
            matched[f] = pos
            taken.add(pos)
    return matched, unmatched


@dataclass(frozen=True)
class TrackPlace:
    card_id: str | None
    card_title: str
    chapter_title: str
    track_title: str


def find_duplicates(cards: list[Card]) -> dict[str, list[TrackPlace]]:
    """Group tracks that use the same uploaded audio; only groups of two or more."""
    seen: dict[str, list[TrackPlace]] = {}
    for card in cards:
        for _, _, ch, tr in _positions(card):
            h = track_hash(tr)
            if h:
                seen.setdefault(h, []).append(TrackPlace(card.cardId, card.title, ch.title, tr.title))
    return {h: places for h, places in seen.items() if len(places) > 1}
