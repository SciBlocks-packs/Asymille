---
name: figure-for-a-journal
description: How to give a figure the size and type of a journal's column (which preset, which format, what to say with it), and what to check in the answer since the picture cannot be seen. Use when the user asks for a figure "for" a journal, a thesis, a slide, or at a given width.
---

# A figure for a journal

A journal fixes three things of a figure: its **width** (a column, a column and
a half, two columns), its **type** (one font, sizes once printed) and its
**format**. A preset sets the first two; you choose the third.

## 1. Which preset

`query_memory` with the publisher or the journal and the column asked for:
"single column Physical Review", "double column Nature", "ACS one column". The
answer lists the presets of that publisher with `forColumn`, `widthMm`,
`heightMm`, the type sizes and a note of the guide. Use the preset's **id**
(`aps-1`, `nature-2`) as `journal`.

- The journal is not among the publishers: say so. If the user gives the
  column's width in millimetres, pass it as `width_mm` (with `thesis` or no
  preset for the type sizes) and say that no preset of that journal exists;
  otherwise the figure is drawn at Asymille's own size (120 × 85 mm).
- The user gives a width that differs from the preset's: `width_mm` wins, and
  you say both numbers.
- Nothing said about columns: single column. Say that you assumed it.
- For a talk: `slide`. For a report or a thesis: `thesis`.

## 2. Which format

| asked for | `format` |
|---|---|
| a figure for a paper, nothing more said | `pdf` — vector, fonts embedded |
| "pixels", "600 dpi", TIFF | `tiff` |
| a slide, a notebook, a web page | `png` |
| to be edited afterwards in Inkscape or Illustrator | `svg` |
| an older workflow that wants EPS | `eps` — no transparency: a confidence band is drawn flat |

## 3. What to say with the figure, every time

`read_result` gives these; pass them on:

- the file, its **size in millimetres**, its format;
- the **reserve of the preset**: its sizes were written from the guides for
  authors and not re-read from the publishers' sites, so the journal's own
  guide is to be checked before submitting. This is not a formality: a preset
  is a starting point;
- any **note** of the application — most often that the font asked for is not
  installed where the figure was made and one of the same metrics stands in
  (Arial → Liberation Sans). The layout is the same; the user may want the
  real font before submitting;
- what is **on** the figure: the data, the fitted curve, their ranges, the
  axis titles. You have not seen it, and you say nothing of how it looks.

## 4. Axis titles

By default an axis is titled with the column's title and unit, as the file
gives them: `Energy (eV)`. Replace one (`x_label`, `y_label`) only when the
user gives the wording, or when the file's title is not one (`col2`). The
markup of Asymille is read: `E_F`, `10^{3}`, `\mu`, `\sigma`.
