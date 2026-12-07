# Player's Handbook, A4 edition

The Fantasy Crux 2.0 Player's Handbook as a 40-page A4 book in two columns, laid out
with DesignCraft in the same style as the adventure booklet. **Status: v03 draft for review.**

- [Reading PDF](output/pdf/players-handbook-a4-v03.pdf) (images compressed, about 18 MB).
  The print master (PDF/X-4, about 190 MB) is rebuilt with `build.py --pdf` and is not committed.

| Pages | Chapter                                                               |
| ----: | --------------------------------------------------------------------- |
|   1–2 | Cover, welcome, contents                                              |
|   3–5 | One: How to Play (tests, grades, Bonus and Penalty dice, Hero Points) |
|   6–9 | Two: Create a Character (ten steps and a worked example)              |
| 10–14 | Three: Combat                                                         |
| 15–16 | Four: Wounds and Healing                                              |
| 17–19 | Five: Adventuring                                                     |
| 20–23 | Six: Equipment (weapons, armour, gear, animals, food and lodging)     |
| 24–28 | Seven: Improvement and Talents                                        |
| 29–38 | Eight: Shaping Magic                                                  |
|    39 | Open Game License                                                     |
|    40 | Back page art                                                         |

## How it differs from the retired A5 handbook

- No one-concept-per-page rule: chapters flow in two columns, each opening on a banner.
- Text is shorter than the website (about 19,800 words against about 40,000). Wording only: no mechanic changed.
  v02 adds what players use at the table and v01 left out: the gear, animal, transport, food and
  lodging price lists, light burn times, the non-human random-roll dice, the Alchemist and Poisoner
  brewing cost, and in Shaping the Backlash table, Form and Technique limits, the rules for every
  Shaping, ward classes, conjured-being and calling tables, Paths, Fate and illusion detail. It
  also fixes the burning-room fire damage (2D6) and the free Trick (Magnitude 0, as on the website).
  Where the A5 text had left out a rule that the website rules have (second grappling limb,
  weapon Parry against a grapple, Intimidate modifiers, wind and prone ranged modifiers,
  mounted combat, darkness in melee), this edition follows the website.
- Every rule picture is a diagram drawn from the rule text (`build/diagrams.py`), so the
  numbers in pictures and text always agree. Illustrations come from the Vivid Ink art library
  and carry captions that state the rule they show.
- Art edge rule, as in the adventure: crisp only where it bleeds off the trim, faded wherever
  it meets text or paper.

## Art placement (v03)

Illustrations come from the library in `available-images/` (see the art catalogue), prepared by
`build/art.py`:

- **In-text art** sits in the column flow next to the rule it shows, so it moves with its text:
  `{{art:name}}` in a chapter file, with the image number, kind and size under `art` in `book.json`.
  `vignette` fades on all sides; `cutout` keys the black studio background out of an object spot
  so the object stands on the paper.
- **Centre pieces**: an oval vignette straddling the gutter in the middle of a text page, with
  both columns wrapping round it (`images` entries with `"x": "center"` and a `lib` spec).
- **Bottom plates**: the last page of each chapter ends with balanced columns, and `build.py`
  measures where the text stops and fills the rest with a plate (`plate` in `book.json`) that bleeds
  off the foot and both sides and fades only where it meets the text.
- Chapter banners and the cover are unchanged. The licence has no art so it fits one page.

## Sources

- `content/*.md`: the chapters. Markers: `{{fig:name}}` places a diagram, `{{contents}}` the
  contents table, `{{panel:name}} … {{/panel}}` a full-width block (the weapon tables) placed
  where `book.json` says, and `*cost · prerequisite · type*` lines become Talent headers.
- `build/book.json`: per chapter, the banner, title, floats with captions and panels.
- `diagrams/`: SVG diagrams, their PNG renders and alt text.

## Build

Needs pandoc, Python 3 with Pillow, numpy and pypdf, Node with Playwright, the DesignCraft CLI
(`$DESIGNCRAFT`, default `~/dc/target/release/designcraft-cli`) and the fonts EB Garamond,
Cinzel, Cinzel Decorative and IM FELL English SC.

```sh
cd build
python3 prep_art.py                      # page textures and banners -> build/img/ (library art is made by build.py)
python3 diagrams.py && node render_diagrams.mjs 5   # diagrams -> ../diagrams/
python3 build.py                         # lay out every chapter (or: build.py ch3 ch4)
python3 render.py 0.8                    # page and spread previews -> build/work/
python3 build.py --pdf                   # PDF/X-4 master -> build/work/handbook-full.pdf
python3 shrink.py work/handbook-full.pdf ../output/pdf/players-handbook-a4-v03.pdf 1100 72
```

Run `build.py` twice after page counts change: the contents table reads the page numbers
of the previous run.
