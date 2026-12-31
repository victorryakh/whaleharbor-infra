"""Inventory literal Compose declarations without loading env files or running Compose."""
import hashlib
import os
import re
import subprocess
from pathlib import Path

import yaml


def tracked():
    names = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    return {name: yaml.safe_load(Path(name).read_text()) or {}
            for name in names if name.endswith((".compose.yml", "/compose.yml"))}


def normalize(image):
    # A tag is optional metadata. The registry lookup must use the digest.
    match = re.fullmatch(r"([\w./:-]+)@(sha256:[a-f0-9]{64})", image or "")
    if not match:
        return None
    name, digest = match.groups()
    name = re.sub(r":[^/:]+$", "", name)
    first, sep, rest = name.partition("/")
    if not sep or ("." not in first and ":" not in first and first != "localhost"):
        name = "docker.io/" + name
    if name.startswith("docker.io/") and name.count("/") == 1:
        name = name.replace("docker.io/", "docker.io/library/")
    return f"{name}@{digest}"


def discover(files, hosts):
    images, skipped, visited = {}, [], set()

    def visit(path, host, tenant, parents):
        if path in parents or path not in files:
            raise ValueError(f"Missing or cyclic Compose include: {path}")
        visited.add(path)
        doc = files[path]
        for entry in doc.get("include", []):
            paths = entry if isinstance(entry, str) else entry["path"]
            for child in [paths] if isinstance(paths, str) else paths:
                visit(os.path.normpath(Path(path).parent / child), host, tenant, parents | {path})
        for service, spec in doc.get("services", {}).items():
            ref = dict(file=path, host=host, tenant=tenant, service=service,
                       profiles=spec.get("profiles", []), image=spec.get("image"))
            platform = spec.get("platform", hosts.get(host))
            image = normalize(ref["image"])
            if "build" in spec:
                skipped.append(dict(ref, status="local_build"))
            elif not image or not re.fullmatch(r"linux/[a-z0-9_]+(?:/v\d+)?", platform or ""):
                skipped.append(dict(ref, status="unresolved"))
            else:
                key = hashlib.sha256(f"{image} {platform}".encode()).hexdigest()
                item = images.setdefault(key, dict(id=key, image=image, platform=platform,
                                                   references=[], status="pending"))
                if ref not in item["references"]:
                    item["references"].append(ref)

    for path in sorted(files):
        parts = Path(path).parts
        if len(parts) == 3 and parts[-1] == "compose.yml":
            visit(path, *parts[:2], set())
    for path in sorted(files.keys() - visited):
        for service, spec in files[path].get("services", {}).items():
            skipped.append(dict(file=path, service=service, image=spec.get("image"),
                                status="unattached"))
    return list(images.values()), skipped


def inventory():
    config = Path(__file__).with_name("platforms.yml")
    return discover(tracked(), yaml.safe_load(config.read_text())["hosts"])


if __name__ == "__main__":
    import json
    images, skipped = inventory()
    print(json.dumps(dict(images=images, skipped=skipped), indent=2))
