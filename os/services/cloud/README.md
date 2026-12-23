# DoodleOS Cloud (`services/cloud`)

DoodleOS Cloud is an optional Cloudflare Worker (`src/index.js`) designed around **zero user file storage**: personal relays pass end-to-end encrypted packets straight through memory without ever seeing keys or storing user files.

## Running it for testing

Run a local instance in one command (Node 20+):

```sh
cd services/cloud
./run-local.sh
```

Point a DoodleOS computer at it:

```sh
doodlectl cloud http://127.0.0.1:8788
# and back again:
doodlectl cloud default
```

`./deploy.sh` puts it online: it needs the D1 database and R2 bucket named in `wrangler.toml`, with `schema.sql` applied.

## Zero-storage pass-through capabilities

All four pass-through tools derive keys locally in the browser (`public/crypto.js`) and on the DoodleOS desktop (`services/doodled/tunnel.py`). Secrets placed in URL `#` fragments never leave the browser in HTTP requests.

| Feature | Web app | Worker route | End-to-end cryptography |
|:--|:--|:--|:--|
| **Remote Help** | `/help/` | `GET /v1/help/:room` | 8-letter secret → `PBKDF2-HMAC-SHA256` (200k rounds) + `ECDH P-256` authenticated handshake → directional `AES-256-GCM` |
| **Doodle Drop** | `/drop/` | `GET /v1/drop/:room` | 6-digit room + 8-letter secret → `PBKDF2-HMAC-SHA256` (200k rounds) + `ECDH P-256` → live 64 KiB `AES-256-GCM` chunks (0 bytes stored) |
| **Phones that are away from home** | [the phone page](https://doodleos.kvchub.com/phone/) | `GET /v1/phone/:pair` | 20-char code → `scrypt(N=16384, r=8, p=1, salt="doodle-phone-relay")` → 32-hex anonymous room + 32-byte auth secret + `ECDH P-256` → `AES-256-GCM` |
| **Browser Family Controls** | `/family/` | `/box/:id/:from` | 20-char code → `scrypt(N=16384, r=8, p=1, salt="doodle-family")` → 32-hex anonymous letterbox + 32-byte `AES-256-GCM` key |
| **Emergency Remote Lock** | `/lock/` | `POST\|GET /v1/lock/:id` | 20-char code → `scrypt(N=16384, r=8, p=1, salt="doodle-remote-lock")` → 32-hex anonymous channel + 32-byte `AES-256-GCM` burn-on-delivery signal |

## Reviewing apps

```bash
export CLOUD=https://doodleos-cloud.kvchub.com CLOUD_KEY=~/.config/doodleos-cloud/admin-key
python3 cloud-admin.py ui      # needs the Python "cryptography" package
```

This opens a review page on your own computer only (127.0.0.1, a new random key each time). The page
shows each waiting app: its icon, its Doodle Signature, what it can do, and its checksum. It also has
buttons to Approve and Turn down. The admin key and the GitHub token stay in this program and never
reach the browser.

When you approve an app for the online cloud, the program uploads the file to the "App Store files"
release on GitHub (`app-store` tag; to use a different repo, put `owner/repo` in
`~/.config/doodleos-cloud/apps-repo`). It downloads the file back to check the checksum, then tells the
cloud the address. DoodleOS downloads from GitHub and checks the same checksum. Only the newest version
of each app is kept. `APPS_GITHUB=0` keeps the files in the cloud's own storage instead.
