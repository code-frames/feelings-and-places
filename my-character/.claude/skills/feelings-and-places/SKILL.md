---
name: feelings-and-places
description: Turns one sentence about what happened ("Someone ate his cake.") into a short anime film of the user's own VRM character, who reacts with face, shoulders and hands in a painted place. Use it whenever the user tells what happens to their character, asks for a feeling, a reaction or a place, or wants to see their VRoid or VRM character come alive.
---

# Feelings and places

The user types what happened. You decide what the character feels and where it happens, write that down in one small file, and Blender draws the film. The user never has to name a feeling, open Blender or write code.

## What you need

- **Blender 5.0 or newer** (free, blender.org). Find it yourself:
  - Windows: `C:\Program Files\Blender Foundation\Blender *\blender.exe`
  - macOS: `/Applications/Blender.app/Contents/MacOS/Blender`
  - Linux: `blender`
  - Several versions? Take the newest.
  - Not there? Say so in one sentence, give the link, and stop.
- **One `.vrm` file** in the project folder (from VRoid Studio: Export as VRM). The skill reads it without an add-on. `example-character.vrm` is Ruri, a ready-made one by Code Frames, to try the skill with: use it only when there is no other `.vrm`, and say in half a sentence that the user can add their own. No file at all? Say how to make one, and stop. Several of the user's own? Use the one the user means, or ask.

Nothing else. No Python packages, no internet, no keys.

## From sentence to film

1. **Think like the character.** What happened, seen from their side? A good reaction has a change in it: how they were a moment before, the first instant, then what stays. Two or three feelings, 1 to 2.5 seconds each. The first one needs about 0.4 seconds to appear, so give it a little more.
   "The last train left without her." → curious → surprised → sad.
2. **Pick the place** that makes the feeling stronger, and use what the user says about where, when and weather. A goodbye is sadder on a station at dusk. If the user names no place and nothing in the sentence points to one, stay on the `rooftop`: in clear daylight the face is easiest to read. Offer another place afterwards.
3. **Write `scenes/<short-name>.json`** in the project folder.
4. **Draw one still first**, look at it with your own eyes, and fix what is off. It shows the last feeling:
   `"<blender>" -b --factory-startup --python "<this skill>/make.py" -- scenes/<name>.json --still`
5. **Then the film:** the same line without `--still`. It takes about one minute, on a slow computer a few. Then look at `check.png` beside the film: sixteen moments on one page, so you see the movement too.
6. **Tell the user** in one or two plain sentences what the character feels and why, and where the film is: `out/<name>/film.mp4` (it has no sound). Then offer one single change they could try.

First time with a new character? Draw the sheet of all feelings, look at it, and show it to the user:
`"<blender>" -b --factory-startup --python "<this skill>/make.py" -- my-character.vrm`
It is saved as `out/feelings_sheet.png`. Add `--close` for faces only.

## The scene file

```json
{
  "happened": "The last train left without her.",
  "character": "my-character.vrm",
  "place": "station_dusk",
  "framing": "waist",
  "feelings": [
    {"feel": "curious", "seconds": 1.1, "arms": "rest"},
    {"feel": "surprised", "seconds": 1.4, "look": "left"},
    {"feel": "sad", "seconds": 1.8}
  ]
}
```

| Key | What it does | If left out |
|---|---|---|
| `feelings` | list of `feel`, `seconds`, and if you like `arms` (other arms than usual) and `look` (`us`, `down`, `up`, `left`, `right`: `down` is good for something lost, dropped or eaten) | needed |
| `character` | the VRM file, seen from the scene file or the project folder | the user's own `.vrm`, else the example character |
| `place` | a name from the list below, or the path of the user's own picture | `rooftop` |
| `framing` | `full`, `mid`, `waist`, `bust`. Feelings read best in `waist` and `bust` | `waist` |
| `side` | `left`, `right`, `middle`: where the character stands | what suits the place |
| `air` | `none`, `rain`, `snow`, `petals`, `leaves`, `dust`, `fireflies` | what suits the place |
| `light` | only for an own picture: `day`, `shade`, `sunset`, `dusk`, `night`, `lamp` | `day` |
| `turn` | degrees the character is seen from the side. Keep it between -20 and 20 | 14 |
| `wind` | `[sideways, back, up]`, about 0 to 2 | what suits the place |
| `push` | how far the camera moves in. 0 is a still camera | 0.035 |
| `still` | which feeling the still shows, counted from 0 | the last one |
| `keep_drawings` | `true` keeps every single drawing with a see-through background | `false` |
| `name` | name of the folder in `out` | name of the scene file |

