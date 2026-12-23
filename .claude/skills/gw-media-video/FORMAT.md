# Video piece format

Engine: `scripts/video.mjs check|stills|render <piece>`.

## `video/index.html`

- `<meta name="gw-size" content="1920x1080">` (or `1080x1080`, `1080x1920`); the body has exactly that size.
- `window.video = { duration, poster, seek(t) }`. **`seek(t)` is a pure function of `t`**: no CSS animation, timers,
  `Math.random` or state kept between calls, because frames are drawn out of order by several pages.
- `poster` is the second used as cover, and also as frame 0, so a feed never shows an empty first frame. Choose one
  where the main sentence is fully visible.
- Mark each text the viewer must read with `data-read`: `check` demands about 0.3 s per word of stillness.
- The network is blocked: fonts and images are local files with relative paths, inside `video/`. Copy each font to
  `video/fonts/` with its licence next to it, and version both: a path into another repo breaks the piece on another machine.
- `window.kit` (`scripts/kit.js`): `scenes` (which scene is laid out), `show` (enter and leave), `p` (eased progress),
  `type`, `count`, `clamp`, `out`, `inOut`, and the two that give the look:
  - `camera(t, world, [[from, dur, x, y, width], …])` moves a frame-sized layer so that each rectangle fills the frame in turn.
  - `wipe(t, sel, from, to, { side })` uncovers an element from one side and covers it again.

## What works

- The length of the type, one idea per screen, a new framing as often as `Rhythm per type` in [`TYPES.md`](TYPES.md) says. If
  `check` asks for more time, cut words before adding seconds.
- Titles of 150 px or more and nothing that matters under 40 px on a 1920 canvas: it is watched on a phone.
- Show the real thing (images, terminal output, screens). Data about people or customers is invented and labelled so.
- Give an image box the ratio of its image; `object-fit: cover` cuts logos and mottos baked into it.

## The look

Approved by the user on the reference piece the project note names, if any. The same for every project; the brand changes its skin.

1. **Fill the frame.** The project's art covers it from second 0. A title over an empty background with a box under it is the
   look to avoid.
2. **One world, one camera.** Art, screen and motif share a layer; `camera` goes into the screen, to the line that matters, and
   back out. Changes of framing are camera moves or a `wipe` in the accent, not dry cuts. No spins or shakes.
3. **The real thing, close.** A terminal or screen is cropped to the 4 to 8 rows that matter. Never crop a word in half.
4. **The motif carries the fact.** Real values become shapes, at scale, next to the real output. When the product does not draw
   them, a note on screen says so.
5. **Few words.** Three or four titles of 2 to 5 words on slabs of the accent, plus the closing. Text to be read stays outside
   the layer the camera moves, or the camera stops.
6. **Something moves every 2 to 5 s**, and each move means something: appears, is measured, ends.
7. **Close on a large plane of the accent** with logo, name, one line and the address, still for 3 s.

Detailed art weighs more (about 10 MB for 25 s), and some networks compress hard: look at the video once uploaded.

## `video/score.mjs`

`export default (track, duration) => { … }`, with the methods of `scripts/synth.mjs` (`pad`, `pluck`, `bass`, `kick`,
`hat`, `snap`, `tick`, `room`, `fade`). It is synthesised, so there is no music licence to clear. Pick a tempo and put
cuts and hits on its beats; end with `fade`.

## Narration (optional)

`video/voice.wav` (or `.flac`, `.ogg`, `.mp3`) starts at second 0 and is mixed over the music, which drops while it speaks.
`check` fails if it is longer than the video. The video must still be understood without sound: what the voice says is also
on screen, shorter.

## Files

Versioned: `sheet.md`, `share.md`, `video/index.html`, `video/score.mjs`, `video/fonts/` with the licences, the images and
narration it uses, and `media/poster.jpg`. An `internal` piece has no `share.md`.
Not versioned, by `.gitignore` before the first render: `video/work/` and `media/video.mp4`, which `render` makes again. It
replaces `media/` only when the new video is complete.
