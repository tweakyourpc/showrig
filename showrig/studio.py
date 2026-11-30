"""Data-driven wizard templates, validation, and content-based timing."""
from __future__ import annotations

import copy
import math
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlparse

from .board import normalize
from .project import probe

TEMPLATES = [
    {"id": "demo", "name": "Product demo", "description": "Show how it works, one useful feature at a time.",
     "prompts": ["Introduce your product", "Show the main feature", "Give people a next step"]},
    {"id": "showreel", "name": "Showcase", "description": "Give your work a considered, memorable introduction.",
     "prompts": ["Introduce your work", "Highlight a project", "Finish with your name or website"]},
    {"id": "trailer", "name": "Announcement", "description": "Make one clear announcement and invite people in.",
     "prompts": ["What is new?", "Why does it matter?", "When, where, or what next?"]},
    {"id": "explainer", "name": "Quick explainer", "description": "Turn a small idea into a clear visual story.",
     "prompts": ["Introduce the idea", "Explain the key point", "Leave one useful takeaway"]},
    {"id": "tutorial", "name": "Step-by-step tutorial", "category": "Teach", "icon": "01",
     "description": "A clear introduction, three steps, and a useful recap.",
     "prompts": ["What will people learn?", "Show the first step", "Walk through the next step", "Show the result", "Recap and next steps"]},
    {"id": "comparison", "name": "Before & after", "category": "Show", "icon": "↔",
     "description": "Set the context, show what changed, and explain the difference.", "look": "cinematic",
     "prompts": ["Set the context", "Show the before", "Reveal the after", "What made the difference?"]},
    {"id": "case-study", "name": "Project case study", "category": "Show", "icon": "↗",
     "description": "Tell the story of a challenge, your process, and the outcome.",
     "prompts": ["Introduce the project", "Explain the challenge", "Show your approach", "Present the outcome", "What comes next?"]},
    {"id": "event", "name": "Event invitation", "category": "Announce", "icon": "◎",
     "description": "Introduce the occasion and make the essential details easy to find.", "look": "ember",
     "prompts": ["Introduce the event", "Why should people come?", "Share the date and location", "How can people join?"]},
    {"id": "recap", "name": "Event recap", "category": "Show", "icon": "▦",
     "description": "Collect the moments, highlights, and people worth remembering.", "look": "cinematic",
     "prompts": ["Set the scene", "Share a highlight", "Show another moment", "Recognize the people", "Close with a takeaway"]},
    {"id": "social", "name": "Social short", "category": "Announce", "icon": "▯", "format": "vertical",
     "description": "A portrait film with a hook, one point, and a clear next step.", "look": "indigo",
     "prompts": ["Open with a hook", "Make one clear point", "Give a next step"]},
    {"id": "photo-story", "name": "Photo story", "category": "Personal", "icon": "▧",
     "description": "Give a collection of pictures a beginning, middle, and ending.", "look": "forest",
     "prompts": ["Introduce the collection", "Start the story", "Bring out a detail", "Share a favorite moment", "Leave a closing thought"]},
    {"id": "testimonial", "name": "Interview highlight", "category": "Personal", "icon": "“",
     "description": "Frame a recorded voice, give it context, and end with a takeaway.",
     "prompts": ["Introduce the person or subject", "Share the key insight", "Leave a takeaway"]},
    {"id": "lesson", "name": "Mini lesson", "category": "Teach", "icon": "+",
     "description": "One question, an explanation, an example, and a summary.",
     "prompts": ["Ask the question", "Explain the idea", "Show an example", "Summarize what to remember"]},
    {"id": "portfolio", "name": "Portfolio tour", "category": "Show", "icon": "▤", "look": "indigo",
     "description": "Introduce your work through one strong piece and the thinking behind it.",
     "prompts": ["Introduce yourself and your work", "Show a defining piece", "Explain how you made it", "Invite people to get in touch"]},
    {"id": "process", "name": "Process breakdown", "category": "Show", "icon": "→",
     "description": "Take people behind the scenes, from the problem to the finished result.",
     "prompts": ["Frame the problem", "Show the first move", "Walk through the turning point", "Reveal the result"]},
    {"id": "recipe", "name": "Recipe walkthrough", "category": "Teach", "icon": "◍", "format": "square",
     "look": "forest", "description": "A calm, square-format walkthrough from ingredients to the finished plate.",
     "prompts": ["Introduce the dish", "List what you need", "Walk through the method", "Show the finished plate"]},
    {"id": "faq", "name": "Questions & answers", "category": "Teach", "icon": "?",
     "description": "Answer the questions people actually ask, one clear answer at a time.",
     "prompts": ["Ask the question people are afraid to ask", "Give the short answer", "Explain the detail", "Say what to do next"]},
    {"id": "launch", "name": "Product launch", "category": "Announce", "icon": "✦", "look": "ember",
     "description": "Announce something new and make the reason to care impossible to miss.",
     "prompts": ["Say what is launching", "Show what it does", "Explain why it matters now", "Tell people where to get it"]},
    {"id": "offer", "name": "Offer or sale", "category": "Announce", "icon": "%", "format": "vertical",
     "look": "indigo", "description": "A short portrait film for a limited offer, with the deadline in view.",
     "prompts": ["Say what the offer is", "Show what is included", "Make the deadline clear"]},
    {"id": "travel", "name": "Travel diary", "category": "Personal", "icon": "⌖", "look": "forest",
     "description": "Turn a trip into a small story about a place, a journey, and a moment.",
     "prompts": ["Set the place", "Show the journey", "Share a moment worth remembering", "Close with where you would go next"]},
    {"id": "year", "name": "Year in review", "category": "Personal", "icon": "◷", "look": "cinematic",
     "description": "Gather a year into its turning points, highlights, and the people who helped.",
     "prompts": ["Open the year", "Recall a turning point", "Celebrate a highlight", "Thank the people who helped", "Look ahead"]},
    {"id": "blank", "name": "Start from scratch", "category": "Personal", "icon": "□",
     "description": "One blank scene. Add your own structure as you go.",
     "prompts": ["What is your opening thought?"]},
]
for _template in TEMPLATES:
    _template.setdefault("category", "Teach" if _template["id"] == "explainer" else "Announce" if _template["id"] == "trailer" else "Show")
    _template.setdefault("icon", {"demo": "▶", "showreel": "▦", "trailer": "↗", "explainer": "≡"}.get(_template["id"], "□"))
