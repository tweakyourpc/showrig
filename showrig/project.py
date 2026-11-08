"""A Showrig film folder: the storyboard, the user's assets, generated work and outputs.

    my-film/
      showrig.json      the storyboard (written by the wizard, safe to hand-edit)
      STORYBOARD.md     a readable copy for sign-off
      assets/           your clips, voice files and music
      work/             everything Showrig generates; any of it can be deleted and rebuilt
      out/              <slug>.fcproj, <slug>.mp4, <slug>.srt
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from .platforms import acquire_lock, release_lock

SCHEMA = 1
SKIP_DIRS = {"work", "out", ".git"}


def tree_files(folder: Path) -> list[Path]:
    """Every file under a folder, in a stable order, leaving out Showrig's work/ and out/ and any .git."""
    files = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        files += [Path(dirpath) / f for f in sorted(filenames)]
    return files


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "film"


def probe(path: Path) -> dict:
    """Width, height, fps and duration of a media file (audio-only files have no width)."""
    out = subprocess.check_output(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe,data", "-show_entries",
                                   "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,format_name",
                                   "-of", "json", str(path)], text=True, timeout=30)
    data = json.loads(out)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    num, _, den = video.get("r_frame_rate", "0/1").partition("/")
    duration = float(data.get("format", {}).get("duration") or 0)
    return {"width": video.get("width"), "height": video.get("height"),
            "fps": round(int(num) / int(den or 1), 3) if video else None,
            "duration": duration, "still": bool(video and not duration),
            "audio": any(s.get("codec_type") == "audio" for s in data.get("streams", []))}


@contextmanager
def film_lock(root: Path):
    """Prevent concurrent producers from deleting or replacing each other's work."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".render.lock").open("a") as lock:
        try:
            acquire_lock(lock)
        except BlockingIOError:
            raise SystemExit("This film is already rendering. Wait for it or cancel that render.")
        try:
            yield
        finally:
            release_lock(lock)


@dataclass
class Film:
    root: Path
    board: dict
    _digests: dict | None = field(default=None, repr=False, compare=False)
    _digests_dirty: bool = field(default=False, repr=False, compare=False)

    @classmethod
    def load(cls, root: Path) -> Film:
        root = root.resolve()
        path = root / "showrig.json"
        if not path.exists():
            raise SystemExit(f"{path} not found; run `showrig new {root}` first")
        board = json.loads(path.read_text())
        if board.get("showrig") != SCHEMA:
            raise SystemExit(f"{path}: unsupported storyboard version {board.get('showrig')}")
        return cls(root, board)

    def save(self) -> None:
        (self.root / "showrig.json").write_text(json.dumps(self.board, indent=2) + "\n")

    # Layout -----------------------------------------------------------------------------
    @property
    def work(self) -> Path:
        return self.root / "work"

    @property
    def out(self) -> Path:
        return self.root / "out"

    @property
    def name(self) -> str:
        return slug(self.board["title"])

    @property
    def fmt(self) -> dict:
        return self.board["format"]

    @property
    def style(self) -> dict:
        return self.board["style"]

    def asset(self, rel: str) -> Path:
        """User paths are relative to the film folder unless absolute."""
        p = Path(rel).expanduser()
        return p if p.is_absolute() else self.root / p

    def scenes(self, *kinds: str) -> list[dict]:
        return [s for s in self.board["scenes"] if not kinds or s["kind"] in kinds]

    # Incremental builds ----------------------------------------------------------------
    def fingerprint(self, *parts) -> str:
        """Hash JSON-able inputs by content, never by where the film sits, so a film copied to another folder or
        machine keeps its keys. A file contributes its SHA-256, a folder the names and contents of its files, and
        a string that is an absolute path to an existing file counts as that file (the storyboard stores media
        that way)."""
        def norm(x):
            if isinstance(x, str) and x.startswith("/") and "\n" not in x and len(x) < 4096:
                try:
                    if Path(x).is_file():
                        return ["file", self.digest(Path(x))]
                except OSError:
                    pass
                return x
            if isinstance(x, Path):
                if x.is_file():
                    return ["file", self.digest(x)]
                if x.is_dir():
                    return ["dir", {p.relative_to(x).as_posix(): self.digest(p) for p in tree_files(x)}]
                return ["missing", x.name]
            if isinstance(x, dict):
                return {k: norm(v) for k, v in sorted(x.items())}
            if isinstance(x, (list, tuple)):
                return [norm(v) for v in x]
            return x
        key = hashlib.sha256(json.dumps(["keys-v2", norm(parts)], sort_keys=True).encode()).hexdigest()[:16]
        self._save_digests()
        return key

    def digest(self, path: Path) -> str:
        """A file's SHA-256, remembered in work/.stamps/digests.json while its size, mtime, ctime and inode stay
        the same. A copied file has a new inode and ctime, so it is hashed again, once."""
        st = path.stat()
        tag = f"{path.resolve()}|{st.st_size}|{st.st_mtime_ns}|{st.st_ctime_ns}|{st.st_ino}"
        if self._digests is None:
            try:
                self._digests = json.loads((self.work / ".stamps" / "digests.json").read_text())
            except (OSError, ValueError):
                self._digests = {}
        if tag not in self._digests:
            with path.open("rb") as f:
                self._digests[tag] = hashlib.file_digest(f, "sha256").hexdigest()
            self._digests_dirty = True
        return self._digests[tag]

    def _save_digests(self) -> None:
        if not self._digests_dirty:
            return
        keep = {t: d for t, d in self._digests.items() if Path(t.rsplit("|", 4)[0]).exists()}
        dest = self.work / ".stamps" / "digests.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f"digests.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(keep, indent=0, sort_keys=True))
        tmp.replace(dest)
        self._digests, self._digests_dirty = keep, False

    def fresh(self, output: Path, key: str) -> bool:
        stamp = self.work / ".stamps" / (output.relative_to(self.root).as_posix().replace("/", "__") + ".key")
        return output.exists() and stamp.exists() and stamp.read_text() == key

    def stamp(self, output: Path, key: str) -> None:
        stamp = self.work / ".stamps" / (output.relative_to(self.root).as_posix().replace("/", "__") + ".key")
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(key)

    def log(self, name: str) -> Path:
        p = self.work / "logs" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


def run(cmd: list, log: Path | None = None, **kw) -> subprocess.CompletedProcess:
    """Run a tool, keep its output in the film's log folder, and fail loudly with the tail of it."""
    if Path(str(cmd[0])).name == "ffmpeg":
        cmd = [cmd[0], "-protocol_whitelist", "file,pipe,data", *cmd[1:]]
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if log:
        log.write_text(f"$ {' '.join(map(str, cmd))}\n{res.stdout}\n{res.stderr}")
    if res.returncode:
        tail = (res.stderr or res.stdout)[-1500:]
        raise SystemExit(f"{Path(str(cmd[0])).name} failed ({res.returncode}){f', see {log}' if log else ''}:\n{tail}")
    return res
