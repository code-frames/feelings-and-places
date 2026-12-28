# Feelings and Places

Type what happened, and your own anime character reacts. A free skill for Claude Code, made by Code Frames.

![One sentence, one reaction](previews/someone-ate-her-cake.jpg)

> Someone ate her cake.

Claude picks the feeling and the place. Blender draws a short film, with the character's face, shoulders and hands. There is no AI image or video generator inside.

## What you need

- **Blender 5.0 or newer** (free): https://www.blender.org/download
- **Claude Code**, with a paid Claude plan: https://claude.com/claude-code

Ruri, the girl from the video, is included, so you can start right away.

## Set it up

1. On this page, click **Code**, then **Download ZIP**, and unzip it.
2. Open the unzipped folder. Inside is a folder called `my-character`:

```text
my-character/
  example-character.vrm
  START_HERE.txt
  .claude/skills/feelings-and-places/
```

3. Open Claude Code in the `my-character` folder. In the Claude desktop app: **Code**, then choose that folder.

The skill is already in the right place. The folder `.claude` is hidden on a Mac: press Cmd + Shift + . to see it.

## Make your first reaction

Type what happened:

> Someone ate her cake.

Claude asks before it starts Blender: say yes. After a few minutes your film is in `my-character/out`. It has no sound.

Want to see everything your character can feel?

> Show me all feelings.

![Twenty feelings](previews/feelings.jpg)

## Use your own character

Make one in VRoid Studio (free): https://vroid.com/en/studio. Export it as **VRM** and put the file in the `my-character` folder, next to Ruri. Any file name works. Claude uses yours from then on.

## Three rules for good reactions

1. **Tell what happened, not how to feel.** Not "make her angry", but "someone read her diary".
2. **Give the feeling a place.** Where, what time, what weather.
3. **One change at a time.** "Make it rain. Keep everything else the same."

## Places

An attic room (sunset and evening), a school rooftop, a railway crossing by the sea, a small country station (day and dusk), a shopping street in the rain, shrine steps, and a wisteria wood. You can also use your own picture: wide, empty of people, seen from eye height.

## Good to know

- One character, up to a few feelings and one place per film. The YouTube video shows a bigger project. This Ruri is a lighter version of the one in the video: same girl, same dress, fewer details, and she stays in one spot.
- Ruri and characters from VRoid Studio have the finest faces. Other VRM files work, with simpler faces.
- While it works, Claude looks at pictures of your character to check them.

## License

MIT, see [LICENSE](LICENSE). That covers the skill and its painted places, not Ruri.

Ruri is by Code Frames. You may use her in your own films, also on a channel that earns money, if you name "Code Frames". Please do not change her or share the file somewhere else; link to this page instead. Her file carries the same terms. Your own character belongs to you, under the terms of the tool you made it with.
