"""Build Showrig kit title templates with EffectCraft, posters, previews and a catalog.

Additive: writes only under ``showrig/kit/out``. Does not change the default
``effectcraft-cli`` on PATH; pass ``--cli`` or set ``EFFECTCRAFT_CLI``.

Family ``chrome80s`` is built end to end for roles title/end/lower across
16:9 / 9:16 / 1:1. Heavy renders should run on legion; ``--render`` controls output.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
FAMILIES = KIT / "families"
OUT = KIT / "out"
DEFAULT_0251 = (
    Path.home() / ".local/opt/craft/effectcraft/0.25.1/usr/bin/effectcraft-cli"
)

FORMATS: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
}


def find_cli(explicit: str | None) -> str:
    """Locate an EffectCraft CLI: explicit, env, 0.25.1, then PATH."""
    candidates = [
        explicit,
        os.environ.get("EFFECTCRAFT_CLI"),
        str(DEFAULT_0251),
        shutil.which("effectcraft-cli"),
    ]
    for cand in candidates:
        if not cand:
            continue
        found = (
            shutil.which(cand)
            if os.sep not in cand
            else (cand if Path(cand).is_file() else None)
        )
        if found:
            return found
    raise SystemExit("EffectCraft CLI not found; pass --cli or set EFFECTCRAFT_CLI")


def run(
    cli: str, args: list[str], log: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the CLI, capture output, fail loudly. Logs to ``log`` when given."""
    proc = subprocess.run([cli, *args], capture_output=True, text=True)
    if log is not None:
        log.write_text((proc.stdout or "") + "\n" + (proc.stderr or ""))
    if proc.returncode != 0:
        sys.stderr.write((proc.stdout or "") + (proc.stderr or ""))
        raise SystemExit(
            f"effectcraft-cli failed ({proc.returncode}): {' '.join(args)}"
        )
    return proc


def cli_version(cli: str) -> str:
    """Best-effort version string from `info`."""
    try:
        out = run(cli, ["info", "--json"], None).stdout
        data = json.loads(out)
        return str(data.get("version") or data.get("engineVersion") or "unknown")
    except (json.JSONDecodeError, SystemExit, KeyError):
        return "unknown"


def build_one(
    cli: str, family: str, meta: dict, role: str, fmt: str, render: bool, out_dir: Path
) -> dict:
    """Build one (family, role, format) template + renders; return a catalog row."""
    width, height = FORMATS[fmt]
    label = f"{family}-{role}-{fmt.replace(':', 'x')}"
    work = out_dir / label
    work.mkdir(parents=True, exist_ok=True)
    project = work / f"{label}.ecproj"
    template = work / f"{label}.ectemplate"
    lib = (KIT / "lib.jsx").read_text()
    source = (FAMILIES / f"{family}.jsx").read_text()
    cfg = {
        "width": width,
        "height": height,
        "fps": 30,
        "secs": float(meta.get("timing", {}).get("secs", 4)),
        "role": role,
        "compName": label,
        "text": meta.get("sample_values", {}).get("Text", "HILL VALLEY"),
        "tagline": meta.get("sample_values", {}).get("Tagline", ""),
        "font": meta.get("font"),
        "accent": None,
    }
    sample = meta.get("sample_values", {}).get("Accent")
    if isinstance(sample, str) and sample.startswith("#") and len(sample) == 7:
        cfg["accent"] = [
            int(sample[1:3], 16) / 255,
            int(sample[3:5], 16) / 255,
            int(sample[5:7], 16) / 255,
        ]
    jsx = work / f"{label}.jsx"
    jsx.write_text("var KIT = " + json.dumps(cfg) + ";\n" + lib + "\n" + source)

    project.unlink(missing_ok=True)
    run(
        cli,
        ["--empty", "--save-as", str(project), "script", str(jsx)],
        work / "build.log",
    )
    run(
        cli,
        [
            "--project",
            str(project),
            "exec",
            "essential.setPrimary",
            json.dumps({"comp": label}),
            "--save",
        ],
        work / "primary.log",
    )
    run(
        cli,
        [
            "--project",
            str(project),
            "exec",
            "essential.addGroup",
            json.dumps({"comp": label, "name": "Chrome 80s"}),
            "--save",
        ],
        work / "group.log",
    )
    run(
        cli,
        [
            "--project",
            str(project),
            "exec",
            "essential.addProperty",
            json.dumps(
                {
                    "comp": label,
                    "layer": "Title",
                    "path": "text/sourceText",
                    "name": "Text",
                }
            ),
            "--save",
        ],
        work / "prop.log",
    )
    run(
        cli,
        [
            "--project",
            str(project),
            "exec",
            "essential.exportTemplate",
            json.dumps({"comp": label, "path": str(template), "name": label}),
            "--save",
        ],
        work / "export.log",
    )

    poster = work / "poster.png"
    preview = work / "preview.mp4"
    if render:
        run(
            cli,
            [
                "--project",
                str(project),
                "render-frame",
                "--comp",
                label,
                "--time",
                "1.5",
                "--out",
                str(poster),
            ],
            work / "poster.log",
        )
        run(
            cli,
            [
                "--project",
                str(project),
                "render",
                "--comp",
                label,
                "--out",
                str(preview),
                "--format",
                "h264",
                "--audio",
                "off",
            ],
            work / "preview.log",
        )

    info = work / "templateInfo.json"
    try:
        info.write_text(
            run(
                cli,
                ["exec", "essential.templateInfo", json.dumps({"path": str(template)})],
                None,
            ).stdout
        )
    except SystemExit:
        info.write_text("{}")

    return {
        "id": label,
        "family": family,
        "role": role,
        "format": fmt,
        "width": width,
        "height": height,
        "template": str(template.relative_to(out_dir)),
        "project": str(project.relative_to(out_dir)),
        "poster": str(poster.relative_to(out_dir)) if render else None,
        "preview": str(preview.relative_to(out_dir)) if render else None,
        "info": str(info.relative_to(out_dir)),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    ap = argparse.ArgumentParser(
        description="Build Showrig kit templates with EffectCraft."
    )
    ap.add_argument("--family", default="chrome80s")
    ap.add_argument(
        "--cli",
        default=None,
        help="EffectCraft CLI path (else EFFECTCRAFT_CLI, else 0.25.1, else PATH)",
    )
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--roles", default="title,end,lower")
    ap.add_argument("--formats", default="16:9,9:16,1:1")
    ap.add_argument(
        "--no-render",
        action="store_true",
        help="export templates only; skip poster/preview rendering",
    )
    args = ap.parse_args(argv)

    cli = find_cli(args.cli)
    meta = json.loads((FAMILIES / f"{args.family}.json").read_text())
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    roles = [r for r in args.roles.split(",") if r]
    formats = [f for f in args.formats.split(",") if f in FORMATS]

    rows = [
        build_one(cli, args.family, meta, role, fmt, not args.no_render, out_dir)
        for role in roles
        for fmt in formats
    ]

    catalog = {
        "kit": "showrig",
        "family": args.family,
        "effectcraft_cli": cli,
        "effectcraft_version": cli_version(cli),
        "meta": meta,
        "templates": rows,
    }
    (out_dir / "catalog.json").write_text(json.dumps(catalog, indent=2))
    print(
        "built %d template(s) -> %s; catalog.json; EffectCraft %s"
        % (len(rows), out_dir, catalog["effectcraft_version"])
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
