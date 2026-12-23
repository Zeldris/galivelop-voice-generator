# Images and narration

What the repo already has comes first, then real captures. For each content still missing, the user picks one route:

| Route | Images | Narration |
|---|---|---|
| **Local generator** | GVIG (`gvig`) | GVVG (`gvoice`) |
| **You make it** | HTML, CSS, SVG or canvas inside the scene | none: text on screen carries the message |

Recommend *you make it* for type, tables, diagrams, icons and interfaces, and the local generator for a voice, an illustration
or a photographic background. **No request goes to another repo:** the generators run on this computer, and their repos are
never edited.

## Is it here?

- Images: `gvig --help` (older installs: `gimg --help`).
- Narration: `gvoice --help`; if it is not in the `PATH`, `PYTHONPATH=<GVVG folder> python3 -m gvoice --help`, with the folder
  the project note names.

Offer the generator route only when its command answers. If it does not, say so and offer the other route.

## Generate

Same steps in both. The formats of the project file and of an order are in the generator's own `README.md` and `examples/`.

1. **Project:** `project list`. If yours is missing, write its file (`galivelop-images.json` or `galivelop-voices.json`) inside the piece,
   in `media/source/`, and run `project add <folder>`. Do not add orders to a project that belongs to other work.
2. **Order:** one JSON per content, kept in `media/source/`; `order submit <project> <file>`.
   - Image: what is seen, the brand colours in hex, and where the text will go, left clear. No text inside the image.
   - Narration: the exact text, the language and an existing voice. About 2.3 words per second; first and last second silent.
     Without a chosen voice there is no narration: designing one is work of its own, so ask the user.
3. **Queue:** `queue list` first. It is shared and uses the graphics card: if something else is running or waiting, tell the user
   and wait. Then `work`, in the background; it can take minutes per content.
4. **Choose:** `order show`. Look at every image yourself. You cannot hear: give the user the paths of the voice takes and let them
   pick. Then `choose`.
5. **Use:** copy the image to `media/source/` and the voice to `video/voice.wav`. In `sheet.md`: generator, order key and take.
   `check` fails if the voice is longer than the video.

If two rounds do not give a usable result, stop and offer the other route. Never deliver a video with an empty box in it.