LOOKS = [
    {"id": "clean", "name": "Clean", "description": "Quiet typography. Soft colour. Room to breathe.",
     "accent": "#46d9b0", "background": "#111c26", "titles": "rise", "transitions": "simple", "pushIn": 3},
    {"id": "cinematic", "name": "Cinematic", "description": "Deep midnight, warm highlights, deliberate movement.",
     "accent": "#e9b779", "background": "#14101d", "titles": "rise", "transitions": "cinematic", "pushIn": 5},
    {"id": "terminal", "name": "Terminal", "description": "Monospace lettering with a precise type-on rhythm.",
     "accent": "#a5e88c", "background": "#0b1714", "titles": "typewriter", "transitions": "cuts", "pushIn": 0},
    {"id": "indigo", "name": "Indigo", "description": "Violet light and crisp typography for a confident introduction.",
     "accent": "#b9acff", "background": "#19192e", "titles": "rise", "transitions": "simple", "pushIn": 3},
    {"id": "ember", "name": "Ember", "description": "Warm coral against charcoal. Lively, with a little restraint.",
     "accent": "#ffa77f", "background": "#291d21", "titles": "rise", "transitions": "cinematic", "pushIn": 4},
    {"id": "forest", "name": "Forest", "description": "Sage and deep evergreen for photographs and quieter stories.",
     "accent": "#c5d7a3", "background": "#172820", "titles": "rise", "transitions": "simple", "pushIn": 2},
]
# How the footage is staged. "screens" is the original 3D arc; "fullbleed" needs no Blender at all.
# A board with stage "auto" (or no stage, as every older board has) behaves exactly as it always did:
# style.showcase3d decides between the arc and edge-to-edge footage.
STAGES = [
    {"id": "screens", "name": "Floating screens", "needsBlender": True, "sample": "00-screens.mp4",
     "description": "The original stage: footage on screens hanging in an arc, with a glowing rim."},
    {"id": "fullbleed", "name": "Edge to edge", "needsBlender": False, "sample": "01-fullbleed.mp4",
     "description": "No stage at all. The footage fills the frame and drifts slowly."},
    {"id": "desk", "name": "On the desk", "needsBlender": True, "sample": "02-desk.mp4",
     "description": "A screen lying back under a warm lamp: matte bezel, shallow focus, a real room."},
    {"id": "paper", "name": "Printed", "needsBlender": True, "sample": "03-paper.mp4",
     "description": "The capture as a sheet on a pale desk, in daylight. No glow, no spill."},
    {"id": "orbit", "name": "In the room", "needsBlender": True, "sample": "05-orbit.mp4",
     "description": "A long lens circling one matte screen in low light. Quiet and deliberate."},
]
STAGE_IDS = tuple(stage["id"] for stage in STAGES)
BLENDER_STAGES = tuple(stage["id"] for stage in STAGES if stage["needsBlender"])


