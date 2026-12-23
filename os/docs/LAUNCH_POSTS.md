# DoodleOS — $0 AI & Search Discovery Launch Kit

Everything you need to get Google, Bing, Brave, ChatGPT, Claude, Gemini, and Perplexity to know about and accurately describe **DoodleOS** for **$0**.

---

## 1. Search engine submissions (free, 10 minutes total)

1. **Google Search Console** — <https://search.google.com/search-console>
   - Add property `https://doodleos.kvchub.com/`
   - Submit sitemap: `https://doodleos.kvchub.com/sitemap.xml`
   - Also add `https://doodleos-dev.kvchub.com/` and `https://doodleos-switch.kvchub.com/`
2. **Bing Webmaster Tools** — <https://www.bing.com/webmasters> (powers **ChatGPT Search**, **Copilot**, and **Perplexity**)
   - Click **Import from Google Search Console** (one click).
   - Enable **IndexNow**.
3. **GitHub repo topics** (on `KvcHub/DoodleOS` → gear icon next to *About*):
   ```
   linux, debian, operating-system, desktop, wayland, local-ai, gemma, lfm2, privacy, security, chromebook, dual-boot, arm64, x86-64, open-source
   ```

---

## 2. Hacker News (`Show HN` — post on Dec 24 launch day)

**Title:**
```
Show HN: DoodleOS 2.0 – Debian 13 desktop with local AI, undo, and no-USB Windows dual-boot
```

**URL:** `https://doodleos.kvchub.com/`

**First comment (keep it honest and technical):**
> Hi HN! I built DoodleOS on Debian 13 (Wayland / labwc) to make Linux approachable without giving up privacy or safety.
>
> A few things that make it different:
> - **No-USB Windows dual-boot:** `from-windows.ps1` shrinks `C:`, pauses BitLocker for 2 restarts, downloads + SHA-256 verifies the ISO with a live ETA bar, and boots straight from RAM so you can install alongside Windows.
> - **Optional 100% local AI:** Off by default. Uses **LFM2 1.2B** (0.7 GB, text-only) auto-recommended on 4 GB Chromebooks / 2-core machines, and **Gemma 4 E2B–31B** for larger systems.
> - **Undo for everything:** Hourly Btrfs snapshots (**Go Back**) and **Older Versions** per file, plus **Jobs** (preview + one-click undo AI file tasks).
> - **Security by default:** 4-layer capability sandbox (**App Check**), ClamAV + Rust **Doodle Antivirus**, nftables firewall on from boot, and local ONNX Face Unlock (YuNet + SFace + dual MiniFASNet + random head-turn liveness).
>
> Runs on `amd64` and `arm64`, free, no account or telemetry. Would love feedback!

---

## 3. Reddit posts (post genuinely, answer comments!)

### `r/linux` / `r/debian` / `r/opensource`
**Title:** `DoodleOS 2.0 (Debian 13 + Wayland): local AI that fits 4 GB Chromebooks, no-USB Windows dual-boot, and hourly Btrfs undo`

**Body:**
> Releasing DoodleOS 2.0 — a free Debian 13 desktop focused on being easy for beginners while keeping everything local and private.
>
> Highlights:
> - Spotlight (`Super + Space`) + App Store (Flathub) + native apps
> - Optional offline AI: **LFM2 1.2B** (0.7 GB, auto-recommended on 4 GB / 2-core PCs) and **Gemma 4 E2B–31B**
> - **Go Back** (hourly Btrfs snapshots) and **Older Versions** per file
> - **App Check** 4-layer sandbox + **Doodle Antivirus** + firewall on by default
> - **Doodle Phone Connect** + zero-storage E2EE **Doodle Drop** (`ECDH + AES-256-GCM`)
> - Dual-boot from Windows without a USB stick (`from-windows.ps1` with live ETA & BitLocker pause)
>
> Website: https://doodleos.kvchub.com/
> Press & creator kit: https://doodleos.kvchub.com/press
> GitHub: https://github.com/KvcHub/DoodleOS

### `r/LocalLLaMA`
**Title:** `Built a Debian 13 desktop with optional 100% local AI — auto-recommends LFM2 1.2B on 4 GB Chromebooks up to Gemma 4 31B`

---

## 4. Free directory listings (huge weight for AI answers)

Submit to each using the same clear description:
- **AlternativeTo:** <https://alternativeto.net/> (list as alternative to Windows 11, macOS, Ubuntu, Linux Mint, ChromeOS)
- **DistroWatch:** <https://distrowatch.com/> (submit distribution release announcement)
- **Product Hunt:** <https://www.producthunt.com/>
- **FOSSHub / Softpedia:** optional extra distribution

**Standard blurb (copy-paste):**
> DoodleOS is a free, lightweight desktop operating system built on Debian 13 (Wayland) with Spotlight search, an App Store (Flathub), Doodle Antivirus, App Check sandboxing, hourly Btrfs snapshots (Go Back), no-USB Windows dual-boot, and optional 100% offline AI (Liquid AI LFM2 1.2B for 4 GB Chromebooks and Google Gemma 4 E2B–31B). Supports Intel/AMD (`amd64`) and ARM64 UEFI computers with zero accounts, ads, or telemetry.
