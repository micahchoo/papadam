# Where everything lives

The app must stay easy when features are added. A new feature gets a place from this
page. If it has no place, change this page first, not the menu.

## What people come to do

1. Hear something. 2. Record something. 3. Answer what they heard. 4. Find it again.
5. Keepers: look after a collection. 6. Site team: keep the archive running.
Work 1 to 3 must be one touch away from every page. Work 5 and 6 never stand in its way.

## Five places

| Place | Holds | Does not hold |
|---|---|---|
| Home | Go on listening, the newest in my collections, my collections | Tools, posters |
| Explore | One search for everything; collections, exhibits | A second search |
| Record | One big button, and the collection it goes to | Fields before the recording |
| For you | Answers and requests that wait for this person | Favourites |
| Me | My lists and favourites, my notes, account, this phone; for the site team: this archive | Settings of one collection |

On a phone these five are a bar at the bottom; on a wide screen they are at the top.
A visitor sees Home, Explore and Log in.

## Limits (tests hold them)

- At most five places in the bar.
- A collection: name, play, record; then at most three parts: Listen, Things, To do.
  Everything for keepers is behind one "Look after" page.
- A recording: name and speaker, player, answer. Then at most three parts: Notes, Words,
  About. Tools are behind one "More" button.
- One filled button on a screen. The rest is quiet.
- A part with nothing in it, for this person, is not shown. A person never sees a tool
  that they may not use.

## Look

- Letters of the phone itself: no download, and good Indian scripts.
- Surfaces instead of lines: a soft page, white cards, round corners.
- The colour of the archive marks what can be done, nothing else.
- Every recording has a picture: its cover, or a pattern in the colour of its collection.
- Classes `btn`, `btn-main`, `btn-quiet`, `card`, `field`, `chip` in `ui/src/app.css`. A page
  does not draw its own button.

## Four concepts, not twenty-two features

| Concept | What it is | Ideas in it |
|---|---|---|
| Thing | One page with a name, a picture and recordings | 114 dictionary, 163 object, 177 recipe |
| To do | One open item with a person, a day and proof | 151 meeting, 153 problem |
| List | Recordings in an order | 187 playlist, 158 radio programme (a list saved as one sound) |
| Choose | Pick several recordings, then act once | 169 change many, 152 evidence, add to a list |

## The place of each idea

| Idea | Place |
|---|---|
| 104 WhatsApp, 105 Telegram | Me > This archive: connect. Arrivals wait in Collection > Look after |
| 112 Who speaks now | The recorder, while it records |
| 114, 163, 177 | Collection > Things |
| 117 Careful retelling, 121 Spoken translation | Recording > Words; the choice of voice is in the player |
| 120 Receipt, 167 How to cite | Recording > More |
| 123 Language of a recording | The edit form; the lines under the name; a filter in Search |
| 130 The app's own words | Me > Language |
| 151, 153 | Collection > To do |
| 152, 169 | Collection > Look after > Choose |
| 158, 187 | Me > My lists |
| 173 What did she say? | A kind of note, beside the other notes |
| 191 Many archives | `scripts/archives.sh` on the server. No screen: an archive must not know its neighbours |
| 192 Supporting view | Me > This archive gives the link; Me > Archives I help shows the numbers |
| 194 Safer login | Me > Account |

## A note at a moment

The most important act after listening. It must never need more than: touch, write, add.

- The time is filled in from the place where the person listens, and starts 5 seconds earlier,
  because people react after they hear something (`partAround` in `ui/src/lib/note-time.ts`).
- Drawing over the sound marks a part. The voice and the writing both use it.
- There is one field for time, `PartField.svelte`. The old setting `time_range_input` with its three
  ways has no effect in the screens any more.
