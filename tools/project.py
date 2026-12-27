"""Claude Edit project authority. Compute the next action from live artifacts, never infer consent.

  python -B tools/project.py init my-short --model "<model>" --codex
  python -B tools/project.py status my-short [--verify] [--json]
  python -B tools/project.py impact my-short
  python -B tools/project.py variants my-short

Read-only except for init. The historical run.json keeps timing, while status reconciles
the project and delivery records at read time. Reopening a project never starts a job.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import ahead
import cut_binding
import editor_config as config
import editor_route
from kit_plan import initial_plan
import run_state
from edit_files import process_alive as alive
from beat_review.ledger import note_ledger, shown_note, source_reports, source_rows, pending_source
from edit_evidence import (approval_of, binds, check_output, inputs, inside, latest, long_sources,
                           object_at, read, recorded_file, REVISION, sha)

ROOT = Path(__file__).resolve().parents[1]
VALID_STYLE = re.compile(r"[a-zA-Z0-9_-]+$")
SHORT_SPECS = ("1080p30", "4k30", "4k60")


def project_home(root, run_id):
    home = run_state.run_home(root, run_id)
    if home.resolve() != home or config.frozen_id(run_id) or (home / "bundle.json").exists():
        raise ValueError(f"open the working project, never a link or frozen final: {run_id}")
    ahead.refuse(home, "opening it as a project")
    return home


def current_style(home, state, pic):
    """One beat store may have switched looks. Prefer the matching composition over a folder name."""
    cfg = state.get("editor", {})
    candidates = []
    matches = []
    for d in sorted((home / "v2").glob("*")):
        if not d.is_dir() or not VALID_STYLE.fullmatch(d.name):
            continue
        if d.resolve() != d:
            raise ValueError(f"style must be a local directory: {d}")
        if not any((d / f).is_file() for f in ("ownership.json", "plan.json", "engine.json", "longform.json")):
            continue
        candidates.append(d.name)
        if pic and (any(object_at(d / f).get("composition_rev") == pic["composition_rev"]
                        for f in ("engine.json", "ownership.json"))
                    or (state.get("template") == "charcoal" and (d / "longform.json").is_file())):
            matches.append(d.name)
    if len(matches) == 1:
        return matches[0]
    preferred = cfg.get("style")
    if preferred and (not candidates or preferred in (matches or candidates)) and VALID_STYLE.fullmatch(preferred):
        return preferred
    if len(candidates) > 1:
        raise ValueError("multiple project styles and no unique current picture, inspect v2/ and beat/current.json")
    return candidates[0] if candidates else "editorial"


def cut_state(home, verify=False, issues=None):
    raw = home / "raw"
    cut = object_at(raw / "cut_review.json")
    rendered = object_at(raw / "rendered.json")
    edl = object_at(raw / "edl.json")

    def changed(why):
        if issues is not None:
            issues.append(why)
        return "changed"

    bound = bool(edl or cut or rendered) and (cut_binding.v3(raw) or edl.get("inputs"))
    if bound and not edl:
        return changed("Missing or unreadable raw/edl.json. Recover the edit list before reusing this cut.")
    if bound and not edl.get("inputs"):
        return changed("This edit list has no link to the V3 session and transcript. "
                       "Preserve the original and verify a fresh cut in the copy.")
    if cut.get("approved"):
        if edl and not cut_binding.approval_matches(edl, cut):
            return changed("The saved listen belongs to a different cut. Check the current edit list.")
        if not rendered or rendered.get("draft") or not rendered.get("reviewed"):
            state = "approved_waiting_render"
        elif not cut.get("keeps") or rendered.get("keeps") != cut.get("keeps"):
            return changed("The rendered ranges differ from the approved ranges.")
        elif not (raw / "cut.mp4").is_file():
            state = "approved_media_offline"
        elif edl and not cut_binding.current_render(raw, edl, rendered, verify=verify):
            return changed("The cut media or its inputs failed verification. Check the source and rendered files.")
        else:
            return "approved"  # current_render already verified the cut and its session audio.
    elif not cut and edl.get("reviewed") and not edl.get("inputs"):
        return "review_record_offline"
    elif cut or edl:
        state = "waiting"
    else:
        return "source" if (raw / "session.json").is_file() else "unknown"
    if bound:
        try:
            cut_binding.validate_cut(raw, edl, verify=verify)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return changed(f"Cut check failed. {exc}")
    return state


def open_items(home, picture):
    project = home / "v2/editorial"  # ledger paths use the shared run folder, independent of look
    ledger = note_ledger(project, home / "beat")
    items = {"picture": [], "sound": [], "older": [], "frozen": sorted(ledger["frozen"])}
    log = home / "notes.jsonl"
    for i, line in enumerate(log.read_text(encoding="utf-8-sig").splitlines() if log.exists() else (), 1):
        if not line.strip():
            continue
        try:
            note = shown_note(home / "beat", json.loads(line), ledger, picture.get("file_sha256"))
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"inspect notes.jsonl line {i}: {e}") from e
        if not note["closed"]:
            kind = "sound" if note.get("scope") == "sound" else "older" if note["older_picture"] else "picture"
            items[kind].append(note["id"])
    return items


def review_urls(home, project):
    if not (home / ".review-servers").is_dir():
        return {}
    from review_server import active_review
    result = {}
    for kind, d in (("cut", home / "raw"), ("player", project)):
        server = active_review(kind, d)
        if server:
            result[kind] = server["url"]
    return result


def inspect_picture(home, project, pic, kind, verify):
    """A historical approval survives as history. A stale source or file never unlocks delivery."""
    if not pic:
        return "none", []
    video = home / "beat/stitched" / pic["stitched"] / "review.mp4"
    issues = []
    if not video.is_file() or not video.stat().st_size:
        return "offline", ["Review media missing from this copy"]
    if verify and sha(video) != pic["file_sha256"]:
        return "changed", ["Review file differs from the recorded picture"]
    if kind == "long":
        marker = object_at(project / "longform.json")
        if marker.get("schema") == 3:
            from long_evidence import review_issue
            issue = review_issue(home, pic, marker, verify=verify)
            if issue:
                return "changed", [issue]
        elif marker.get("sources") and marker["sources"] != long_sources(home):
            return "changed", ["Chapter inputs changed after player load"]
        else:
            issues.append("Legacy review. The source revision and pilot or full scope are unconfirmed.")
    else:
        marker = object_at(project / ("engine.json" if kind == "look" else "ownership.json"))
        html = project / "index.html"
        from cut_binding import check_prepared
        try:
            check_prepared(project, marker, verify=verify)
            if kind == "kit" and marker.get("review_sources"):
                stitch = object_at(video.parent / "stitch.json")
                if stitch.get("voice_sha256") != marker["review_sources"]["voice_sha256"]:
                    return "changed", ["The review voice differs from the prepared voice. Re-stitch and review."]
        except (KeyError, OSError, ValueError) as exc:
            return "changed", [str(exc)]
        if not marker or marker.get("composition_rev") != pic["composition_rev"] or not html.is_file():
            return "changed", ["Current build and review composition differ"]
        if marker.get("html_sha256") != sha(html):
            return "changed", ["Rebuild the edited sources before relying on the picture"]
        if kind == "look" and marker.get("schema") == 3:
            import look_player
            if look_player.composition(project, verify=verify) is None:
                return "changed", ["The authored look, media, timing or sound changed since review"]
            if not look_player.valid_timing(project, pic, marker):
                return "changed", ["Custom beat timing no longer matches the review"]
        elif kind == "look" and verify:
            for name, expected in marker.get("audio_inputs", {}).items():
                asset = inside(project, name)
                if not asset.is_file() or sha(asset) != expected:
                    return "changed", [f"Audio input changed since review: {name}"]
        if kind == "kit":
            lock = object_at(project / "beats.lock.json")
            if marker.get("lock_revision") != pic["lock_revision"] or lock.get("revision") != pic["lock_revision"]:
                return "changed", ["Beat timing no longer matches the review"]
            for rel, expected in marker.get("authoring", {}).items():
                file = inside(project, rel)
                if not file.is_file() or sha(file) != expected:
                    issues.append(f"Source changed since build: {rel}")
            if issues:
                return "changed", issues
    if verify:
        # Shared checks are imported only here. Do not open the store or start the player.
        sys.path.insert(0, str(ROOT / "tools/beat_review"))
        import review
        if kind == "kit":
            import run as renderer
            import ownership
            current = ownership.load(project)
            if current is None:
                return "changed", ["Invalid ownership map"]
            changed = renderer.stale_files(project, current)
            if changed:
                return "changed", [f"Stale asset or source: {n}" for n in changed[:8]]
        blockers = review.blocking(project, home / "beat", pic)
        if blockers:
            return "blocked", [f.get("message", f["id"]) for f in blockers]
    elif pic["status"] == "FAIL":
        return "check_required", ["Failed attempt on file. Run status --verify for current findings and waivers."]
    return "verified" if verify else "recorded", issues



def sound_state(project, pic, kind, verify):
    if kind == "long":
        return "per_video"
    if kind == "look":
        if not pic:
            return "not_loaded"
        home = project.parents[1]
        report = object_at(home / "beat/checks" / pic["composition_rev"][:16] /
                           f"look-{pic['file_sha256'][:16]}.json")
        if "cues" not in report:
            return "unknown"
        return "in_picture" if report["cues"] else "voice_only"
    if not (project / "sound.json").exists():
        return "not_written"
    sheet = object_at(project / "sound.json")
    if not sheet.get("picture_rev") or not isinstance(sheet.get("cues"), list):
        return "invalid"
    if verify and pic:
        import sound_mix
        try:
            if sheet["picture_rev"] != sound_mix.picture_rev(project):
                return "stale"
            sound_mix.sound_identity(project)
            events = sound_mix.events_of(sound_mix.plan_of(project))
            if any(c["event_id"] not in events or abs(c["t"] - events[c["event_id"]]) > .001
                   for c in sheet["cues"]):
                return "stale"
        except (KeyError, TypeError, ValueError, OSError):
            return "invalid"
    return "sheet_ready" if sheet["cues"] else "empty_sheet"


def prior_outputs(home, project, pic, kind, existing, verify):
    """A new review may still have older exports. Require a receipt and decision for each."""
    if not existing or pic.get("source") != "current":
        return set()
    folder = home / "beat/approvals"
    prior = set()
    for where in (folder, folder / "history", folder / "archive"):
        if where.resolve() != where:
            continue
        for path in where.glob("final-*.json"):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                data = object_at(path)
            except (OSError, ValueError):
                continue
            ident, output = data.get("inputs"), data.get("output")
            if (data.get("schema") != 3 or data.get("stage") != "done" or not isinstance(ident, dict)
                    or not isinstance(output, dict) or output.get("name") not in existing
                    or not re.fullmatch("[0-9a-f]{64}", str(output.get("sha256")))
                    or ident.get("style") != project.name or ident.get("spec") != data.get("spec")):
                continue
            old = ident.get("file_sha256")
            if (not isinstance(old, str) or not re.fullmatch("[0-9a-f]{64}", old)
                    or old == pic["file_sha256"] or not path.name.startswith("final-" + old[:16])):
                continue
            try:
                decision = folder / f"{old[:16]}.json"
                if decision.is_symlink() or not binds(object_at(decision), ident):
                    continue
                file = recorded_file(project, data, long=kind == "long")
                if check_output(file, output, verify) in {"verified", "recorded"}:
                    prior.add(file.name)
            except (OSError, ValueError):
                continue
    return prior


def current_output(home, project, pic, kind, verify):
    """An unbound file is useful for recovery. It cannot authorize the next operation."""
    out = home / "out" if kind == "long" else home.parents[1] / "out"
    base = re.escape(home.name) + ("-final" if kind == "long" else r"_[\w-]+_final(?:_4k[36]0)?")
    possible = [p for p in out.glob(f"{home.name}*final*.mp4")
                if re.fullmatch(base + REVISION + r"\.mp4", p.name)]
    existing = sorted(p.name for p in possible if p.is_file() and p.stat().st_size)
    result = {"files": existing, "status": "unbound" if existing else "none"}
    if not pic:
        return result
    path = home / "beat/approvals" / f"final-{pic['file_sha256'][:16]}.json"
    final = object_at(path)
    stage = final.get("stage")
    if final:
        result["stage"] = stage
    if not final or stage == "after sound":
        prior = prior_outputs(home, project, pic, kind, existing, verify)
        if prior:
            result["prior_files"] = sorted(prior)
            result["files"] = sorted(set(existing) - prior)
            if not result["files"]:
                result["status"] = "none"
        return result
    if stage == "error":
        return result | {"status": "failed", "why": final.get("why", "inspect the final log")}
    if stage != "done":
        pid = final.get("pid")
        return result | {"pid": pid, "status": "interrupted" if alive(pid) is False else "running"}
    spec = final.get("spec", "1080p30")
    if kind != "long" and spec not in SHORT_SPECS:
        return result | {"status": "unknown_spec"}
    try:
        file = recorded_file(project, final, long=kind == "long")
    except ValueError:
        return result | {"status": "wrong_output"}
    expected = file.name
    result.update(file=str(file), spec=spec, finished=final.get("finished"))
    if expected not in existing:
        return result | {"status": "missing"}
    if (final.get("schema") == 3 or "inputs" in final or "output" in final) and (
            not isinstance(final.get("output"), dict) or not isinstance(final.get("inputs"), dict)
            or not re.fullmatch("[0-9a-f]{64}", final["output"].get("sha256") or "")):
        return result | {"status": "wrong_output"}
    if final.get("output"):
        if kind == "long":
            from long_evidence import final_issue
            problem = final_issue(home, pic, final, verify=verify)
            if problem:
                return result | {"status": problem}
        else:
            ident = final.get("inputs") or {}
            if not binds(ident, pic, active=True) or ident.get("spec") != spec or ident.get("style") != project.name:
                return result | {"status": "wrong_output"}
            if approval_of(home, pic) != "approved":
                return result | {"status": "historical"}
            try:
                live = inputs(project, pic["file_sha256"], spec)
                if "mix" not in ident:
                    # Older completed receipts still attest to their original file.
                    # New builds always bind the current audition and recipe.
                    live.pop("mix", None)
                if live != ident:
                    return result | {"status": "stale_inputs"}
            except (FileNotFoundError, ValueError, KeyError):
                return result | {"status": "stale_inputs"}
        return result | {"status": check_output(file, final["output"], verify)}
    # Old kit manifests include sound, exact output hash and the actual picture approval.
    manifest = object_at(file.with_name(file.stem + "-delivery.json"))
    if kind == "kit" and manifest:
        if not binds(manifest.get("approval"), pic) or manifest.get("mode") != "final":
            return result | {"status": "wrong_output"}
        if manifest.get("status") in (None, "FAIL", "checking"):
            return result | {"status": "failed"}
        if spec == "1080p30" and manifest.get("sound_sheet_sha256"):
            if not (project / "sound.json").is_file() or sha(project / "sound.json") != manifest["sound_sheet_sha256"]:
                return result | {"status": "stale_inputs"}
            if verify:
                import sound_mix
                if manifest.get("sound_identity") != sound_mix.sound_identity(project):
                    return result | {"status": "stale_inputs"}
        if verify:
            return result | {"status": "verified" if sha(file) == manifest.get("output_sha256") else "changed"}
    return result | {"status": "legacy_recorded"}


def next_action(info, state, home):
    """No chat answer, approval, waiver or upload can be inferred here."""
    pic, approval, sound = info["picture"], info["approval"], info["sound"]
    notes, delivery, cut = info["notes"], info["delivery"], info["cut"]
    final = delivery["status"]
    if final == "running" or info["render"] == "running":
        return "render", "Follow the running job and its log. Do not start another."
    if notes["frozen"]:
        return "note_round", "Resume the frozen notes only. Check the latest render before closing the round."
    if notes["picture"]:
        return "notes", "Check for Chase's go-ahead before applying the outstanding picture notes."
    if notes["sound"]:
        return "sound_notes", "Check the go-ahead and resolve sound notes. Preserve the picture."
    if final in {"interrupted", "failed", "changed", "wrong_output", "missing", "unknown_spec"}:
        return "recover", "Check the final record, local file and log before any retry. Verify the current approval."
    if notes["older"] and final not in {"recorded", "verified"}:
        return "older_notes", "Check the flagged notes against their original picture. Only adopt the ones Chase requests."
    if cut == "waiting" and final == "unbound" and not state.get("editor"):
        return "reconcile", "A historical export and incomplete cut records coexist. Inspect the handoff before continuing."
    if cut == "waiting" and not delivery["files"] and approval != "approved":
        return "cut_listen", "Open or resume the cut listen. Anything prepared before acceptance remains a draft."
    if cut in {"waiting", "changed"} or (cut == "approved_waiting_render" and pic):
        return "cut_changed", "The cut no longer matches. Reconcile the cut and timing before reusing any picture."
    if cut == "review_record_offline" and final in {"none", "unbound"}:
        return "reconcile", "Recover the missing decision and check the handoff before any further edit."
    if cut == "source" and pic and state.get("editor"):
        return "cut_changed", "Draft picture only. Check the cut and its review before sharing."
    if cut == "approved_waiting_render" and not pic and not delivery["files"]:
        return "cut_render", "Check raw/render.log and the approved render before timing the edit."
    if info["kind"] == "long" and pic and not info.get("scope"):
        return "reconcile", "Legacy review scope unconfirmed. Check the handoff and use a current full review for any new final."
    if final in {"historical", "unbound"}:
        return "reconcile", "Local export exists without a matching current delivery record. Check the handoff. Do not infer approval."
    if info["picture_state"] in {"changed", "blocked", "check_required"}:
        return "picture_check", "Resolve the reported mismatch or finding on the current picture."
    if final in {"stale_inputs", "stale_sources"}:
        return "revision", "Delivery inputs changed. Preserve the old final and review the revision."
    if final in {"recorded", "verified", "legacy_recorded"}:
        if approval != "approved":
            return "reconcile", "A past final is present but its active approval is missing. Review records before continuing."
        if sound in {"stale", "invalid", "not_written"}:
            return "sound_check", "Resolve the stale or incomplete sound sheet before reusing this final."
        if info["picture_state"] == "offline":
            return "archived", "Final recorded. Review media offline. Check the delivered file before relying on this copy."
        if final == "verified":
            return "delivered", "Local delivery verified. Check the handoff for any remaining requests."
        return "delivered", "Local delivery recorded. Check the media before sharing or reusing it."
    if info["picture_state"] == "offline":
        return "offline", "Restore the review media in this checkout. Do not replay the approval."
    if info["render"] == "interrupted":
        return "recover", "Inspect the interrupted render and any last attempt before resuming."
    if pic:
        if approval in {"running", "blocked", "reconcile", "failed", "error"}:
            return "approval_check", "Inspect the approval check. Only Chase resolves findings."
        if approval == "picture_ok" and info["kind"] == "look":
            return "sound", "Picture accepted. Add the intended cues and return the sounded cut to the player."
        if approval != "approved":
            return "review", "Check defects and the existing handoff. Resume the exact picture in the player."
        if info["kind"] == "long":
            if info.get("scope") == "pilot":
                return "long_build", "Pilot accepted. Continue chapter work and assemble the full review."
            if info.get("scope") != "full":
                return "reconcile", "Confirm the reviewed scope before any 4K final."
            return "long_final", "Check the approved full revision, then use the long-form 4K slice workflow."
        if sound in {"stale", "invalid", "not_written"}:
            return "sound", "Prepare or repair sound on the approved picture and run the sound checks."
        if info["kind"] == "kit":
            return "sound_review", "Resume the listening preview. Check the latest click before starting a final."
        return "final_check", "Check the last approved picture and final job log before retrying."
    if info["cut"] == "approved_media_offline":
        return "offline", "Recover the approved cut media before continuing."
    if info["cut"] == "approved":
        if info["kind"] == "long":
            return "long_build", "Reconcile the approved cut with the storyboard, pilot and chapter work."
        return "build", "Reconcile draft prep with the approved cut. Check pilot status before building the rest."
    if info["cut"] == "source":
        return "spine", "Check source sync, transcript and cut verification before the cut listen."
    if state:
        current, action = run_state.position(state)
        if current == "complete" or any(s["name"] == "final" and s["status"] == "done" for s in state["stages"]):
            return "reconcile", "Timing log says complete but delivery evidence is missing. Check RUN.md and outputs."
        if info.get("draft_beats"):
            if info.get("plan_only"):
                return "authored_draft", ("Keep the authored plan. Confirm the cut handoff and prepared media, then "
                                          "use new_project.py with --from-plan for the first setup. No cut approval is recorded here.")
            return "authored_draft", ("Resume the existing plan and sources. Confirm timing and the cut handoff "
                                      "before rendering or sharing. No cut approval is recorded here.")
        return "timing_only", "Timing record only. Confirm the files before continuing. Suggested action — " + action
    return "unknown", "No machine-readable stage evidence. Read the handoff before continuing."



def inspect_project(root, run_id, verify=False):
    home = project_home(root, run_id)
    if not home.is_dir() or not any((home / name).exists() for name in ("run.json", "RUN.md", "raw", "v2", "beat")):
        raise ValueError(f"unknown project {run_id}")
    state = run_state.load_run(root, run_id) if (home / "run.json").exists() else {}
    pic = latest(home)
    style = current_style(home, state, pic)
    project = home / "v2" / style
    kind = ("long" if state.get("template") == "charcoal" or (project / "longform.json").is_file()
            else "look" if style in config.DEFAULTS["engines"].values() or (project / "engine.json").is_file()
            else "kit")
    cfg = state.get("editor", {})
    plan = object_at(project / "plan.json")
    look = style if kind == "look" else ("charcoal" if kind == "long" else plan.get("look") or cfg.get("look"))
    if verify and kind == "long":
        import file_proof
        from long_evidence import heavy_files
        try:                    # read side by side what the checks below ask for one after another
            file_proof.warm([*heavy_files(home, pic), *(home / "out").glob(f"{home.name}-final*.mp4")])
        except (OSError, ValueError, KeyError):
            pass
    picture_state, issues = inspect_picture(home, project, pic, kind, verify)
    if cfg and plan and kind == "kit":
        drift = config.validate_plan(cfg, plan)
        issues += drift
        if drift and pic:
            picture_state = "changed"
    if pic and pic.get("status") == "UNVERIFIED":
        folder = home / "beat" / "checks" / pic["composition_rev"][:16]
        report = object_at(folder / f"output-{pic['file_sha256'][:16]}.json")
        checks = report.get("checks", {})
        pending = [f"{name}: {row.get('why', 'not checked')}" for name, row in checks.items()
                   if isinstance(row, dict) and row.get("status") == "UNVERIFIED"]
        issues.extend(pending or ["Review checks incomplete. Check the player and output report."])
    unverified = {}
    if pic and kind == "kit":
        reports = source_reports(home / "beat", pic)
        events, checks = source_rows(reports)
        unverified = pending_source(events, checks)
        if unverified:
            partial = reports and all(isinstance(row.get("scope"), list) for row in reports)
            scope = " (changed beats only)" if partial else ""
            counts = ", ".join(f"{n} {'lines of copy' if name == 'copy' and n > 1 else name}"
                               for name, n in sorted(unverified.items()))
            issues.append(f"{counts} still UNVERIFIED{scope}. See Checks in the player.")
        if "report" in checks and checks["report"]["status"] == "FAIL" and not verify:
            issues.append(checks["report"]["message"])
            if picture_state == "recorded":
                picture_state = "check_required"
    use_sources = verify and picture_state == "verified"
    notes = open_items(home, pic)
    lock = object_at(home / "beat/run.lock")
    approval = approval_of(home, pic)
    sound = sound_state(project, pic, kind, use_sources)
    delivery = current_output(home, project, pic, kind, use_sources)
    if delivery["status"] == "legacy_recorded":
        issues.append("Pre-V3 record. File presence checked. No matching output hash verified.")
    if notes["older"]:
        issues.append("Older notes need a decision before adoption.")
    if delivery.get("why"):
        issues.append(str(delivery["why"]))
    cut = cut_state(home, verify, issues)
    if cut == "review_record_offline":
        issues.append("Historical reviewed cut without the matching listen record. Do not infer a fresh approval.")
    if cut in ("approved_media_offline", "approved_waiting_render") and pic:
        issues.append("Earlier cut render unavailable or incomplete. Check it before retiming.")
    events = home / "beat/approvals/events.jsonl"
    clicks = []
    if events.is_file():
        for i, line in enumerate(events.read_text(encoding="utf-8-sig").splitlines(), 1):
            try:
                row = json.loads(line)
                if isinstance(row, dict) and "event" in row:
                    clicks.append(row)
            except ValueError:
                issues.append(f"Incomplete event at line {i}. Check the primary records.")
    tag = pic.get("file_sha256", "")[:16]
    event = next((e for e in reversed(clicks) if tag and e.get("picture") == tag), None)
    handoff = ["CONTEXT.md", "RUN.md", "HANDOFF.md"]
    if kind == "long":
        brief = home / "BUILD-BRIEF.md"
        if brief.is_file() and brief.resolve() == home.resolve() / brief.name:
            handoff.append(brief.name)
    info = dict(id=home.name, kind=kind, style=style, look=look, path=str(project), cut=cut,
                picture=pic, picture_state=picture_state, approval=approval, notes=notes, sound=sound,
                delivery=delivery, review=review_urls(home, project), warnings=issues, cursor=len(clicks),
                last_event={k: event.get(k) for k in ("event", "picture", "t")} if event else None,
                render=("running" if alive(lock.get("pid")) is not False else "interrupted") if lock else "idle",
                handoff=[str(home / k) for k in handoff if (home / k).is_file()])
    if unverified:
        info["unverified_source"] = unverified
    if (not pic and cut == "unknown" and kind == "kit" and cfg.get("version") == 3
            and cfg.get("format") == "short" and delivery["status"] == "none"
            and isinstance(plan.get("beats"), list) and plan["beats"]):
        if (home / "beats.json").is_file():
            info["draft_beats"] = len(plan["beats"])
        else:
            try:
                source, _ = initial_plan(home)
            except (OSError, ValueError):
                issues.append("Draft plan found without a beat contract. Check the existing project before setup.")
            else:
                if source == project / "plan.json":
                    info.update(draft_beats=len(plan["beats"]), plan_only=True)
    info["cut_revision"] = cut_binding.decision_id(home / "raw")
    if kind == "long":
        marker = object_at(project / "longform.json")
        info["scope"] = marker.get("scope") if marker.get("schema") == 3 else None
    # A click or render may land while doing a deep verification. Never display a mixed approval.
    if pic != latest(home) or approval != approval_of(home, pic):
        raise ValueError("the review changed during inspection, repeat status")
    info["phase"], info["next"] = next_action(info, state, home)
    if state:
        info["timing"] = {r["name"]: r["status"] for r in state["stages"]}
        if delivery.get("stage") == "done" and info["timing"]["final"] != "done":
            issues.append("Legacy timing row lags the delivery record.")
    return info


def display(info):
    notes, delivery = info["notes"], info["delivery"]
    desc = f"{info['kind']} / {info.get('look') or info['style']}"
    lines = [f"{info['id']}   {desc}   {info['phase']}", f"Cut        {info['cut']}",
             f"Picture    {info['picture'].get('file_sha256', '')[:16]} {info['picture_state']}",
             f"Approval   {info['approval']}    Sound  {info['sound']}",
             "Notes      " + "   ".join(f"{k} {len(v)}" for k, v in notes.items()),
             f"Render     {info['render']}    Delivery  {delivery['status']}"]
    if info["picture"]:
        lines.insert(3, "Checks     " + str(info["picture"].get("status") or "unspecified"))
    if info.get("draft_beats"):
        lines.append(f"Draft      {info['draft_beats']} planned beats in {info['path']}")
    if "scope" in info:
        lines.append("Scope      " + (info["scope"] or "unconfirmed"))
    if delivery.get("file"):
        lines.append(f"Output     {delivery['file']}")
    elif delivery.get("files"):
        lines.append("Files      " + ", ".join(delivery["files"]))
    if delivery.get("prior_files"):
        lines.append("Earlier    " + ", ".join(delivery["prior_files"]))
    lines.extend(f"Open {k}  {v}" for k, v in info["review"].items())
    if info["last_event"]:
        lines.append(f"Last event {info['last_event']['event']}  {info['last_event']['t']}")
    lines.append(f"Cursor     {info['cursor']}")
    lines.extend(f"Check      {w}" for w in info["warnings"])
    lines.append(f"Next       {info['next']}")
    return "\n".join(lines)


def create(args):
    cfg = config.resolve(args.format, look=args.look, bottom=args.bottom, full_face=args.full_face,
                         reference=args.reference)
    home = project_home(args.root, args.id)
    if Path(args.root).resolve() != ROOT and editor_route.legacy_root(ROOT) == Path(args.root).resolve():
        raise ValueError("the original editor is reserved for existing projects")
    editor_route.protect_new(args.root, args.id)
    if home.exists() and any(home.iterdir()):
        raise ValueError("project already exists. Use status and preserve the original intake.")
    run_state.init_run(args.root, args.id, args.model, cfg["template"], args.codex, args.reference, editor=cfg)
    return cfg


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, default=ROOT, help="alternate isolated root containing work and out")
    cmds = p.add_subparsers(dest="command", required=True)
    init = cmds.add_parser("init")
    init.add_argument("id")
    init.add_argument("--format", choices=config.KINDS, default="short")
    init.add_argument("--model")
    init.add_argument("--codex", action="store_true")
    init.add_argument("--reference")
    init.add_argument("--look", choices=config.looks())
    init.add_argument("--bottom", choices=("split", "popout"))
    init.add_argument("--full-face", help="Chase's explicit request in his words on this short")
    for cmd in ("status", "impact", "variants"):
        sub = cmds.add_parser(cmd)
        sub.add_argument("id")
        sub.add_argument("--json", action="store_true")
        if cmd == "variants":
            sub.add_argument("--look", action="append", choices=config.looks(),
                             help="check a specific kit look, including the active one. Repeat for several.")
        if cmd == "status":
            sub.add_argument("--verify", action="store_true", help="hash local media and check current sources")
            sub.add_argument("--reread", action="store_true",
                             help="with --verify: read every byte again instead of reusing a read Windows shows is still valid")
    a = p.parse_args(argv)
    if getattr(a, "reread", False):
        os.environ["CLAUDE_EDIT_HASH_PROOFS"] = "0"     # file_proof: see what it can and cannot notice
    try:
        if a.command == "init":
            print(json.dumps(create(a), indent=2))
            return 0
        info = inspect_project(a.root, a.id, getattr(a, "verify", False))
        if a.command == "status":
            print(json.dumps(info, indent=2) if a.json else display(info))
        else:
            from edit_impact import report, describe
            result = report(info, a.command, targets=getattr(a, "look", None))
            print(json.dumps(result, indent=2) if a.json else describe(result))
        return 0
    except (ValueError, OSError, KeyError, TypeError, run_state.StateError) as e:
        print(f"Cannot determine project state: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    import timesheet
    timesheet.start()
    sys.exit(main())
