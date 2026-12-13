// Optional Claude Code adapter. The main editor can run the same composer directly.
export const meta = {
  name: 'sound-cues-next',
  description: 'Direct and measure sound for the approved picture, including sound-only edits.',
  whenToUse: 'The picture in work/<id>/v2/editorial is approved and needs cues or a sound-only revision',
  phases: [
    { title: 'Sound', detail: 'Choose events and textures, then check-sheet and check-mix before saving' },
  ],
}

const A = args || {}
if (!/^[a-zA-Z0-9_-][a-zA-Z0-9_.-]*$/.test(A.id || '') || (A.style && A.style !== 'editorial')) {
  throw new Error('Sound cues need a local work ID for the editorial kit')
}
if (typeof A.root !== 'string' || !A.root.trim() || /[\r\n"]/.test(A.root)) {
  throw new Error('Pass the local checkout directory as root')
}
const S = A.root.replace(/\\/g, '/')
const H = `${S}/work/${A.id}`
const W = `${H}/v2/editorial`
const T = `${S}/templates/ivory`
const CMD = `python -B "${S}/tools/sound_design.py"`
const DONE = { type: 'object', properties: {
  files: { type: 'array', items: { type: 'string' } }, check_sheet: { type: 'string' }, notes: { type: 'string' },
}, required: ['files', 'check_sheet', 'notes'] }

return await agent(`Work in this checkout only. Chase means the creator running the editor. Read the sound intent in ${H}/RUN.md if present, the action timing in ${W}/plan.json and any current sound.json. Chase's direction and ${S}/.claude/skills/claude-edit/creative/sound-design.md with ${T}/sound.md are the only art direction for this stage. Chase wins every conflict.
${A.note ? `Chase's note follows. ${A.note}` : 'No new special sound was requested.'}
Choose what should feel different and where silence carries the point before opening ${T}/sfx/sfx.json and ${T}/sfx/SOUNDS-LIKE.md. Use only locally available files reported by ${CMD} palette. No music, generated sounds, guessed timings or density targets. Special sounds require his explicit request in requested_by.
Pipe UTF-8 JSON with cues (event_id, name, job and why) into ${CMD} stage "${W}". After staging succeeds, pipe the same JSON into ${CMD} compose "${W}" --write. For a note, read ${CMD} inspect "${W}" first, then supply its base_sha256 and only the edits. Preserve unmentioned cues. Use empty_reason for deliberate silence.
The composer runs check-sheet and check-mix before it writes sound.json. Report its actual checks, all WARN and UNVERIFIED items and anything that still needs a listen. Adjust choices for a failed fit. Stop on stale approval, changed project or missing media. Never change plan, picture, approvals or delivery. Do not run another agent or renderer.`,
  { label: 'sound-cues', phase: 'Sound', schema: DONE })
