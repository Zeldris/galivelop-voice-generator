# The brand sheet

## Where it is

1. The `Brand:` line of the project note.
2. `git ls-files | grep -v '^\.claude/' | grep -iE '(^|/)(marca|brand)\.md$'`: `docs/marca.md` or `docs/brand.md` first. A
   sheet that describes only one interface is not the brand of the project. With none, a brand folder, or this repo's own
   sheet in a folder that keeps several (`docs/marcas/<repo>/`; the others are not yours):

   ```bash
   repo=$(basename -s .git "$(git remote get-url origin 2>/dev/null || git rev-parse --show-toplevel)")
   git ls-files | grep -v '^\.claude/' | grep -iE "(^|/)((marca|brand)/(.*/)?|marcas/$repo/)(hoja|sheet)\.md$"
   ```
3. A sheet of this project kept elsewhere that the note or the README names (for example the one its designers delivered).

Sheets **inherit**: when one says that what it leaves out comes from another (the family's), open that one for each missing
row. The nearest sheet wins. Never fill a row from memory.

## What the video needs

| Row | If no sheet has it |
|---|---|
| Accent: bright, dark (white text on it reads at 4.5:1) | stop and ask |
| Background, surface, ink, second ink, rule | the family's |
| Typefaces: titles, text, data, and their files | the family's |
| Logo or monogram: the file | write the name in the title typeface; do not draw a logo |
| Shapes (corners, shadows, gradients) and motion | the family's |
| Motif: the one thing that moves in every video of this project, and what it stands for | propose one to the user (below) |
| Art: a large illustration or image of the project, the file | the cover on its website; if none, ask for the route in `CONTENTS.md` |
| Voice: person, tone, words to avoid | the family's |
| Forbidden | nothing extra |

## The motif

All the projects of a family share the same presence (`FORMAT.md`, `The look`); **accent, art and motif tell them apart**. The
motif is one physical action that says what the product does and can carry a real figure or fact: bars that rise and sink with
each task's memory, a message that travels from one repo to another, panels that fit together. Not a logo that spins, nor an
ornament. When the sheet has none, propose two or three with a recommendation, and add the chosen one to the sheet as `## Motif`
(in the sheet's language): what it is, what it stands for, what it must not suggest. There is no separate sheet for video.

A rule of the brand about the product's own interface ("animates nothing") holds inside the interface shown; whether it also
binds the camera and the background is a question for the user, once, and its answer goes to the sheet.

## Writing `docs/marca.md` when there is none

One page, with these headings, in the project's language: **name and monogram** (file path), **accent** (table: bright, dark,
use), **themes** (background, ink), **typefaces**, **shapes and motion**, **motif**, **art** (file path), **voice**, **forbidden**, **where it applies**. The first
paragraph names the parent sheet and the rule "what is not here comes from there": copy only what this project changes.
Take the values from what the project already uses (style tokens, installer, icon) or from a sheet already delivered for it;
whatever nobody has decided is a question for the user, with your recommendation, not an invention.