def new_board(title: str, template: str, templates: list | None = None) -> dict:
    """Create a usable blank storyboard without inventing the user's content."""
    templates = templates or TEMPLATES
    if template not in {x["id"] for x in templates}:
        raise ValueError("Choose a supported template.")
    chosen = next(item for item in templates if item["id"] == template)
    look = next(item for item in LOOKS if item["id"] == chosen.get("look", "clean"))
    dimensions = (1080, 1920) if chosen.get("format") == "vertical" else (1920, 1080)
    if chosen.get("format") == "square":
        dimensions = (1080, 1080)
    count = len(chosen["prompts"])
    return normalize({
        "title": title.strip() or "Untitled film", "kind": template,
        "format": {"width": dimensions[0], "height": dimensions[1], "fps": 30},
        "style": {**{k: look[k] for k in ("accent", "background", "titles", "transitions", "pushIn")},
                  "design": look["id"], "showcase3d": False},
        "timing": "content", "voice": {"source": "none"},
        "music": {"source": "procedural", "mood": "calm", "volumeDb": -12},
        "scenes": [{"id": "intro" if i == 0 else "outro" if i == count - 1 else "point" if i == 1 else f"point-{i}",
                    "kind": "intro" if i == 0 else "outro" if i == count - 1 else "card",
                    "title": title.strip() if i == 0 else "", "tagline": "", "lines": [],
                    "guidance": chosen["prompts"][i]}
                   for i in range(count)],
    })


def reading_seconds(scene: dict) -> float:
    """Allow a quiet beat plus comfortable reading time for visible text."""
    text = " ".join(str(scene.get(k, "")) for k in ("title", "tagline", "subtitle"))
    return max(3.0, len(text.split()) / 2.8 + 1.4)


def scene_seconds(scene: dict, voice_seconds: float = 0) -> float:
    """Explicit timing can add room but never truncate speech or readable text."""
    return round(max(reading_seconds(scene), voice_seconds + 1.5, scene.get("duration") or 0), 3)


def estimate(board: dict, root: Path | None = None) -> dict:
    """Estimate the same scene boundaries used by the content timing planner."""
    scenes = []
    for scene in board["scenes"]:
        lengths = [max(1.6, len(line) / 15) for line in scene.get("lines", [])]
        if board["voice"]["source"] == "files" and root:
            for i, path in enumerate(scene.get("voice", [])):
                if i < len(lengths) and path:
                    try:
                        lengths[i] = probe(root / path)["duration"]
                    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                        pass
        speech = sum(lengths) + max(0, len(lengths) - 1) * scene.get("gap", .45)
        duration = scene_seconds(scene, speech)
        if scene["kind"] == "credits":
            c = board["credits"]
            duration = 3.0 + c.get("secondsPerLine", .9) * len(c["lines"]) if c["enabled"] and c["lines"] else 0
        if board["style"]["showcase3d"]:
            duration = max(duration, {"intro": 9.6, "outro": 6.6, "segment": 7.5}.get(scene["kind"], 0))
        scenes.append({"id": scene["id"], "seconds": round(duration, 1)})
    return {"seconds": round(sum(s["seconds"] for s in scenes), 1), "scenes": scenes,
            "approximate": board["voice"]["source"] == "tts" or board.get("timing") != "content"}


