from pathlib import Path

AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg", ".wma", ".alac", ".aiff", ".opus"}


def find_audio_files(folder: str):
    p = Path(folder)
    if not p.exists() or not p.is_dir():
        return []
    files = [str(f) for f in sorted(p.iterdir()) if f.suffix.lower() in AUDIO_EXTS and f.is_file()]
    return files

