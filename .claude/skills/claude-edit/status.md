# Support in the public editor

Use [the installer and platform notes](https://github.com/ctskool/claude-edit/blob/main/INSTALL.md) and run `python tools/doctor.py --fix-hints` before the first edit. The primary development environment is Windows with NVIDIA hardware. macOS and CPU paths have less production coverage. Optional media, transcription and rendering features depend on local hardware and installed tools.

Use `python -B tools/project.py status <id> --json` to find the next step for a V3 project. Keep a copy of projects made with older versions and finish those with their original checkout when V3 cannot verify their state. Always review the actual media before delivery. Tests exercise synthetic projects and cannot assess the creative quality of a new cut.
