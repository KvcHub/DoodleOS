#!/usr/bin/env python3
"""Copies the approvals job and its tools to the apps repo on GitHub (KvcHub/DoodleOS-Apps), file by file.
Run it after changing cloud-admin.py, the SDK's doodlepkg.py or anything in this folder. The token is
~/.config/doodleos-github/apps-admin-token (or …/token); it needs Contents, Workflows and Secrets (read and write) on that repo.
It also gives the job the cloud's approval key (~/.config/doodleos-cloud/robot-key) as the secret CLOUD_ROBOT_KEY,
locked with GitHub's key for the repo (needs PyNaCl: run it with ~/.cache/doodle-admin-venv/bin/python)."""
import base64, json, os, sys, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OS = HERE.parents[2]
REPO = os.environ.get("APPS_REPO", "KvcHub/DoodleOS-Apps")
_own = Path.home() / ".config/doodleos-github/apps-admin-token"      # the token made for this repo, if there is one
TOKEN = Path(os.environ.get("GITHUB_TOKEN_FILE") or (_own if _own.exists() else Path.home() / ".config/doodleos-github/token")).read_text().strip()
FILES = {                                                       # the job last: it needs everything else there
    "README.md": HERE / "README.md",
    "tools/cloud-admin.py": OS / "services/cloud/cloud-admin.py",
    "tools/doodlepkg.py": OS / "sdk/lib/doodlepkg.py",
    **{f"tools/notary-keys/{k.name}": k for k in sorted((OS / "sdk/notary-keys").glob("*.pub"))},
    ".github/workflows/approve.yml": HERE / ".github/workflows/approve.yml",
}

def gh(method, path, body=None):
    r = urllib.request.Request(f"https://api.github.com/repos/{REPO}{path}", None if body is None else json.dumps(body).encode(),
        {"Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json", "User-Agent": "DoodleOS", "X-GitHub-Api-Version": "2022-11-28"}, method=method)
    try:
        with urllib.request.urlopen(r, timeout=60) as f:
            return json.load(f)
    except urllib.error.HTTPError as e:
        if e.code == 404 and method == "GET":
            return None
        sys.exit(f"GitHub said {e.code} for {path}: {e.read()[:200].decode(errors='replace')}")

for name, src in FILES.items():
    data = src.read_bytes()
    have = gh("GET", f"/contents/{name}")
    if have and base64.b64decode(have["content"]) == data:
        print(f"same     {name}"); continue
    gh("PUT", f"/contents/{name}", {"message": f"Update {name}", "content": base64.b64encode(data).decode(), **({"sha": have["sha"]} if have else {})})
    print(f"updated  {name}")

robot = Path.home() / ".config/doodleos-cloud/robot-key"
if robot.exists() and "--no-secret" not in sys.argv:
    from nacl.public import PublicKey, SealedBox
    k = gh("GET", "/actions/secrets/public-key")
    if not k:
        sys.exit("GitHub didn't give the repo's key: the token needs Secrets (read and write).")
    box = SealedBox(PublicKey(base64.b64decode(k["key"]))).encrypt(robot.read_text().strip().encode())
    gh("PUT", "/actions/secrets/CLOUD_ROBOT_KEY", {"encrypted_value": base64.b64encode(box).decode(), "key_id": k["key_id"]})
    print("saved    secret CLOUD_ROBOT_KEY")
