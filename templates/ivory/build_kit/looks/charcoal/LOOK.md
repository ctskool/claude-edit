# Charcoal, for shorts

Charcoal is the default for new Shorts in the Ivory kit. It adapts Chase's long-form YouTube look to the split-screen short. [Chase, 2026-11-10: "couldn't we say that's now one of our styles? Because it did a good job of that."]

Everything in `templates/ivory/LIGHT.md` still holds: the hard rules, the three layouts, the frame bands, the chip's timing, the defect list. Only the look below changes. LIGHT's "no near-black" line does not apply to this look.

## Turn it on

For a new Short, copy `look` and `look_source` from `run.json` into `plan.json`. Charcoal's source is `default` or `request`. Record his words in `RUN.md`. For a later change follow [short build](../../../../../.claude/skills/claude-edit/short-build.md). `build.py` layers `look.css` over the kit and remaps Ivory's literal colors through `look.json`. Preserve the Ivory fallback on older plans without a `look`.

## The look

- **Ground** `#1a1917`, no grid. **Text** `#ebe8e0`, secondary and labels `#aaa69d`, faint `#77736a`.
- **One orange**: `#ff6a3d` as a fill, `#ff7a50` as text. Only on the one thing that matters in the scene.
- **Type**: Hanken Grotesk 600 for headlines and big numbers, upright, with the one accent word in orange. Geist Mono for everything else.
- **Shapes** use square corners. Cards are `#141312` with a 1.5 px hairline `#423f3b` and no shadow. A document capture can keep its light background inside a hairline. Chase's own screen fills the split top edge to edge at 1080×960, with no frame, ground band, label or decoration.
- **Caption chip**: light (`#ebe8e0`) with dark text, square, Geist Mono 600. An accent word is an orange block with near-black text.
- **Counter**: the same strip, as a row of square boxes that fill orange.
- **Ground band** for graphic scenes. Place `{ground("<prefix>")}` as the split scene root's first child or `{ground("<prefix>", True)}` on a takeover. Drift the ASCII terrain on the video's clock using one line in the scene block.

```js
tl.fromTo("#<prefix>-gr", { x: -(start * 6.667) }, { x: -(end * 6.667), duration: end - start, ease: "none", immediateRender: false }, A(start));
```

  Write the two x values and the duration as plain numbers.

## What to watch

- **Geist Mono is wider than Inter.** A label sized for ivory can overflow its card. Run `geometry.py` and fix every text overflow; on the test two labels had to shrink (52 to 42 px, 40 to 34 px).
- **Write colours through the variables** (`var(--clay)`, `var(--ink)`, `var(--card)`). The remap catches ivory's own literals; it cannot catch a new one.
- **Keep recorded colors intact.** Document captures can stay light as in the long-form look.
- **Never draw this look, or any look, as a choice the viewer can pick unless it ships.**

## His calls still open

- The light chip (the long-form has no captions to copy).
- The counter's shape.
- Where the ground band sits in split.
