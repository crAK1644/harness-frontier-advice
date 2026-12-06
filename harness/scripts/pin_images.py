"""Pin each task Dockerfile's base image to the digest its tag points at now (11-05 freeze), so a re-pushed tag cannot
change a task's environment mid-study. Registry reads only (Docker Hub token + manifest HEAD); nothing is pulled.

    harness/.venv/bin/python harness/scripts/pin_images.py <Dockerfile> ... > harness/image-digests.tsv

Prints `dockerfile<TAB>tag<TAB>digest` per FROM line. Every tag is resolved before anything is written; if one fails,
nothing is rewritten. Lines already pinned (`@sha256:`) are left alone. FROM lines become `FROM <tag>@<digest>`.
"""

import re
import sys
from pathlib import Path

import requests

ACCEPT = ", ".join(["application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
                    "application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json"])
FROM = re.compile(r"^(\s*FROM\s+(?:--\S+\s+)*)(\S+)(.*)$", re.IGNORECASE)


def digest(ref: str) -> str:
    """The digest Docker Hub serves for `ref` now: the multi-arch index if there is one, else the manifest."""
    name, tag = ref.rsplit(":", 1)
    repo = name.removeprefix("docker.io/")
    repo = repo if "/" in repo else f"library/{repo}"
    token = requests.get("https://auth.docker.io/token", timeout=60,
                         params={"service": "registry.docker.io", "scope": f"repository:{repo}:pull"}).json()["token"]
    r = requests.head(f"https://registry-1.docker.io/v2/{repo}/manifests/{tag}", timeout=60,
                      headers={"Authorization": f"Bearer {token}", "Accept": ACCEPT})
    r.raise_for_status()
    return r.headers["Docker-Content-Digest"]


def main(paths: list[str]) -> None:
    pins, failed = {}, []
    for p in map(Path, paths):
        for line in p.read_text().splitlines():
            if (m := FROM.match(line)) and "@sha256:" not in m[2]:
                try:
                    pins[(p, m[2])] = digest(m[2])
                except (requests.RequestException, KeyError, ValueError) as e:
                    failed.append(f"{p}: {m[2]}: {str(e)[:200]}")
    if failed:
        raise SystemExit("not pinned, nothing rewritten:\n" + "\n".join(failed))
    for (p, ref), d in pins.items():
        p.write_text("\n".join(FROM.sub(lambda m: f"{m[1]}{m[2]}@{d}{m[3]}" if m[2] == ref else m[0], line)
                               for line in p.read_text().splitlines()) + "\n")
        print(f"{p}\t{ref}\t{d}")


if __name__ == "__main__":
    main(sys.argv[1:])
