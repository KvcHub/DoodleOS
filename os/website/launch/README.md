# The DoodleOS 2.0 launch

Everything for 2.0 is online before the moment and switches by itself on **2026-12-23 at 21:00 UTC** (24 December,
00:00 in UTC+3). Nothing has to be uploaded then.

| What | Where | Switched by |
|:--|:--|:--|
| Main site, developer site | doodleos.kvchub.com, doodleos-dev.kvchub.com | `worker.js`: `/_launch/<path>` answers for `<path>` from the moment on |
| Phone, Academy, Guides, Blog, Help, Drop | doodleos-NAME.kvchub.com: "Opens December 24" until then (`soon-site/`), the old addresses lead there afterwards | the same worker |
| SwitchToDoodleOS's site | doodleos-switch.kvchub.com | the same worker |
| The 2.0 update for every DoodleOS computer | doodleos-updates.kvchub.com | the same worker (`build.py --plain`) |
| Source and ISOs on GitHub | refs/staging/2.0 and a hidden draft release v2.0 | `publisher/`: the Worker doodleos-launch, every minute 21:00–21:10 UTC on 23 December |

## Before the moment

1. The final build: `FINAL=1 build20.sh all` (the phone web app at its real address, `release-2.0.conf` as release.conf).
2. Copy its ISOs into the project's 2.0 folder, then run `website/launch/stage.sh` (all four parts). Run it again after
   any change. `DRY=1` builds everything without uploading.
3. Check: `curl https://doodleos.kvchub.com/_launch/` answers 404, and on GitHub the release v2.0 is a draft.

## After the moment

0. At 21:01 UTC the Worker doodleos-launch switches every site to plain 2.0 files by itself (this Mac can be off), so
   launch traffic no longer runs the sites' Worker (the free plan allows 100,000 Worker runs a day). `stage.sh` leaves
   those plain versions on Cloudflare after each staging (`settle.sh upload`, with a Cloudflare API token in
   ~/.config/doodleos-launch/cf-token). This Mac also runs `settle.sh` at 21:05 if it's on, as a backup.
   **A bad bug in the update?**
   `settle.sh pause` stops it for computers that don't have 2.0 yet; `settle.sh resume` starts it again.
   Put what people should know on the help page (website/public/help.html, "Known issues").
1. Check the sites, an update on a 1.05 computer, and the release on GitHub.
2. Make 2.0 the normal state: `packaging/release-2.0.conf` becomes `packaging/release.conf`, then publish the sites as
   usual (`website/publish-site.sh all`, or only the one that changed: `website/publish-site.sh guides`), which replaces
   the staged copies. Publish the update source as usual once, too.
3. Delete the temporary phone-page project on pages.dev and the Worker doodleos-launch.