def validate(data: dict, root: Path, allowed: list[Path], render: bool = False) -> dict:
    """Validate the browser boundary before paths or values reach external tools."""
    def fail(message: str) -> None:
        raise ValueError(message)

    def text(value, name: str, limit: int = 500) -> None:
        if not isinstance(value, str) or len(value) > limit:
            fail(f"{name} must be text of at most {limit} characters.")

    def number(value, name: str, low: float, high: float) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            fail(f"{name} must be between {low:g} and {high:g}.")

    def choice(value, name: str, values) -> None:
        if value not in values:
            fail(f"Choose a supported {name}.")

    if not isinstance(data, dict):
        fail("A storyboard must be an object.")
    for key in ("style", "voice", "music", "captions", "credits"):
        if key in data and not isinstance(data[key], dict):
            fail(f"{key} must be an object.")
    if not isinstance(data.get("scenes"), list) or not 1 <= len(data["scenes"]) <= 40:
        fail("Use between 1 and 40 scenes.")
    for scene in data["scenes"]:
        if not isinstance(scene, dict):
            fail("Each scene must be an object.")
        for key in ("title", "tagline", "subtitle", "note", "guidance"):
            text(scene.get(key, ""), key, 160 if key == "title" else 600)
        if "id" in scene and (not isinstance(scene["id"], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", scene["id"])):
            fail("Scene IDs must contain only letters, numbers, underscores, or hyphens.")
        if not isinstance(scene.get("lines", []), list) or len(scene.get("lines", [])) > 30:
            fail("Use at most 30 narration lines per scene.")
        for line in scene.get("lines", []):
            text(line, "Narration", 2000)
            if not line.strip():
                fail("Remove empty narration lines.")
        if scene.get("duration") is not None:
            number(scene["duration"], "Scene duration", 1, 180)
        if not isinstance(scene.get("shots", []), list) or len(scene.get("shots", [])) > 20:
            fail("Use at most 20 shots per scene.")
        for shot in scene.get("shots", []):
            if not isinstance(shot, dict):
                fail("Each shot must be an object.")
            number(shot.get("in", 0), "Clip start", 0, 86400)
            number(shot.get("weight", 1), "Shot weight", .01, 100)
            if shot.get("capture"):
                cap = shot["capture"]
                if not isinstance(cap, dict):
                    fail("Capture must be an object.")
                text(cap.get("url"), "Capture path", 4096)
                if urlparse(cap["url"]).scheme not in ("", "file"):
                    fail("Offline captures must use a local HTML file. Upload a recording for an online page.")
                number(cap.get("scale", 1), "Capture scale", .5, 3)
                if not isinstance(cap.get("actions", []), list) or len(cap.get("actions", [])) > 100:
                    fail("Use at most 100 capture actions.")
                for action in cap.get("actions", []):
                    text(action, "Capture action", 1000)
                    if action.strip().split(" ")[0] not in ("wait", "scroll", "type", "click", "press"):
                        fail("Offline captures support wait, scroll, type, click, and press.")
        if not isinstance(scene.get("voice", []), list):
            fail("Voice recordings must be a list.")
    try:
        board = normalize(copy.deepcopy(data), draft=True)
    except (SystemExit, KeyError, TypeError, AttributeError) as exc:
        fail(str(exc))
    text(board["title"], "Film title", 120)
    choice(board.get("showrig"), "storyboard version", (1,))
    if not isinstance(board.get("kind"), str) or not re.fullmatch(r"pack\.[a-z][a-z0-9-]{1,47}\.[a-z][a-z0-9-]{1,47}", board["kind"]):
        choice(board.get("kind"), "film type", tuple(t["id"] for t in TEMPLATES))
    if not board["title"].strip():
        fail("Give the film a title.")
    choice(board["voice"]["source"], "voice source", ("none", "tts", "files"))
    choice(board["music"]["source"], "music source", ("none", "procedural", "file"))
    choice(board["music"]["mood"], "music mood", ("calm", "bright", "drive"))
    choice(board["captions"]["mode"], "caption mode", ("none", "burn", "srt"))
    choice(board["style"]["titles"], "title style", ("rise", "typewriter", "none"))
    choice(board["style"]["transitions"], "transition", ("simple", "cinematic", "cuts"))
    design = board["style"].get("design", "clean")
    if not isinstance(design, str) or not re.fullmatch(r"pack\.[a-z][a-z0-9-]{1,47}\.[a-z][a-z0-9-]{1,47}", design):
        choice(design, "design", tuple(x["id"] for x in LOOKS))
    choice(board["style"].get("stage", "auto"), "stage", STAGE_IDS + ("auto",))
    choice(board["voice"].get("voice"), "voice", ("af_heart", "af_bella", "am_michael", "bf_emma", "bm_george"))
    number(board["voice"]["speed"], "Speech speed", .5, 2)
    if not isinstance(board["voice"].get("say"), dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in board["voice"]["say"].items()):
        fail("Pronunciation replacements must map words to spoken text.")
    credits = board["credits"]
    if not isinstance(credits.get("enabled"), bool) or not isinstance(credits.get("lines"), list):
        fail("Credits need an enabled flag and a list of role/name pairs.")
    if len(credits["lines"]) > 100:
        fail("Use at most 100 credit lines.")
    for line in credits["lines"]:
        if not isinstance(line, list) or len(line) not in (1, 2) or any(not isinstance(v, str) or len(v) > 160 for v in line):
            fail("Each credit must be a short heading, or a role and a name.")
    for scene in board["scenes"]:
        if "hero" in scene:
            number(scene["hero"], "Featured shot", 0, max(0, len(scene.get("shots", [])) - 1))
            if not isinstance(scene["hero"], int):
                fail("The featured shot must be an integer.")
    number(board["style"]["pushIn"], "Camera movement", 0, 15)
    number(board["music"]["volumeDb"], "Music volume", -60, 0)
    if not isinstance(board["style"]["showcase3d"], bool):
        fail("3D showcase must be on or off.")
    for color in [board["style"]["accent"], board["style"]["background"]] + [s["color"] for s in board["scenes"] if "color" in s]:
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            fail("Use six-digit hex colours.")
    fmt = board["format"]
    if not isinstance(fmt, dict):
        fail("Choose a picture format.")
    for key in ("width", "height"):
        number(fmt.get(key), key, 240, 3840)
        if not isinstance(fmt[key], int) or fmt[key] % 2:
            fail("Picture dimensions must be even integers.")
    choice(fmt.get("fps"), "frame rate", (24, 25, 30, 50, 60))
    if board["style"]["showcase3d"] and fmt["width"] <= fmt["height"]:
        fail("Use landscape format for the 3D showcase.")
    for _, value in media_references(board):
        text(value, "Media path", 4096)
        path = resolve_media(root, value)
        if not any(path.is_relative_to(base.resolve()) for base in allowed):
            fail(f"Media is outside this studio: {Path(value).name}. Upload a replacement.")
    if render:
        issues = readiness_issues(board, root, allowed)
        if issues:
            fail(issues[0]["message"])
    return board


def readiness_issues(board: dict, root: Path, allowed: list[Path]) -> list[dict]:
    """Locate all content and file blockers using stable scene IDs for recovery."""
    issues = []

    def issue(code: str, message: str, field: str, scene_id: str | None = None) -> None:
        issues.append({"code": code, "message": message, "field": field,
                       "sceneId": scene_id, "panel": "scene" if scene_id else "settings"})

    def check_file(value: str, field: str, scene_id: str | None = None) -> None:
        if not value:
            return
        try:
            path = resolve_media(root, value)
            exists = path.is_file() and any(path.is_relative_to(base.resolve()) for base in allowed)
        except (ValueError, OSError):
            exists = False
        if not exists:
            issue("missing-media", f"Missing media: {Path(value).name}. Upload a replacement.", field, scene_id)

    for index, scene in enumerate(board["scenes"]):
        sid = scene["id"]
        if not (scene.get("title", "").strip() or scene.get("tagline", "").strip() or scene.get("shots") or scene.get("image")):
            issue("empty-scene", f"Scene {index + 1} is empty. Add text or media, or remove it.", "scene.title", sid)
        for shot_index, shot in enumerate(scene.get("shots", [])):
            check_file(shot.get("file") or shot.get("capture", {}).get("url", ""), f"scene.media.{shot_index}", sid)
        check_file((scene.get("image") or {}).get("file", ""), "scene.image", sid)
        if board["voice"]["source"] == "files":
            for line_index, _ in enumerate(scene["lines"]):
                recordings = scene.get("voice", [])
                if line_index >= len(recordings) or not recordings[line_index]:
                    issue("missing-recording", f"Scene {index + 1}, narration line {line_index + 1}: attach a recording or choose Text only.", f"scene.recording.{line_index}", sid)
            if len(scene.get("voice", [])) > len(scene["lines"]):
                issue("extra-recording", f"Scene {index + 1}: remove unused recordings or add their narration lines.", "scene.recording", sid)
        for line_index, recording in enumerate(scene.get("voice", [])):
            check_file(recording, f"scene.recording.{line_index}", sid)
    if board["music"]["source"] == "file" and not board["music"].get("file"):
        issue("missing-music", "Upload your music track or choose another music option.", "music.file")
    check_file(board["music"].get("file", ""), "music.file")
    return issues


def resolve_media(root: Path, value: str) -> Path:
    """Resolve legacy file URLs and project-relative media consistently."""
    parsed = urlparse(value)
    if parsed.scheme and parsed.scheme != "file":
        raise ValueError("Media must be a local file.")
    path = Path(unquote(parsed.path) if parsed.scheme == "file" else value).expanduser()
    return (path if path.is_absolute() else root / path).resolve()


def media_references(board: dict):
    """Yield mutable owners and keys for all external media references."""
    for scene in board["scenes"]:
        if (scene.get("image") or {}).get("file"):
            yield (scene["image"], "file"), scene["image"]["file"]
        for shot in scene.get("shots", []):
            if shot.get("file"):
                yield (shot, "file"), shot["file"]
            if shot.get("capture"):
                yield (shot["capture"], "url"), shot["capture"]["url"]
        for i, value in enumerate(scene.get("voice", [])):
            if value:
                yield (scene["voice"], i), value
    if board["music"].get("file"):
        yield (board["music"], "file"), board["music"]["file"]
