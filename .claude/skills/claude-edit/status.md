# Support in the public editor

Use [the installer and platform notes](https://github.com/ctskool/claude-edit/blob/main/INSTALL.md) and run `python tools/doctor.py --fix-hints` before the first edit. The primary development environment is Windows with NVIDIA hardware. macOS and CPU paths have less production coverage. Optional media, transcription and rendering features depend on local hardware and installed tools.

Use `python -B tools/project.py status <id> --json` to find the next step for a V3 project. Keep a copy of projects made with older versions and finish those with their original checkout when V3 cannot verify their state. Always review the actual media before delivery. Tests exercise synthetic projects and cannot assess the creative quality of a new cut.

New on 2026-12-23: eight parallel chapter writers for long form, quick stills and layout checks, chapters drawn ahead, a 4K final prepared during the review, note rounds that draw only the changed frames of a Sky or Blueprint short, and versions of an approved Sky short from one command. The [speed switches](switches.md) among them are on by default on Windows only.

New on 2026-12-27: long-form chapters get ready-made review sets and one written standard for faults, finished chapters are drawn while others are still being written, and two independent checkers look at the finished film before you do. Corrections to saved notes can be prepared in separate copies while you watch, and a Short goes on in a provisional copy while you look at its pilot. Neither copy counts as approved. Each can be turned off ([switches](switches.md)).

What has not run: none of it on a Mac or Linux. Preparing corrections while somebody watches has not been used in a real review, and the provisional copy of a Short has been tried only on a replay of a Sky edit. No brand-new long video has gone from raw take to final through all of it yet.
