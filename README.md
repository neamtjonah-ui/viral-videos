# Viral Videos — 10 shorts, made free

10 vertical shorts (720x1280, H.264+AAC) built from the formats with the biggest recent view counts: evolution/POV timelapses, AI animal comedy, Group 7, aura farming, "6-7", wholesome chaos.

Every video has: AI-generated scenes with **two poses per scene** (hard-cut to an action/reaction pose at the punchline), neural voiceover, real CC0 soundtrack (FreePD archive, free for commercial use) with automatic ducking under the voice, synthesized sound effects, captions, Ken Burns camera moves, **beat-synced zoom pulses detected from the music**, flash cuts, zoom punches and shake-on-impact.

## Videos (`videos/`)
| File | Concept |
|------|---------|
| 01_evolution_office.mp4 | 530M-year evolution of the office worker — "still on mute" |
| 02_porch_cats.mp4 | Cat jazz band loses its gig to a retriever with a kazoo |
| 03_aura_grandma.mp4 | Aura farming championship — grandma wins |
| 04_group7.mp4 | Group 7 gets cake, Group 8 pays taxes |
| 05_evolution_pizza.mp4 | Pizza over 530 million years — pineapple twist |
| 06_duckling_movie.mp4 | Epic trailer voiceover: a duckling vs the goose |
| 07_white_rabbit.mp4 | White Rabbit HR incident — still late in a clock factory |
| 08_raccoon_asmr.mp4 | Satisfying ASMR turns into a soap heist |
| 09_pet_rock.mp4 | Rocky the rock: 50M followers, can't drive his Lamborghini |
| 10_six_seven.mp4 | Supermarket 6-7 standoff with a llama cashier |

## Production kit (`production/`)
- `build.py` — full pipeline: scripts, Piper TTS, SFX synth, music loading + ducking, beat detection, ffmpeg renderer. Everything is free and offline.
- `images/` — the 61 AI-generated scene images (base + action variant per scene).
- `music/` — the 10 CC0 tracks from the FreePD archive (public domain, monetization-safe).

Voices used (free, download into `production/voices/`): `en_US-amy-medium` and `en_GB-alan-medium` from rhasspy/piper-voices.
