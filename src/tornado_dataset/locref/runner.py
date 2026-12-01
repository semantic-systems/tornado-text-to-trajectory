"""Start an NER member the way the configuration says (step 2b).

The pipeline never imports a member's library. It writes the articles to a
file, starts the member (in a container, in this environment, or by any
command), and reads the spans back — so members with incompatible
dependencies (GazPNE2 needs Python 3.7 and Java) coexist with the rest.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from .settings import ConfigError, Settings


def command_for(settings: Settings, member: str, input_path: Path, output_path: Path,
                gpu: bool = True) -> list[str]:
    cfg = settings.get(f"members.{member}")
    if cfg is None:
        raise ConfigError(f"member {member!r} is not configured")
    labels = list(cfg["labels"])
    runner = cfg["runner"]
    if runner == "command":
        template = settings.require(f"members.{member}.command")
        return shlex.split(template.format(input=input_path, output=output_path,
                                           labels=" ".join(labels)))
    member_args = ["--member", member, "--adapter", cfg["adapter"], "--labels", *labels]
    if cfg.get("model"):
        member_args += ["--model", cfg["model"]]
    if cfg.get("max_errors"):
        member_args += ["--max-errors", str(int(cfg["max_errors"]))]
    if runner == "local":
        return [sys.executable, "-m", "tornado_dataset.locref.members.cli", *member_args,
                "--", str(input_path), str(output_path)]
    if runner == "docker":
        # Member images carry their models (downloaded at build time), so the
        # image digest pins code and weights together; nothing is fetched at run time.
        in_dir, out_dir = input_path.resolve().parent, output_path.resolve().parent
        cmd = ["docker", "run", "--rm", "--network", "none"]
        if gpu:
            cmd += ["--gpus", "all"]
        cmd += ["-v", f"{in_dir}:/in:ro", "-v", f"{out_dir}:/out", "-e", "HOME=/tmp",
                "--user", f"{os.getuid()}:{os.getgid()}",
                cfg["image"], *member_args,
                "--", f"/in/{input_path.name}", f"/out/{output_path.name}"]  # "--" ends --labels
        return cmd
    raise ConfigError(f"member {member!r}: unknown runner {runner!r}")


def run_member(settings: Settings, member: str, input_path: Path, output_path: Path,
               gpu: bool = True, dry_run: bool = False) -> dict[str, Any] | None:
    gpu = gpu and bool(settings.get(f"members.{member}.gpu", True))   # a member may opt out (config)
    cmd = command_for(settings, member, input_path, output_path, gpu)
    print("$", " ".join(shlex.quote(c) for c in cmd), flush=True)
    if dry_run:
        return None
    subprocess.run(cmd, check=True)
    meta_path = Path(str(output_path) + ".meta.json")
    return json.loads(meta_path.read_text()) if meta_path.exists() else None


def read_spans(path: Path) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rec = json.loads(line)
                out[rec["doc_id"]] = rec["spans"]
    return out
