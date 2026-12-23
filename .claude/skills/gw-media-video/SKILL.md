---
name: gw-media-video
description: "Make one short, unpublished video about a project with its own brand: presentation, workshop, release, demo, figure, commercial, brand or internal. Use when the user asks for a video of a repo, a product, a version or a feature, for social networks, a website or the team."
license: MIT
compatibility: "Needs Node 20+, ffmpeg and Playwright with Chromium. Images and narration can be generated locally with gvig and gvoice, when installed."
metadata:
  version: "0.3.1"
  source: "Galivelop workshop; the short-video method is adapted from brag by Shunit Haviv Hakimi (https://github.com/latent-spaces/brag, MIT); see CREDITS.md"
---

# gw-media-video

You make **one piece**: a video, its cover and a share text. Nothing is published: the user decides where it goes.

## 1. Read the project

- **Project note**, `.claude/gw/gw-media-video.md`, if it exists: folder of the pieces (`docs/media` without it), delivery
  folder, Playwright folder, and what may never appear on screen.
- **Brand.** Find the project's brand sheet and what it inherits, as [`BRAND.md`](BRAND.md) says, and copy its values into
  `sheet.md`, `## Brand`, each with its path. **The brand sheet wins over any example or taste of yours.**
- **No brand sheet:** tell the user and recommend writing `docs/marca.md` first (`BRAND.md` has its shape). If they prefer to
  go on, use the family's sheet the note names, and say in `sheet.md` that the brand is borrowed.
- **Material:** what is published, recent versions, records and measurements. Another repo is read through a subagent that
  returns quotes with paths.

Done when you can name the brand sheet, its motif and its art, and three topics with a source each.

## 2. Ask the user

Ask in two rounds, because the second depends on the first. Each question carries **your recommendation first, marked as
such, and its reason in half a line**. Skip a question only if the user's request already answers it.

1. **Topic:** 2 to 4 topics from step 1. **Type:** show the table of [`TYPES.md`](TYPES.md) (type, use, length, destination)
   in the user's language, then offer the recommended type and the closest ones; any type of the table is a valid answer.
2. **Length:** a figure in seconds inside the type's range, and one shorter or longer. **Contents:** the list of what the
   video needs, each marked `have it` (path) or missing. For each missing one, ask the route: **generate it here with
   GVIG (images) or GVVG (narration), or you make it**. Recommend a route for each, and the least that tells the story.

With nobody to answer, take the recommendations, without generators, and write them in `sheet.md` as such.
Done when `sheet.md` has topic, type, length, size and contents, with who chose each.

## 3. Get the contents

By the route the user picked for each: see [`CONTENTS.md`](CONTENTS.md). Never replace a missing content with something that looks like it.

## 4. Make it

Piece folder: `<dir>/YYYY-MM-DD/NN-<topic>/`, with the files of [`FORMAT.md`](FORMAT.md).

1. **Facts, `sheet.md`.** Every sentence and figure on screen is a row of `## Verified facts` with its source (path and
   commit). Except for `internal`, material is already public or cleared by the user. Done when no claim lacks a row.
2. **Scenes, `video/index.html`, and score, `video/score.mjs`**, in the shape of the chosen type and the look of
   [`FORMAT.md`](FORMAT.md), `The look`. Done when every fact shown is in the sheet, every colour, typeface and logo comes from
   `## Brand`, and the motif carries the main fact.
3. **Check.** `node .claude/skills/gw-media-video/scripts/video.mjs check <piece>` prints `check OK`, and you have looked at
   `stills <piece> <seconds,...>` with one time inside every scene and one inside every transition. `check` cannot see a
   crop that eats a logo or a row, a text covered by another element, text too small for a phone, or a dull frame: look for
   those.
4. **Render.** Before the first one, the project's `.gitignore` has `<dir>/**/video/work/` and `<dir>/**/media/video.mp4`; add
   what is missing. `video.mjs render <piece>` writes `media/video.mp4` and `media/poster.jpg`. Look at the cover and at three
   frames taken from the `.mp4` itself. Done when both match the stills.
   The piece keeps its own closing (`FORMAT.md`, `The look`, 7), but carries no card of the parent company before or after it:
   if the note names who adds one, it goes over the finished video.
5. **Share text, `share.md`.** One plain post, from the sheet only, and a description of the video for people who cannot
   see it. A `commercial` ends with the same single action as the video. An `internal` video has no `share.md`.
6. **Deliver.** Copy the video and cover to the delivery folder of the note, without replacing an existing file; an
   `internal` one stays in its piece folder, never in a public delivery folder. Tell the
   user the absolute paths, the length, the type, and what you could not judge (you cannot hear the music or the voice).
