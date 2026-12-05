# Director's rule card for AI-generated shots

Paste the section you need into the writer, reviewer or shot-planner prompt. Every rule is one checkable
sentence; breaking any one of them sends the work back. They come from making short films shot by shot
with video models that generate picture and sound together, and from what broke along the way.

## 1. Writer

1. A stranger understands the story in one viewing: no riddles, hint-only plotting or stacked twists.
2. The first 5 seconds show who, where and what is happening, in pictures.
3. End on a clear result, or on a hook that grows out of this episode's result.
4. At most 3 characters, 3 locations and 2 key props.
5. Do not tell the story through screens: phone messages, monitors and notes are never needed to follow the plot.
6. Mute every line of dialogue and the audience should still follow what happened.
7. Every scene says who wants what, who is in the way, and whose choice turns it. Write turns as "who did what".
8. Write feelings as playable actions ("turns the stamped page face down"), never "guilty" or "a complicated look".
9. Every line has a purpose (probing, fighting, dodging). Lines never describe the picture or explain backstory.
10. Skip what generators break: moments of impact, pouring liquid, fine hand work, bodies in contact.
    Write cause, cut, aftermath, and let sound carry the moment.
11. Budget about 2.5 English words (or 4 Chinese characters) per second, plus the pause before the line and
    the reaction after it. If that does not fit in one shot, split the shot.
12. A hook in the first 3 seconds, a small surprise every 15 to 25 seconds, a landing at the end
    (moving, funny, a twist, or an easter egg; pick one).
13. Lines sound like people talking: short, spoken, allowed to trail off. No written prose, no lyrical lines,
    no announcer voice.

## 2. Reviewer (any failure sends it back)

1. Give only the shot list to a model that has not seen the script and ask it to retell the story.
   If it gets the story wrong, rewrite the script, not the prompts.
2. From the first 5 seconds alone you can say who, where and what.
3. Characters at most 3, locations at most 3.
4. No plot point depends on reading a screen or any text.
5. Shot sizes: wide and extreme-wide shots show no faces (empty frame, back to camera, silhouette).
   Faces appear only in medium, close and extreme close shots. Two consecutive shots of the same subject
   differ by a full shot size.
6. Every shot has a sound-design line: the production sound you would hear from this camera position at this
   shot size, which changes when the position, the size or the place changes. Dialogue is written separately.
   No score in the shot (score is added in the edit).
7. In dialogue shots, one person speaks per shot and every other visible face has its lips closed.
8. Every shot says what the audience should feel and whose point of view it is.
9. Character descriptions, wardrobe, location lock and lighting invariants are identical across all shots of a
   scene (the diff is empty).
10. No banned prompt words: `cinematic color grading`, `teal and orange`, `film look`, `sweeping`,
    `dynamic camera`, a bare `zoom in`, `nothing changes`.
11. The generator's native audio is the main track and is never muted or replaced. Production sound follows
    each shot; cuts use J and L cuts so the next shot's sound arrives early or the previous one trails.
    No single ambience bed under the whole film.
12. Loudness measured independently: -14 LUFS integrated, true peak at most -1 dBTP, maximum short-term
    loudness at most -9 LUFS.
13. The last 1.5 seconds of every shot are intact. A transcription matches the script word for word, with no
    repeated lines or false starts. No brightness jump across a cut.
14. Score the content on 8 axes (hook, cause and effect, characters, dialogue, visuals, pacing, faithfulness
    to the brief, genre) with evidence for each. Any axis under half marks sends it back.

## 3. Shot planner

1. Write every shot in this order: what the audience feels, whose point of view, framing and camera position,
   action, light, sound.
2. Wide and extreme-wide shots only establish geography (empty frame, back to camera, silhouette).
   Medium shots play the interaction. Close shots carry motivated reactions and props. Empty shots are welcome.
3. Describe framing by where the frame cuts the body ("chest up, the whole head in frame with a little
   headroom, eyes on the upper third"), never in percentages or centimeters. In dialogue and emotional shots
   the eyes stay in frame: crop hair, never the forehead.
4. In a shot with an expression beat, the face is at least a third of the frame height. Wide shots carry no
   expression, only large body movement.
5. At most 3 beats, 1 main action and 1 person moving per shot; otherwise split the shot.
6. Lock the camera off: write `static, on a tripod, with no camera movement whatsoever`. No push, pull, pan,
   track, crane or zoom; movement comes from the actors, the light, rain or fog. Camera moves are where faces
   deform.
7. Reference images: only the characters and the location in this shot. No location card for close shots.
   Wide shots say `framing consistent with <Picture N>`.
8. Character, wardrobe, location lock and lighting invariants are pasted verbatim from constants. Not one word
   changes between shots.
9. Light is a concrete source, a direction, a contrast ratio and a color temperature. No grading words.
10. Every shot has `Sound design:` first the production sound this position and size really hears (close
    hand sounds, the far street, rain on the glass when the camera is inside the phone box, rain on the road
    and an idling taxi in the wide), then action sounds with the second they happen.
11. Keep the generator's native dialogue: `<Subject 1> (S1), <voice description>, says: "<exact line>"`.
    Emotion and pace go outside the quotes.
12. Outside dialogue, never write say, sentence, word or line. After speaking, write something being done
    (waiting, looking). Silence is a closed mouth doing something.
13. Score goes only in a dedicated music field. If you want none, write `no score`.
14. Put emotional turns into closing eyes, a lowered head, a hand, or a cut. Never "changes from A to B",
    never "nothing changes".
15. Screens are `an even cool white glow`; text and logos are composited later. Every shot carries
    `no subtitles, no on-screen text, no watermark`.
16. Lock the axis: which side of the line the camera is on, and whether each person faces screen-left or
    screen-right.
17. Open on `action already in progress`, never still, then moving, then still.
18. Generate the length you need plus 1.5 seconds of tail (roughcut trims it). Dialogue shots get 2 or 3
    seeds; when the voice comes out broken, change the seed before you change the prompt.
19. Block at low resolution first. Upscale only after framing, blocking and sound are right.
20. One reference image per location, and one per prop that appears in it.
21. Slow the action down: hand things over slowly at chest height, and nothing passes in front of a face
    (a prop swinging past a face leaves a translucent ghost on it).
