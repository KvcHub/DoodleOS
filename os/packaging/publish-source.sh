#!/bin/sh
# Puts DoodleOS's source code online for anybody to read, in the public Hugging Face repository named in release.conf
# (SOURCE_REPO). Each run is one commit there. Run it after changing something people should be able to check.
#
#   packaging/publish-source.sh            check it and upload it
#   packaging/publish-source.sh --local D  only put what would be uploaded in the folder D
#
# Left out: the Doodle Signature notary's server (services/notary and its deployment test; it stays private), key
# backups, and what tools leave behind. It stops if anything looks like a secret or like somebody's own computer.
# Needs: hf auth login, as the repository's owner.
set -eu
OS=$(cd "$(dirname "$0")/.." && pwd)
. "${DOODLE_RELEASE_CONF:-$OS/packaging/release.conf}"
die() { echo "publish-source: $*" >&2; exit 1; }
LOCAL=
case ${1:-} in
  '') ;;
  --local) LOCAL=${2:?folder} ;;
  -h|--help) sed -n '2,/^set -eu/{/^#/s/^# \{0,1\}//p;}' "$0"; exit 0 ;;
  *) die "unknown option: $1 (nothing was published; see --help)" ;;
esac
[ -n "${SOURCE_REPO:-}" ] || die "set SOURCE_REPO in packaging/release.conf first."

W=$(mktemp -d); trap 'rm -rf "$W"' EXIT INT TERM
mkdir "$W/src" "$W/src/os"
COPYFILE_DISABLE=1 tar -C "$OS" --no-xattrs --exclude .wrangler --exclude .dev.vars --exclude __pycache__ --exclude .DS_Store --exclude '*.backup' \
  --exclude '*.iso' --exclude target --exclude node_modules --exclude out --exclude ./switch/dist --exclude ./try \
  --exclude ./services/notary --exclude ./tests/test_notary_deploy.py --exclude ./github -cf - . | tar -C "$W/src/os" -xf -

# nothing private may slip through: keys, tokens, home folders, e-mail addresses
[ ! -e "$W/src/os/services/notary" ] && [ ! -e "$W/src/os/tests/test_notary_deploy.py" ] || die "the notary's code is still in there"
odd=$(find "$W/src" \( -type l -o -name '.env*' -o -name '*.pem' -o -name '*.key' -o -name '*.p12' -o -name '*.backup' -o -name 'id_*' \) )
[ -z "$odd" ] || die "these don't belong in public: $odd"
if grep -rnIE -e '-----BEGIN [A-Z ]*PRIVATE KEY[A-Z ]*-----$' -e '(hf_|rnd_|gh[pousr]_|github_pat_)[A-Za-z0-9]{16}' -e 'AKIA[0-9A-Z]{16}' \
     -e '/(Users|home)/[a-z]*'"$(id -un)" -e '"account_id": *"' "$W/src" >&2; then die "that looks private, so nothing was published"; fi
if grep -rnIoE '[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.(com|net|org|me|io|dev)\b' "$W/src" | grep -v '@example\.\|git@github\.com\|noreply@anthropic\.com' >&2; then
  die "those look like e-mail addresses, so nothing was published"; fi

cp "$OS/LICENSE" "$W/src/LICENSE"
[ ! -d "$OS/github" ] || cp -R "$OS/github" "$W/src/.github"      # the issue forms (os/github: .github at the top of the repository)
cat > "$W/src/README.md" <<EOF
---
license: other
license_name: doodleos-personal-license-1.0
license_link: LICENSE
tags:
- operating-system
- linux
- debian
- source-code
---

# DoodleOS: the source code

Everything that makes [DoodleOS](${SITE_URL%/}/) different from the Debian 13 it's built on: the desktop, the system
apps, the installer, App Check, the sandbox, Doodle Antivirus, the SDK, the websites and the scripts that build it all.
Read what runs on your computer, and build it yourself.

* **Start here:** [os/README.md](os/README.md) says what's where, how it fits together and how to build it
* **Antivirus:** [os/antivirus](os/antivirus) and [os/rust/avd](os/rust/avd)
* **What opens, and in which sandbox:** [os/rust/open](os/rust/open)
* **The only program that changes the system as administrator:** [os/rust/admin](os/rust/admin)
* **The AI's sandbox:** [os/rust/runner](os/rust/runner)
* **The SDK:** [os/sdk](os/sdk) · [guide](os/docs/SDK.md) · [developer site](${DEV_SITE_URL%/}/)
* **Downloads:** [the ISOs and their checksums](${DOWNLOADS_PAGE%/})

**What isn't here:** the server that gives apps a Doodle Signature, and secret keys. DoodleOS works without that
server, doesn't contact it when you open an app, and scans every app itself when it's installed. What the server signs is
checked by code you can read: [os/sdk/lib/doodlepkg.py](os/sdk/lib/doodlepkg.py).

## License

The [DoodleOS Personal License](LICENSE), in short:

* **Yes:** use it, read it, change it and share it, for free, for personal use
* **No:** anything commercial, unless we agreed to it in writing
* **Not included:** the DoodleOS name, logo, icons, wallpapers and other artwork. If you share your own version, take them
  out and give it a name of its own
* **Apps you make with the SDK are yours**, and you may sell them

That means this is source you can read and build, not "open source" in the official sense, which would allow commercial use.
Some parts have their own license: \`os/antivirus\` is GPL-2.0-or-later because it works with ClamAV, the fonts are under the
SIL Open Font License, and the files in \`os/session/protocols\` say theirs inside.
EOF

echo "$(find "$W/src" -type f | wc -l | tr -d ' ') files, $(du -sh "$W/src" | cut -f1 | tr -d ' ')"
if [ -n "$LOCAL" ]; then mkdir -p "$LOCAL"; cp -R "$W/src/." "$LOCAL/"; echo "The source to publish is in $LOCAL (not uploaded)."; exit 0; fi
hf auth whoami >/dev/null 2>&1 || die "not logged in to Hugging Face: hf auth login"
hf repo create "$SOURCE_REPO" --repo-type model --exist-ok >/dev/null
hf upload "$SOURCE_REPO" "$W/src" . --repo-type model --delete '*' --commit-message "${MESSAGE:-DoodleOS source, $(date +%Y-%m-%d)}"
echo "Published: https://huggingface.co/$SOURCE_REPO"
