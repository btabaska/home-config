# Roadmap — ops

68 task(s). Status mirrors `docs/progress.json` (the source of truth).

| Task | Title | Status | Effort |
|---|---|---|---|
| `dns-01` | DNS core on mini (Unbound + AdGuard upstream + tabaska.us rewrites) | ✅ done | 45-60 min |
| `dns-02` | Deploy NAS secondary AdGuard + mirror rewrites (DHCP DNS #2) | ✅ done | 30-45 min |
| `dns-03` | UniFi DHCP fail-open DNS chain (mini → NAS → gateway) | ✅ done | 15 min |
| `dns-04` | DNS outage runbook + automated verify script | ✅ done | 15 min |
| `dns-05` | NAT :53 redirect + DoH blocking (only after fail-open chain) | 🗑️ retired | 20-30 min |
| `dns-06` | NAS AdGuard: external resolution failing (dns-nas-external crit) | ✅ done | 20-40 min |
| `docker-06` | Deploy Caddy reverse proxy with automatic HTTPS | ✅ done | 45 min |
| `docker-07` | Deploy AdGuard Home network DNS filtering (chosen over Pi-hole) | ✅ done | 30 min |
| `docker-08` | Deploy Dockge container manager (chosen default; Dockhand is optional upgrade) | ✅ done | 15 min |
| `docker-09` | Deploy ntfy push-notification backbone | ✅ done | 25 min |
| `docker-10` | Deploy Beszel monitoring hub + agent | ✅ done | 25 min |
| `docker-11` | Deploy Uptime Kuma uptime monitoring | ✅ done | 30 min |
| `docker-12` | Deploy Diun image-update notifier (notify-only) | ✅ done | 20 min |
| `docker-13` | Commit the whole Docker stack to Git (rebuildable in an hour) | ✅ done | 20 min |
| `docker-14` | Serve your own apps on the LAN — Caddy-fronted Compose stacks (optional Coolify behind Caddy) | ✅ done | 30-60 min |
| `docker-15` | Deploy Homepage — one dashboard (your observability + the household front door) | ✅ done | 45-60 min |
| `fix-102` | service-catalog + anti-drift documentation batch (fix-41 class) | ✅ done | 1-3 hrs |
| `fix-103` | Accepted benign residuals — log-noise, self-recovered transients, minor version-lag, game-server residuals | ✅ done | 1-3 hrs |
| `fix-104` | HA updates pending 3+ weeks + iPhone presence pipeline frozen 4 days (fix-36 regression) | ⬜ open | 1-3 hrs |
| `fix-32` | Fix Caddy reverse-proxy routes (ha.tabaska.us 400, llamaswap not reloaded, stray placeholders/vhosts) | ✅ done | 1-3 hrs |
| `fix-41` | Repo-vs-live drift codification (forgejo stack, manifests, .env keys, ansible units) | ✅ done | 1-3 hrs |
| `fix-63` | Alerting-plane architecture: everything that could report a mini outage lives ON mini; rig auto-recovery only in the daily tier; ntfy history 12h; no alert-delivery proof | ✅ done | 1-3 hrs |
| `fix-64` | Rig host stability: 27h operator poweroff (power key honored on a 24/7 host), RTC 4h skew corrupting timelines, boot-race + catch-up failures, crash-loop and segfault batch | ✅ done | 1-3 hrs |
| `fix-65` | Config control-plane drift: local-ai-tooling Forgejo 16 commits behind (ai-03 regression), ansible perpetual changed=1 root-caused, Mac ssh-config 3-layer drift where an apply would delete live aliases | ✅ done | 1-3 hrs |
| `fix-75` | Set Windows RealTimeIsUniversal on rig — durable RTC-skew cure | ⬜ open | <1 hr |
| `fix-76` | Prove alert delivery reaches a device + add a whole-house dead-man | ⬜ open | <1 hr |
| `fix-79` | Identify + fix the down Uptime-Kuma monitor on /status/fleet | ⬜ open | <1 hr |
| `fix-81` | Verify the nvidia-cdi-refresh fix survives a rig reboot | ⬜ open | <1 hr |
| `fix-83` | rig btrfs data-checksum corruption incrementing on single-device root NVMe (leading edge of the fix-20 RO-cascade) | ⬜ open | 1-3 hrs |
| `fix-89` | Degraded/zero-throughput background services — external-API auth rot + noisy failure floods | ✅ done | 1-3 hrs |
| `fix-91` | NAS Saturday backup-window IO contention cascade (fix-55 regression) | ⬜ open | 1-3 hrs |
| `fix-96` | Mini host residuals — scratch/log flood, unpackerr ansible-resurrection, docker-log corruption (fix-69 regression) | ✅ done | 1-3 hrs |
| `glue-05` | Self-host Forgejo (config-as-code forge) on the Ubuntu box | ✅ done | 30-45 min |
| `glue-06` | Push ALL configs to Git + run the rebuild drill (capstone) | ⏸️ deferred | 1-2 hr |
| `glue-07` | Fleet maintenance with Ansible (run one command across every box) | ✅ done | 1-1.5 hr |
| `glue-08` | Self-converging fleet with ansible-pull + roles (the set-and-forget layer) | ✅ done | 2-3 hr |
| `glue-10` | Deploy Scrutiny (disk SMART health) across the fleet + Homepage widget | ✅ done | 1.5 hr |
| `glue-11` | Capture the rig fstab NAS mounts + Docker service drop-in in the repo (anti-drift) | ✅ done | 20-30 min |
| `glue-12` | Reconcile the uncommitted /opt/stacks drift on the mini + protect backup blobs from git (docker-stacks hygiene) | ✅ done | 30-45 min |
| `glue-13` | Audit + codify (or document external ownership of) the remaining live-only rig host units | ✅ done | 30-45 min |
| `glue-14` | Immich-ML GPU yield policy: night-only rig window + NAS-iGPU daytime fallback (photos = lowest-priority tenant) | ✅ done | 2-3 h |
| `glue-15` | Clear the pre-existing fleet git-hygiene regressions surfaced during glue-14 | ✅ done | 30-45 min |
| `nas-31` | Immich: backup freshness + mobile pairing checks failing (fix-35 regression) | ✅ done | 30-60 min |
| `net-16` | homepage container DNS: EAI_AGAIN on tabaska.us names (159 errors/2h) | ✅ done | 20-40 min |
| `net-17` | Tailscale node-key expiry: LAN fallbacks for home-only paths, pinned container DNS, 7-day expiry check | ✅ done | 1 hr |
| `rig-win-01` | Rig Windows 11 mode: SSH from the Mac (key-only OpenSSH, LAN+tailnet), 24/7 power, RTC as UTC | ✅ done | 30 min |
| `rig-win-02` | Rig Windows mode: native Windows Strata (Qwen3.8-Flash-Next IQ3_S), lazy, boot task | ✅ done | 2 hrs |
| `rig-win-03` | Rig Windows mode: WSL2 host + retro-cable transcode worker (NVENC) | ✅ done | 2 hrs |
| `rig-win-04` | Rig Windows mode: LiteLLM :4000 + llama-swap :9292 in WSL, every text alias -> strata | ✅ done | 1-2 hrs |
| `rig-win-05` | Mode-aware monitoring: rig_mode gating + Windows-mode checks + coverage | ✅ done | 1-2 hrs |
| `rig-win-06` | Rig dual-boot follow-ups (operator decisions) | ⬜ open | varies |
| `rig-win-07` | Rig Windows mode: q4u lane (Qwen4-35B-A3B Uncensored GSQ-RCO IQ3_XXS) + native llama-swap | ✅ done | 2 hrs |
| `rig-win-08` | otaku RP/story frontend on the rig (Windows mode) at otaku.tabaska.us, writing with q4u | ✅ done | 1 hr |
| `rig-win-09` | Transcription + audio clips from Hermes: WhisperX llama-swap lane on the rig (Windows mode) + Hermes audio-tools skill | ✅ done | 3 hr |
| `rig-win-10` | Game streaming to the Steam Deck OLED from the rig (Windows mode): Vibepollo + MoonDeck, headless, handheld 1280x800@90 + docked 4K60, gaming mode frees the GPU | ✅ done | 4 hr |
| `rig-win-11` | InvokeAI 7 on the rig (Windows mode) at invoke.tabaska.us: beginner image gen + prompt editing, GPU handed back via a llama-swap lifecycle lane | ✅ done | 5 hr |
| `rig-win-12` | LoRA training on the rig (Windows mode): ai-toolkit at lora.tabaska.us, training mode owns the GPU, trained LoRAs auto-register in InvokeAI | ✅ done | 5 hr |
| `rig-win-13` | InvokeAI on the phone: InvokeAI-Mobile (patched for Qwen Image/Edit + Z-Image) at invoke.tabaska.us/mobile/, Homepage tile | ✅ done | 2 hr |
| `rig-win-14` | Civitai LoRAs for InvokeAI: fetch-civitai-loras.sh (token stays on the Mac) + Z-Image NSFW Unlocked LoRA (V1) | ✅ done | 30 min |
| `rig-win-15` | InvokeAI full model set: uncensored FLUX.2 Klein 9B edit/generate, Krea-2 Turbo, a text LLM for Expand Prompt + the phone's Improve/Fix, and upscalers | ✅ done | half day |
| `rig-win-16` | Five-way local model bake-off on rig-win: Basalt-Ampere engine + Glimmer 1.5, Qwen4, Qwen Flash Next, Mistral 5 Nano, DeepSeek V4.1 Flash, wired into Hermes Desktop | ✅ done | 1-2 days |
| `rig-win-17` | Uncensored Glimmer 1.5 on rig-win: glimmer-u lane (OS-Software Heretic INT4, 512K ctx) in Hermes Desktop + context bake-off | ✅ done | 1 night |
| `rig-win-18` | Unsloth Desktop on the MacBook wired to rig-win: Unsloth Studio (chat + Creative Studio images/video/audio) on the 3090 Ti at unsloth.tabaska.us, on-demand llama-swap lane | ✅ done | 1 session |
| `sbom-01` | Deploy OWASP Dependency-Track v5 (the SBOM / vulnerability dashboard) | 🗑️ retired | 45-60 min |
| `sbom-02` | Nightly SBOMs with Syft + Grype, uploaded to Dependency-Track | 🗑️ retired | 45-60 min/host |
| `sbom-03` | Track /etc in Git with etckeeper (auto-commit on every package op) | ✅ done | 30-45 min/host |
| `sbom-04` | Export package manifests, cron jobs & timers to the control repo | 🗑️ retired | 30 min/host |
| `sbom-05` | Write per-host restore runbooks and run a whole-host rebuild drill | ⏸️ deferred | 2-3 hr |

[← Roadmap overview](index.md)