## Feelings

| Feeling | When |
|---|---|
| `neutral` | nothing has happened yet |
| `happy` | good news, a present, a friend arrives |
| `laugh` | a joke, something silly |
| `soft smile` | something kind, a quiet nice moment |
| `smirk` | a clever plan, winning a bet |
| `wink` | a secret, a promise, a joke shared with us |
| `relieved` | it was nothing bad after all |
| `curious` | a strange sound, an unknown box, a question |
| `shy` | a compliment, a crush |
| `embarrassed` | somebody saw it, said the wrong thing |
| `surprised` | something suddenly appears or is gone |
| `scared` | a ghost, a storm, a spider |
| `worried` | somebody is late, a lost key |
| `sad` | a goodbye, something is broken or gone |
| `crying` | it is too much |
| `tired` | homework, a long day, no sleep |
| `annoyed` | again, somebody touched it, waiting too long |
| `angry` | somebody did it on purpose |
| `furious` | that was the last straw |
| `determined` | a decision, now or never |

Each one moves the brows first, then eyes, mouth, head, and the shoulders and hands last. That order is what makes it look alive, so do not animate it differently.

**Arms** for `arms`: `rest`, `clasp`, `heart`, `both_heart`, `open`, `talk`, `hip`, `one_hip`, `chin`, `fists`, `fist_up`, `cheer`, `guard`, `cheeks`, `head`, `wave`, `point`.

The numbers live in `feelings/feelings.json`. If the user wants a feeling that is not there, copy the closest one, give it a new name and change a few numbers. Draw it on the sheet to check: add its name after the `.vrm` file.

## Places

| Place | What it is |
|---|---|
| `loft_sunset` | a cosy attic room at sunset: round window, bookshelf, table with a tea cup, red carpet |
| `loft_evening` | the same attic room in the evening, lamp and string lights on |
| `rooftop` | a school roof on a bright day: fence, laundry, flowers, big clouds |
| `crossing` | a railway crossing by the sea at noon, a train goes past |
| `station_day` | a tiny country station by day: rails, mountains, fields |
| `station_dusk` | the same station at dusk, purple sky, the lamp is on |
| `rain_street` | a shopping street at night in the rain, warm windows, wet road |
| `shrine` | stone steps up to a small shrine in a green wood |
| `wisteria` | a quiet wood full of blue wisteria and flowers, beams of light |

**Weather:** `air` falls over the whole picture. The two attic rooms are indoors: no rain, snow, petals or leaves there. When the user wants rain, keep the outdoor place you already have and add `air`: it turns grey by itself. For a new scene in the rain, `rain_street` is made for it.

The place the user wants is not there? Say so, then offer the closest one with other `air`, or their own picture. An own picture works best when it is wide (16:9), empty of people, and seen from eye height.

## Three rules for good reactions

1. **Tell what happened, not how to feel.** If the user only says "make him angry", ask what happened, or make up a small reason and say so.
2. **Give the feeling a place.** Where, when, weather.
3. **One change at a time.** When the user asks for a change, copy the scene file under a new name, so the first film stays, change that one thing and keep the rest exactly as it was. When the place changes, write the old `side` into the file if the user wants the character to stay where it was. If a change needs a second one to make sense (rain in an attic room), say so in one sentence.

## When something looks wrong

- **Face hidden by hair:** use another feeling or `turn` with the other sign. Never edit the user's `.vrm`.
- **A hand goes through the body:** choose other `arms`. Wide clothes need `rest`, `hip` or `open`.
- **"No VRM data inside":** the file was exported as something else. Export again as VRM.
- **The user is asked for permission:** Claude Code asks before it runs Blender. Tell the user beforehand, in half a sentence, that this is normal.
- **Anything else:** read the last lines Blender printed. They say in words what is missing.

Characters from VRoid Studio have the finest faces. Other VRM characters work with the standard VRM expressions, which are simpler.
