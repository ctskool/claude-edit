"""The newer speed switches are on by default only on Windows. The tests are about what they do, so they are on here on every system.
test_switch_defaults.py has the defaults themselves."""
import os

SWITCHES = ("RAWCUT_AHEAD", "FACE_REUSE", "CLIP_REUSE", "CLAUDE_EDIT_FAST_STILLS", "CLAUDE_EDIT_LAYOUT_SPLIT", "CLAUDE_EDIT_LAYOUT_SEEN",
            "CLAUDE_EDIT_FINAL_CANDIDATE", "CLAUDE_EDIT_PAGE_CHECK", "CLAUDE_EDIT_PAGE_CHECK_MEMORY", "CLAUDE_EDIT_FOOTAGE_PROXY",
            "LOOK_PARTIAL", "LOOK_DIRECT_PICTURE")
for name in SWITCHES:
    os.environ[name] = "1"
for name in ("LOOK_PROMOTE", "FACE_RETIME_SHARED_DECODE", "RAWCUT_FAST_SESSION", "RAWCUT_OVERLAP_RENDER", "RAWCUT_FAST_JOIN", "RENDER_SLICES_FAST"):
    os.environ[name] = "1"                     # the same rule, with a test of the default elsewhere or none
os.environ.update(FACE_JOBS="4", CUT_COPY_JOBS="3")
