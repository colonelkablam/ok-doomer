# OK Doomer: game design

The setting, cast and content. Engine and code design live in `DESIGN.md`.
Status markers: **[built]** exists in the game, **[planned]** is design only.

## Setting

**When**: 1983–1991. Beige PCs with green-screen and amber CRTs, dot-matrix
printers, fax machines going mainstream, cubicle farms, shoulder pads, ashtrays
on desks being quietly removed. Ends before Windows 95, email and the
internet. The baby boomers (born 1946–64) are 19–45 and running the place.

**Where**: one corporate office block, climbed floor by floor. Each map is a
floor; the exit is the lift or the stairwell. You start in the ground-floor
lobby and finish in the penthouse boardroom (a basement may come later: see
Game loop).

**Tone**: deadpan office comedy played straight as a shooter. Nothing is gory:
enemies break, spark, jam, or storm off.

The climb (decided 20 Dec 2026): the ground floor, made by hand; floors
1-10 generated, fresh each run (only 1-2 while in development); floor
11, the boardroom, made by hand, where the CEO is. Every floor has a
small boss of its own, a head of department (Enemies). The themes below
are the generator's, roughly in order up the building (a suggestion: the
floors they fall on aren't fixed):

| Floor | Theme | New things introduced |
|---|---|---|
| B1 | Mailroom and post | Staplers, photocopiers |
| G | Two-storey glazed entrance lobby: main doors, reception desk, stairs up to a railed balcony | Swivel chairs, water coolers |
| 1 | Open-plan sales floor | Middle managers |
| 2 | Accounts (all filing cabinets) [built], in a power cut | Fax swarms (milestone 8: no new enemies in the generator's) |
| 3 | IT and the server room | Haywire mainframe terminals |
| 4 | HR and meeting rooms | HR reps, flip charts |
| 5 | Executive floor, wood panelling | |
| 11 | Penthouse boardroom (made) | The CEO (final boss) |

Rooms on a floor. Every office floor has the same bones, so the loop and
the player's bearings carry from floor to floor; the theme fills the rest:

- **Lift lobby**: where you arrive and leave (later a stairwell too).
- **Circulation**: corridors at least two cells wide (LEVELS.md), joining
  everything; a long one is a sightline to fight along.
- **The floor's work area**: open plan, accounts, the server hall... (the
  theme in the table above). The bulk of the floor and most of the fights.
- **The locked rooms of the loop**: whoever holds the pass (the boss, the
  head of department) and the room it opens (the plant room on the ground
  floor; on later floors whatever blocks the way up).
- **A break area**: a lounge or kitchenette with a water cooler and
  vending machine (the health dispensers), somewhere to regroup. Sofas.
- **Washrooms**: Gents and Ladies, side by side off a corridor.
- **Smaller rooms that give a floor its life**: offices, a meeting room,
  a secretary's office, stores.

The ground floor has them all: the lobby, the open plan, an office, the
washrooms (GTS, LDS), the corridor, the secretary's and the boss's
offices, the lounge, the meeting room and the plant room (servers, and the
switch room).

## Game loop

Each floor is a short puzzle-and-fight route: find passes, open the way to
the plant room, restore power, take the lift up. The team shares passes and
power, so in co-op anyone can do each step.

The ground floor (`maps/office.map`, 32 x 24, made by hand) [built] is
the game's first level: you learn the moves on it, get the power on and
start the climb. Its plan:

```
+---------+------------------+--------+
|  LOBBY  |    OPEN PLAN     | OFFICE |
|         |    four pods     +---+----+
|reception=  blue door       |GTS|LDS |
|  lifts  |                  |   |    |
+---------+---| |------| |---+| |+| |-+
|SECRETARY=  CORRIDOR, two cells wide |
|         |                           |
+---| |---+---|  |---+--| |--+-|red|--+
|  BOSS   | LOUNGE   |MEETING|SERVERS |
|red pass | vending  | table +--| |---+
|         | cooler   |       |SWITCH: |
|         | sofas    |       |breaker |
+---------+----------+-------+--------+
```

1. Start in the lobby on emergency lighting: the ceiling panels are dead,
   only the green EXIT signs over the main doors glow, each with a dim pool
   of light round it (they mark the way through); the "Boomer Industries"
   sign is dark, the lifts are dead.
2. The **staff (blue) pass** lies on the reception desk. It opens the sliding
   glass doors into the open-plan office. You start unarmed (decided 20 Dec
   2026: a build-up), as the Newb: fists.
3. Through the open plan (two Drones, apart, so you meet them one at a
   time) to the corridor. The secretary's office at the corridor's west
   end: the **staple gun** on her desk (22 Dec 2026: before, it was
   behind the green pass, and the mop in the gents; the mop's a class's
   now, and fists alone against the Manager are ten punches). Through it
   the boss's office: a **Middle Manager**, who carries the **stationery
   (green) pass** and drops it when it dies.
3a. Back up to the east office off the open plan: its back door (green,
   a STORE plate) opens into the **store cupboard** [built 22 Dec 2026],
   where you **choose your class**: on its back wall, each in its own
   spotlight (on a battery, so lit in the dark), the **mop** under a
   CARETAKER label and the **keyboard** under IT GUY, either side of the
   way in. Take one and you're that class for the run ("You're the
   Caretaker now", a little fanfare); the other's then not yours. Three
   boxes of staples on the filing cabinets, and the **facilities (red)
   pass** on the south wall's (moved from the boss's desk 21 Dec 2026,
   so the passes are a chain: each behind the last).
3b. The facilities pass opens the plant room's door at the corridor's east
   end.
4. Past the dark servers, round into the switch room: throw the **main
   breaker** (use, E; its red lamp blinks until you do, then shows green):
   the power comes back, the servers' lamps start blinking.
   On the way back the lounge's vending machine is lit and working. The lights come on, the sign lights up, the lifts get power.
5. **Call a lift** (E at the button by its doors). Its car is down at B3:
   it comes up a floor every 1.2 s, the indicator over the doors counting
   (B3, B2, B1, G, an arrow the way it's going), and opens when it arrives.
   The doors stay open (it's a lift, not an automatic door). Step in and
   press E (the car's panel) to shut them, or again to open them; they
   won't shut on anyone standing in them. Once every player is in a car
   with its doors shut, it rides up: the panel's display counts G to 1,
   and floor 1 loads with the team in its lift, the doors opening after a
   moment. Health and coffee come with you; passes don't (each floor has
   its own).

Floor 1, the sales floor (`maps/floor1.map`) [built], a simple second
floor: arrive in the lift lobby; the sales floor (four pods) and the sales
manager's office north of a corridor, a break room (vending machine,
cooler, sofa) south, and at the corridor's east end the **sales conference
room** (11 x 15, open to the corridor: four pillars, a boardroom table,
the boss's PC, a clinical bin, a cooler, a vending machine, coffee), the
boss's (23 Dec 2026; the break room, 11 x 4, was too cramped, the user
found in play). The power's already on. The lifts are an executive
floor's: locked (gold), so going on up needs the **executive (gold) pass**,
which the **Sales Manager** holds, in the conference room; the **facilities
(red) pass**, on a sales desk, opens the manager's office. Four Middle
Managers (co-op): two on the sales floor, one at the break room's door,
one in the manager's office; and three Drones with the boss. Coffee on six sales desks and water coolers in
the lift lobby and the corridor, for testing the boss (the user: more
coffee and health; the floor will be generated).
Ride up and it's "FLOOR 1 COMPLETE" (more floors to come).

Planned, roughly in order [planned]:

- **Lift music** [planned], and a ding as the doors open [built: on the
  car's arrival; DESIGN.md, Sound].
- **A start screen** [built]: the title, single player, host a game, join
  one (found on the LAN, or an address), your name (DESIGN.md,
  Networking). Single player and host each ask which mode: **campaign**
  [built] or **deathmatch** [built: the arena]. Joining takes the mode of the game joined: the games found
  are listed under a heading for each mode (CAMPAIGN, each game with the
  floor it's on; DEATHMATCH, with its map; OTHER VERSIONS, those that
  can't be joined until one side updates).
- **Two modes**:
  - **Campaign** (the code's `coop`) [built, growing]: the building, floor
    by floor, as designed here (Game loop above; DESIGN.md, Runs).
  - **Deathmatch** [built, growing]: one floor, every player for
    themselves; pickups come back (Pickups). For now a hand-made arena,
    "Open Plan" (`maps/arena.map`: an open-plan office with a balcony to
    shoot down from, desk pods and a counter for cover; through a door
    off its east side a back corridor, the staff mess room with the
    vending machine and coffee, and the WC; a narrow way from the
    balcony's east end steps down into the mess room, so it all loops); later a random
    map (from the generator, LEVELS.md).
    Single-player deathmatch is against bots [built]: office workers of the
    1980s and '90s (Gary, Sharon, Trevor, Tracey, Nigel...), up to five,
    chosen on the menu; they arm themselves and fight (DESIGN.md, Combat).
    Rounds [built]: first to 10 frags wins; "ANN WINS" across the middle
    and the scoreboard for 8 s (nobody moves), then a fresh round: frags
    to nothing, everyone back with only their fists, every pickup back.
    The scoreboard [built]: F2, a small list top right, best first, you
    marked; you can play with it up.
- **Later floors** reuse the loop with variations: a stairwell as an
  alternative exit, a different blocker (a jammed lift, a fire door).
- **Enemies** on the route (see Enemies), so the passes and breaker are
  fought for, not just collected.
- **A boss on each floor** [planned, decided 20 Dec 2026]: a head of
  department who holds the floor's lift pass; beat them to go up
  (Enemies, The Boss).
- **Choosing your class on the first floor** [being built, 22 Dec 2026:
  in the store cupboard, by taking the mop or the keyboard (Player
  characters, "Building the two classes"); the rest of this is the older
  idea]:
  the first floor as a staging area: go to different parts of the office
  and pick up a class's defining weapon to become it (the IT Guy's
  floppies in the server room, the Caretaker's mop in the plant room,
  the Tea Trolley in the lounge, say). It changes the ground floor's role
  (a puzzle today: passes, the breaker); runs start from it by lift
  (DESIGN.md, Runs). The dead come back at the lift lobby of the floor
  they're on, not here.
- **Where you start** (open, revisit): the game starts in the ground-floor
  lobby for now. The basement mailroom (B1 in the floor order below) is
  undecided: maybe added later, e.g. reached by taking the lift down.

## The automap [built]

Press **Tab** to show the map (again to hide it): a small map in the top-right corner, green on the scene
(see-through where you can walk; walls solid dark green blocks; lines with
a dark shadow so they read over anything; a faint green border). North up, you in the middle as a cream dot
with a line the way you face. Wall faces bright green, desks and counters dim,
doors a line (a locked one in its pass's colour), lift cars amber. Only
what you've seen: a room appears as you look into it. Zoom with the mouse
wheel or `-` and `=`: the whole floor, the area round you, close up.

## The status bar [built]

Across the bottom of the screen, under the view, as in Doom: a warm-grey
panel of recessed black windows, green digits, small cream labels. Left to
right: your vitals (HEALTH, red when it's 25 or under; COFFEE; the
special's gauge, eight cells, named for your class's special, TURBO or
OVERTIME, amber under 50 charge, green once there's enough to go, orange
while it's on; greyed SPECIAL for the Newb [built 22 Dec 2026]), your own face in the middle, then what you carry (the ammo of
the weapon in hand, "--" for the mop; the team's PASSES, three slots, each
pass held shown as its own card). The face is drawn from the look you
chose (see People); it greys when you die. In its corner, the team's lives
left (X3; red, the last), once the lift's left the ground floor [built 28
Dec 2026]. Later it could react, as
Doom's does: glance towards whoever hit you, wince, look worse as your
health drops.

## Player characters

Two classes first (decided 20 Dec 2026, milestone 3c): **the Caretaker**
(the tank) and **the IT Guy** (ranged), chosen in the ground floor's
store cupboard (22 Dec 2026); the Tea
Trolley later. How they're built is being worked out: "Building the two
classes" below. The original plan, three classes:

Three classes, each loosely a D&D archetype: a damage dealer, a tank and a
healer, which suits two-player co-op. Same movement code; they differ in
health, speed, weapons and one special ability. All are gender-neutral roles;
the sprite can come in variants.

| Character | Archetype | Health | Speed | Weapons | Special |
|---|---|---|---|---|---|
| **The IT Guy** | Wizard: fragile, strong at range | Low | Medium | Thrown floppy disks (fast, ranged); Modem Screech (short cone, dial-up shriek, stuns) | **Ctrl-Alt-Del**: clears everything on screen; long recharge |
| **The Caretaker** | Fighter / barbarian: tough, close range | High | Slow | Mop (melee, wide arc); fire extinguisher (cone, knockback) | **Overtime**: brief damage resistance |
| **The Tea Trolley** | Cleric: support and healing | Medium | Slow while pushing the trolley | Scalding teapot (short splash cone); sugar lumps (thrown, rapid, weak) | **Tea Break**: parks the trolley; allies near it heal over time, and it blocks shots like cover |

Healing in co-op: the Tea Trolley can also hand a cuppa directly to a team
mate (a short-range heal on a cooldown), so the healer is useful even when
the team is spread out.

The default, **the Newb**: no characteristics of its own, the base of
everything: 100 health, the plain walk, no special. It's who you are
before choosing a class on the start floor, and who you are throughout in
SINGLE PLAYER [built 28 Dec 2026, `modes.SOLO`]: no classes there, and
every weapon you find is yours, its ammo too, both classes' melee and
heavy weapons in the same hands. Number keys go round what you hold of a
kind: 1 the keyboard, the mop, fists; 3 the disk drive, the nail gun. All
of it comes up the lift with you, the staple gun too. With nothing to
charge, the PCs, servers and clinical bins do nothing for him (the boss's
PC still has its DOS).

### Building the two classes [being built, claude/classes: the choosing and the keyboard built 22 Dec 2026]

Decided with the user (20-22 Dec 2026):

- **Weapons, Doom's slots**: 1 melee, the class's own (the Caretaker's
  **mop**, the IT Guy's **keyboard**, swung); 2 the **staple gun**,
  universal and basic (Doom's pistol); 3 a heavy weapon, the class's
  own [built 25 Dec 2026, "The heavy weapons" below]: the Caretaker's
  **nail gun** (automatic: the chaingun's role) and the IT Guy's
  **floppies**, fired from a disk drive (they burst into data that
  freezes a crowd). The rest, a shotgun too: "The whole set of
  weapons" below. No hole punch in this game (the user, 28 Dec 2026).
- **No class cones**: Modem Screech is dropped, and the fire
  extinguisher and the Tea Trolley's teapot are parked for a later
  class, so the two classes don't play alike up close.
- **Class weapons are the class's alone** (only the Caretaker takes the
  mop, only the IT Guy the keyboard; the same for the nail gun and the
  disk drive, and in the campaign for their ammo: nobody walks off with
  a box they can't fire).
- **Playing alone** there are no classes, so the store cupboard has only
  the mop, unlabelled; the keyboard's in the server room, in a spotlight
  (the user, 28 Dec 2026) [built]: something to find each side of the red
  door.
- **The lift waits for classes** (the user, 28 Dec 2026) [built]: in co-op
  it won't leave the ground floor until everyone has one. Everyone aboard
  is told who it's waiting for, every 5 s. Two of the same class are
  allowed.
- **Choosing your class: in the store cupboard** [built] (22 Dec 2026, replacing
  the menu choice of 20 Dec): the ground floor's print room is now the
  store cupboard, behind the green pass. The mop and the keyboard hang
  on its back wall, CARETAKER written over the mop, IT GUY over the
  keyboard, each lit like an exhibit. Take one and you're that class
  for the run; the other is then not yours to take. You play the lobby
  and the boss's office as the Newb (fists only). The staple gun, the
  staples and the red pass are in there too, so nobody passes it by.
- **Deathmatch stays classless**: the mop is anyone's there, as now.
- **Health and speed** [built 22 Dec 2026, to tune in play; data in
  `shared/roles.py`]: the Newb 100 health at the plain walk (3.5 cells a
  second); the **Caretaker 150**, at 0.9 of it; the **IT Guy 80**, at 1.1
  (the table above had him at medium speed: Claude's call, since until
  the floppies his range is only the staple gun everyone has, so speed
  is what he has over the Caretaker). Becoming a class scales your
  health to its most (full stays full, half stays half); you come back
  from dying with your class's full health and every weapon you held, less
  a quarter of your ammo, but with at least a box's worth for each gun (28
  Dec 2026: "Lives", DESIGN.md, "Runs"), and the water cooler, the
  vending machine and the like fill you to it.
- **Specials: charge from the office, spent going berserk** [built 22
  Dec 2026; the user's design, the numbers to balance in play; code in
  `shared/specials.py`]. See "Specials" below.

Still open:

- Co-op: both players can be the same class (built that way: weapons
  stay where they lie for the next player; Claude's pick, as making them
  take one of each decides the second player's for them). Revisit after
  playing.
- The Newb in the store: walking over the other class's weapon does
  nothing and says nothing. A "That's the IT Guy's" would need an event
  that doesn't repeat every tick you stand there.
- What berserk does besides double damage, per class (the user: "and
  perhaps other things later"): OVERTIME taking less damage, TURBO
  firing faster? Ctrl-Alt-Del (the table above) is dropped for now.
- The amounts (each source's charge, 50 to start, 200 the most, the
  drain) and whether the bar carries up the lift whole (a full 200 at a
  floor's boss may prove too strong: then carry at most 100).

### The heavy weapons [built 25 Dec 2026, claude/heavy-weapons; numbers to tune in play]

Claude's numbers: a box of either's ammo is 200 damage, as a box of
staples is. (Damage a second: the staple gun 11, the mop and the keyboard 25.)

| | The Caretaker's nail gun | The IT Guy's disk drive |
|---|---|---|
| Role | Doom's chaingun: hold it down | one shot, a crowd frozen |
| Hit | 5, ten a second: 50 a second | 40 on the one it hits, one a second |
| Splash | none | 20 at its middle, to nothing 2.25 cells out; all it reaches frozen 2 s |
| Spread | up to 7 degrees either side | none |
| Flies at | 24 cells a second | 12: lead them |
| Ammo | nails: 50 with it, 40 a box, 200 at most | floppies: 6 with it, 5 a box, 25 at most |
| Puts down | a Drone in 6 that hit, a Manager in 10, the boss (600) in 12 s | a Drone in 1, a Manager in 2, the boss in 15 |

- **Data, not explosives** (the user, 25 Dec 2026; first built as a rocket
  launcher: 45, splash 35, hurting you too). A floppy bursts wherever it
  stops: a body, a wall, the floor. The one it hit takes the hit and no
  splash on top. A wall, a shut door, or a desk or counter taller than
  where it went off shields you. It never hurts whoever fired it, nor, in
  the campaign, does its splash hurt team mates (a direct hit does, as
  every shot): he can burst them round the Caretaker. Berserk doubles
  hit and splash.
- **Drawn where it went off** (the user, 26 Dec 2026: floor bursts hung at
  eye level, and walls cut them in half): its middle is where the floppy
  stopped, on the floor half of it spilling over the floor. The picture is
  flat and faces you, so the surfaces it's up against (`session.faces_by`)
  don't cut it; anything truly in front, such as a corner, still does.
- **Crashed**: every enemy a burst reaches freezes for 2 s, drawn screen
  green, its swing or throw broken off; then it can't be frozen again
  for 1.5 s, so nobody's held for good. A boss freezes for 1 s, not in a
  charge (it's braced, as for a shove), and not again for 6 s. Players
  don't freeze. So the drive holds a crowd and the staple gun or keyboard
  finishes it, where the nail gun just mows.
- **When it wears off** (the user, 25 Dec 2026; shown on the bodies, not
  as a bar over each, which over a crowd is clutter): the green flickers
  for the freeze's last half second; then its eyes glow green, not red,
  and green pixels crackle over its head (the eyes alone were lost on a
  green face past a few cells), until it can be frozen again. A boss also has a thin green strip under
  its health bar, filling until it can be, then gone.
- **Full explosives**: kept for something else (the user), not decided:
  a weapon of anyone's, or a thing to shoot, as Doom's barrels.
- **Balanced by scripted fights** (25 Dec 2026, on the numbers above: a
  scripted player, good aim and poor, near and far, dodging half the
  memos, 24 to 80 fights a row; good for comparing, not for how it
  feels). Won, and health lost as a share of the class's own:

  | | Caretaker | IT Guy |
  |---|---|---|
  | Before the heavy, 4 Drones + 2 Managers | 99%, 28% | 90%, 48% |
  | Before the heavy, 3 Managers | 99%, 28% | 83%, 52% |
  | Heavy, 4 Drones + 2 Managers | 100%, 8% | 100%, 14% |
  | Heavy, 3 Managers | 100%, 7% | 100%, 17% |
  | Heavy, the boss | 96%, 39% | 92%, 51% |

  The floppy's hit went from 30 to 40 for the boss (he won 75%); a Drone
  still takes one and a Manager two. His 80 health stays: he's the
  fragile one, and floors make up for it with ammo and charge (LEVELS.md,
  "Supplies"). At 100 he won 97% of the early fights: that's the number
  to turn if he's too weak in play before he has the drive. In pairs, the
  three pairings came out close (against the boss they lost 18%, 19% and,
  two IT Guys, 28%). The freeze itself cut his losses by a quarter to a
  half in earlier runs; double damage to the frozen was tried and
  dropped: no gain for another rule.
- **The nail gun sprays** (the user, 25 Dec 2026): the Caretaker's meant for
  close range, and dead straight it made him the better at range too. On a
  Drone every nail hits at 2 cells, 89% at 3, half at 8, a quarter at 14.
  In the same scripted fights kept at 8-9 cells it cost him 14% of his
  health, was 10%, against 4 Drones and 2 Managers; close in, little
  changes. Sideways only: aiming level,
  scatter upwards went over a Drone's head.
- The keyboard's **block** takes its 70% of a floppy, not all of it as it
  does a thrown thing: it still goes off in your face.
- **Noise**: the nail gun carries further than anything you fire (16
  cells, the staple gun 14). The drive's own clunk carries 6, but its
  blast 18, heard *where it went off*: enemies who haven't seen you go
  there, so a floppy down a corridor draws them away. One the blast hurt
  knows who did it.
- A nail shoves little (0.04 cells a Drone): at ten a second, more would
  hold a crowd off for as long as you held the trigger.
- **How they look** (both after the user's pictures, 25 Dec 2026, no
  maker's names): the nail gun, a cordless orange one, black labels, a
  tall black magazine joined to the handle's foot, held in one hand as
  the staple gun is, a flash off its nose; the drive, a plain cream
  external 3.5-inch drive, vent slats across its back, a notched slot
  and an eject button in its front, no hands on it; the floppy the tags' blue disk, spinning flat;
  the burst
  a white-green flash, then square green pixels flying apart. Boxes: NAILS
  (orange card), DISKS (blue).
- **Where**: floor 1's lift lobby, as you step out (the user, 25 Dec 2026):
  you play the ground floor with fists, your class's melee and the staple
  gun, take the lift, and there they are, their boxes along the way. On
  generated floors (agreed 31 Dec 2026) [built], in the first room on
  floor 1's way to the boss, for the team's classes only. (They were
  in the ground-floor lobby in 0.7.0, for testing, where a Newb could take
  one and skip choosing a class.) `--loadout` gives a class its own, full.
- **Keeping it** (the user, 25 Dec 2026): it comes up the lift with you,
  its ammo too. Dying, you keep every weapon, and lose a quarter of your
  ammo (never below a box's worth for each gun; 28 Dec 2026; before, dying lost it). The staple gun and staples
  come up too (the user, 28 Dec 2026; before, the lift left them behind).
- Not in the arena, and bots there don't look for them.

### Weapon levels [built 28 Dec 2026]

Agreed (the user, 28 Dec 2026): a weapon goes up in levels, to
three, and a level changes how it behaves, not only its damage. Drafted by
Claude, approved by the user as it stands; not yet played:

| Weapon | Level 2 | Level 3 |
|---|---|---|
| **Staple gun** (11 damage a second) | fires faster: every 0.6 s, was 0.87 (17 a second) | two staples side by side for one of ammo (33 a second; the nail gun does 50) |
| **Nail gun** | nails go through the first enemy and hit the next one behind | nails bounce once off walls (a bounced nail never hurts players) |
| **Disk drive** | a bigger burst: 3 cells, was 2.25 | an enemy that dies frozen bursts too: splash 20 at its middle, freezing for 2 s |
| **Mop** | the shove goes all round you and is ready in 2 s, was 3 | an enemy shoved into a wall or another enemy takes 30 (a Drone's whole health); so does the one it hits |
| **Keyboard** | a blocked throw flies back at whoever threw it | a blocked blow freezes whoever struck it for 1 s (not a boss) |
| **Fists** | none: they're never found, so never go up | |

- Each is meant to sharpen what the weapon's for: the Caretaker's own
  crowds, close in; the IT Guy's own control. None needs more ammo.
- Kept for the run, through dying and the lift; a new run starts at 1.
- **How they go up**: with upgrade tokens ("The whole set of weapons",
  below) [built 31 Dec 2026]. Until then bosses dropped weapons, and one
  found again was a level more. One lying on a floor never raises a level.
- Shown on the status bar by the ammo, as STAPLES II (a melee weapon, which
  takes none: MOP II).
- In scripted fights (standing still, aim perfect; 8 of each, 40 for the
  disk drive against managers) every weapon kills sooner at each level. Ten
  Drones, seconds at levels 1, 2, 3: staple gun 26, 19, 13; nail gun 8.7,
  7.8, 7.0; disk drive 8.6, 7.4, 6.0. Five Middle Managers with the disk
  drive: 16, 12, 11. Its chain set off up to 7 bursts in one tick, on ten
  Drones bunched up.
- To try them: `--loadout CLASS --level 2` (or 3), with a map.

### The whole set of weapons [planned, 31 Dec 2026; tokens and quick swap built]

Worked out with the user, 30-31 Dec 2026, for three classes: the Caretaker
(tank), the IT Guy (mage) and, after the generator, **the Tea Trolley**
(healer; the name kept). A class's own weapons are what make it play
differently; everyone's are the basics anyone may need.

| Key | Kind | Caretaker | IT Guy | Tea Trolley |
|---|---|---|---|---|
| 1 | Melee, class only | mop [built] | keyboard [built] | tea tray: quick, weak |
| 2 | Basic, everyone's | staple gun [built] | the same | the same |
| 2 again | The prize, everyone's | shotgun | the same | the same |
| 3 | Heavy, class only | nail gun [built] | disk drive [built] | teapot |
| 4 | Trap, class only | mop bucket | extension block | pack of biscuits |
| 5 | Big hit, everyone's | CRT monitor | the same | the same |
| Q | Special | OVERTIME [built] | TURBO [built] | Tea Break |

- **The teapot** (the user: a shotgun-like splash, very good at short
  range, so she's good to play): wide and very short, hits everyone in
  front, and heals teammates caught in it, a little (much, and two in a
  doorway with a teapot never die). The strongest class close up, weak
  past that; not a weaker one all round, as the enemies grow with each
  player. Its ammo is tea. Alone, right-click could drink it [open].
- **No team can need a healer**: floors have the health for a team without.
- **Tea Break**: the trolley parked: heals those near it, and is cover.
- **The CRT monitor** (one big hit for everyone, not one a class): lobbed
  over desks, implodes and pulls enemies in. It does take ammo, scarce: three carried
  at most, one or two a floor from floor 5.
- **Traps, a class's own** (the user, 31 Dec 2026), dropped on the floor,
  working on enemies near for a while, never hurting the team:
  - the **mop bucket**: a puddle. Enemies skid on the way they were going
    and can't attack till they're up. No damage.
  - the **overloaded extension block**: sparks for about 6 s, zapping what
    comes near: a little damage, a short stun. By a puddle, the whole
    puddle's live.
  - the **pack of biscuits**: a decoy (the user's idea): ordinary enemies
    go to it.

  **No ammo: a timer** (the user, 31 Dec 2026). You carry one, with one out
  at a time, ready again after about 30 s (to try in scripted fights). So
  they're used, not saved up, and ammo's sums are only for guns. Damage
  stays low, or waiting about would clear a floor for nothing. Levels, a
  draft: 2, two out at once; 3, each stronger.
- **The shotgun**: Doom's pump-action, the prize for the game on the
  boss's PC: one player finishes it, and the whole team has it (the user),
  whoever's dropped out too, on rejoining. A tighter spread than the
  teapot's, reaching across a room; for one tough enemy. As the PC is on
  the ground floor: it comes with a few shells, more are stocked only for
  a team that's earned it, inside the ammo budget, not on top; and it has
  no levels.
- **Alone, the Newb**: both melee weapons and everyone's, and one heavy
  and one trap a run, from any class, picked at random by the run (31 Dec
  2026).

**Upgrade tokens** (the user's idea, 30 Dec 2026) [built 31 Dec 2026:
`shared/tokens.py`, `client/upgrade.py`]: a boss beaten gives each player
one, straight away: nothing to pick up, or miss. Spent on the weapon in
hand with **U**: a first press shows what the next level does and costs, a
second within 5 s buys it (they can't be had back). Or kept for a weapon
you haven't found yet. Yours are the gold coin by your ammo. An
upgraded weapon shows it in your hands, one mark at level 2, two at level
3 (the user, 31 Dec 2026; others don't see them yet): small gold tokens on
the guns (`viewmodel.COIN_SPOTS`), gold bands round the mop's handle, the
keyboard and the disk drive (`viewmodel.bands`), where tokens looked clunky.
Kept through dying and the lift, gone with the run. Someone away when the boss died gets theirs on
rejoining. Level 2 costs one, **level 3 two** (the user, 31 Dec 2026): ten
bosses are ten tokens, enough for three weapons at level 3 and one at 2,
so you choose; at one a level everyone would end with the same.

**Quick swap, R** (the user, 31 Dec 2026) [built 31 Dec 2026:
`client/quickswap.py`]: hold R (0.6 s, a bar filling) to put the weapon in
hand on it, up to two; tap R to switch between them. A third takes the
older one's place. Until two are chosen, a tap goes back to the weapon you
last held. A tap counts as you let go (till then it may be a hold). The
client asks for the weapon by name (`PlayerInput.take`) till it's in hand:
number keys go round what's in a slot, so two presses crossing on a slow
network could end on the wrong one. Kept for the run.

### Specials [built 22 Dec 2026]

Decided with the user (22 Dec 2026). Each class has a **charge** meter
(0 to 200, its gauge on the status bar) and a berserk mode it powers:
the IT Guy's **TURBO** (the button on an 80s PC that ran it faster), the
Caretaker's **OVERTIME**.

- **Charging**: hold **E** at one of your class's sources for a second:
  "Downloading..." or "Rummaging...", a bar filling under the
  crosshair. Let go, move, jump, fire or get hit and it's broken off,
  nothing got (and it takes a new press). Each source gives its charge
  once per player per floor, all in one go (what doesn't fit in the
  bar stays for later). No charging while berserk.
  - The IT Guy: the **boss's PC** (the IBM on the boss's desk; 60; on the
    emergency circuit, so it works in the dark) and the **servers** (15
    each, only with the power on). Not the Macs.
  - The Caretaker: **clinical waste bins** (yellow, a biohazard sign;
    50 each), in the washrooms and the lounge. Ordinary bins are
    scenery.
  - The ground floor: 180 for the IT Guy (the PC and eight servers),
    150 for the Caretaker (three bins). Each floor should give the two
    classes about the same (LEVELS.md, "Supplies").
- **Tags**: once you're a class, a small icon (~25 cm) floats over each
  of your sources with charge left for you, within 10 cells (walls hide
  it), spinning slowly like a coin on edge, a little out from the wall:
  a floppy disk for the IT Guy (after a real one: blue, the silver
  shutter, a ruled white label), a yellow warning triangle with a "!"
  for the Caretaker; each drawn pixel by pixel at the size it shows
  (made smaller, higher, seen further and spinning at the user's ask, 22
  Dec 2026; the triangle replaced a rubber glove, a mess at that size,
  and the biohazard mark, which only reads at ~30 pixels across).
  A server's shows only with the power on. Gone once you've used it.
  The Newb sees none.
- **Going berserk**: press **Q** with **50** charge or more (less: "Not
  enough charge", a buzz). It then **drains at 10 a second** till it's
  empty (200: 20 s; 50: 5 s): it can't be stopped early (decided with
  the user 22 Dec 2026: going berserk is a commitment, so when to spend
  it is the choice). Meanwhile your
  **class's own weapons do double damage** (the mop, the keyboard,
  the nail gun and the floppies), not the staple gun or fists. The view's
  edges glow in your class's colour (TURBO green, OVERTIME orange),
  pulsing; a sting as it starts (TURBO a synth sweeping up, OVERTIME a
  time clock's punch and bell), a slide down as it ends.
- **Tips** (client/tips.py; the user, 22 Dec 2026), amber, under the
  messages (DESIGN.md, "Who's here"), the campaign's only: "POWER'S OFF: TURN IT ON TO USE
  THE LIFT" on arriving on a floor without power (each floor); "PICK A
  CLASS: TAKE THE MOP OR THE KEYBOARD" a Newb within 3 cells of the
  class weapons (the store cupboard), and "CHARGED: PRESS Q FOR TURBO"
  (your binding, your class's special) on first reaching 50 charge, each
  once a game. The help (F1) has SPECIAL "Q (WITH 50 CHARGE)" and
  CHARGE "HOLD E AT A TAGGED THING".
- **Dying** empties the bar and ends berserk. Going up the lift keeps
  both.
- **Deathmatch**: none of this (classless).

On the bench, if a fourth slot is ever wanted: **The Temp** (rogue): fast and
sneaky, staple gun and letter opener (double damage from behind), and
"Nobody Notices the Temp" (enemies take longer to spot you).

## People

How people look, everywhere a face shows (ID passes, the Employee of the
Month, the founder's portrait; later the NPCs): early LucasArts adventure
sprites, as in Monkey Island. Few, chunky pixels: a portrait is a 20 x 20
grid, the head about 11 pixels wide, each pixel a solid block (crisp when
drawn at a multiple of 20 texels). Straight ahead: a dark pixel for each
eye (no whites) five apart with skin outside each, heavy brows, a lighter
strip down the nose between them, a small mouth in the middle that never
reaches across the face, ears either side. No outlines: edges are a darker
shade. Warm two- or three-tone shading, lit from the left; hair simple,
clean shapes. A shirt collar round the neck with a tie, an open neck
without. Faces are drawn, not computed: each part is a hand-drawn 20 x 20
template of letters (one per pixel: a tone, or a fixed colour like an
eye), and a builder stacks the chosen parts' templates, coloured from the
face's skin, hair, jacket and tie. The stock parts (`client/faces.py`, `Face`): skin (fair, tan, dark), hair (side parting,
slicked back, perm, mullet, bob, bald) and its colour (brown, black, blond,
ginger, white), glasses (none, big glasses, aviators), facial hair (none,
moustache, beard), mouth (grin, flat, stern), jacket, tie, earrings (none, gold:
a pixel under each ear). The cast so
far (`CAST`): Gary, Employee of the Month every month (side parting, big
glasses, moustache, brown suit); the founder (white hair round a bald
crown, stern); a face per ID pass. New people: a new combination; new
looks: a new entry in a part's table.

The players' own faces (the status bar's) come from their look, the same
choices and colours as their sprite (`look_parts`): its skin, hair (a
quiff swept up to one side, short, long with a middle parting, a bob,
bald) and hair colour, in shirt sleeves of the shirt's colour (no jacket),
with a red tie for the first body or an open collar for the second.
Straight-faced, no glasses.

## Enemies [planned]

Each maps to a classic shooter role, so the AI needs only a handful of
behaviours (see "NPC design" below).

| Enemy | Role | Behaviour | Attack | Notes |
|---|---|---|---|---|
| **Feral Stapler** | Swarm | Hops in groups, fast, weak | Melee bite | Come in fives; the first thing you meet |
| **Possessed Swivel Chair** | Charger | Lines up, then rolls at you fast | Ram (knockback) | Dodges badly; hits walls and spins |
| **Haywire Photocopier** | Turret | Stationary, turns to face you | Wads of jammed paper (slow projectile) | Tanky; dies in a toner cloud that briefly blinds. Inert copiers are furniture, so you never quite trust one |
| **Office Drone** [built: shuffles after you, swipes when close] | Grunt (Doom's zombieman) | Shuffles at you, swipes when close | Melee only for now; later thrown polystyrene coffee cups (slow, lobbed, a scald) | The first enemy: the stereotype 1980s pen-pusher (chosen 8 Dec 2026): bald, glasses, a short-sleeved cream shirt, a thin dark tie, a pocket protector with pens, grey trousers; sickly green skin; glowing red eyes behind the glasses (2 x 2 voxels each, lit in the dark). The players' build, hunched; its own poses: a shuffle, not the players' stride |
| **Middle Manager** [built: `claude/ranged`, 20 Dec 2026; tuning by play open] | Soldier | Keeps a range (6 cells), backs off facing you if you're within 2.5 (throws anyway once a wall stops it), steps aside after each throw; taking cover [planned] | Thrown memos: a screwed-up ball of paper, 10 cells a second (half a staple's), 8 damage, aimed at your middle within 3 degrees; harmless to other enemies | The first ranged enemy, after the Drone. A navy suit with shoulder pads, the jacket open over a white shirt and red tie (stripes across the shirt, leaning in pain, were the sprite baker's: a leaned staircase of voxels skipped a pixel row and showed the back through; it now fills such rows, `models._fill_see_through`), slicked-back black hair; the Drone's sickly skin and glowing eyes; upright and brisk. Four on floor 1. Its voice is wordless for now (a muttered "mm-hm", "ah-HAH!", a barked "HAH!"); spoken lines ("Synergy!", "Let's take this offline!") [planned] |
| **Fax Swarm** | Flyer | Curls of thermal paper flapping erratically | Paper cuts (melee) | Bat-like; hard to hit |
| **Coffee Machine** | Area denial | Stationary | Sprays scalding puddles that linger | Puddles hurt; walk round them |
| **HR Rep** | Support | Keeps away from you, buffs nearby enemies | "Performance Review": slows you | Priority target |
| **The Boss** [base built 23 Dec 2026: `claude/floor-boss`; tuning by play open] | Mini-boss | Strides after you to 4 cells and stands its ground; a move, then a rest (0.8 s); enraged below half its health (quicker, quicker to wind up, wider volleys) | A **charge** (crouches, then rushes 8 cells at twice your walk: 20; into a wall, dazed 1.5 s); a **volley** (3 thrown things across 30 degrees, 5 enraged: 8 each); a **slam** (fists up, then down: a ring along the floor out to 5 cells, 15 to anyone on the ground under it: jump it) | One on every floor (decided 20 Dec 2026): a head of department, from one template (below), holding the floor's lift pass. Floor 1's: the **Sales Manager**, a big man, broad and paunchy, thick-armed (bulked up at the user's ask, 23 Dec 2026), in shirtsleeves, red braces over the gut and a loud yellow tie, a brick phone in his hand, throwing glossy brochures |
| **The CEO** | Final boss | Phases: golf putts, then a shredder, then the golden parachute | Varies by phase | Boardroom |

**Bosses from one template** (shared/bosses.py; the user, 22 Dec 2026: "a
base type that can be built on for generation of unique bosses"). Every
boss is the same brain and three moves, each answered by one of yours
(the charge: step aside, then hit it dazed; the volley: sidestep; the
slam: jump), and `register_boss` gives every number a default: a boss
is a name, a title and what it throws, and whatever it does differently
(its health, speed, the charge's reach, the volley's count and fan, the
slam's reach, when it enrages). Its health scales with the players: 600,
and 600 more (300 until 28 Dec 2026) for each past the first, counted when it first acts on
someone (hits don't stun it). Its look is a `BossLook` (client/people.py:
suit or shirtsleeves, tie, braces, what it carries), and its voice the
bosses' own (a big man's, lower than the Manager's), unless it has its
own. A boss with neither, a generated one, wears the template's grey suit
and speaks with that voice, so the generator can make a boss with
nothing but numbers and a title (milestone 7: one per floor, for its
theme: the Facilities Manager, the Head of HR, the IT Manager, the Finance
Director were the user's and Claude's ideas, 22 Dec 2026). He's taller
than a doorway and broader than a single door, so he ducks and turns
sideways (`steering.clearance`, `_girth`): wherever a standing player fits,
he follows. (Until 31 Dec 2026 he jammed in his own doorway, and could be shot
from the corridor.) He may chase you anywhere, the lift lobby too (the user, 31 Dec
2026). The health bar
across the top of the view, with its title, shows once it's after you or
hurt. [Planned: its own room on each floor; names ("Gary from Sales")
and varied looks for generated ones; a line or two of speech.]

**How tough each is** (decided 20 Dec 2026). Enemy health is measured
against the staple gun, the weapon everyone has (10 a hit, one every 0.87 s):
fodder takes about 3 hits (the Drone, 30), a soldier about 5 (the Middle
Manager, 50), a heavy about 20 (the Photocopier, ~200), a floor boss about
80 (~800, with staples in its room), the CEO more. The stapler made short
work of Drones (four a second; and each hit had a half chance to stun, so
under fire one was stopped ~60% of the time and shoved back faster than it
walked): now it fires once a second, and a stunned enemy can't be stunned
again for 0.8 s from the hit (`brains.PAIN_IMMUNE_SECONDS`). The mop (15, every 0.6 s:
25 until 21 Dec 2026) takes two swings to a Drone. Fists (5)
are meant for one Drone at a time. Tuning by play is open.

## Office furniture

Passive decoration. **Blocking** things stop movement (and, later, shots).

| Thing | Blocks | Status |
|---|---|---|
| Desk pod (a row of back-to-back steel desk pairs, a seam where each pair meets and joins between pairs, a Mac over each sitter's knee space) | yes | [built] |
| Cubicle screens on desk pods (fabric, aluminium cap, seated head height; a booth per sitter) | yes (from the side) | [built] |
| Executive desk (kneehole desk: drawer pedestals, open in the middle) | yes | [built] |
| The boss's desk (`executive_desk`, box model): absurdly big, two cells (~5.4 m) of mahogany: a thick top with a brass inlay strip and green leather tooled in gold, two carved raised-panel pedestals (drawers with brass pulls on the boss's side), a grand panelled front, a brass BOSS nameplate, and a high-backed buttoned oxblood leather chair behind | yes | [built] |
| Reception counter (low block, wood, 1 m) | yes | [built] |
| Apple Macintosh SE/30 with keyboard and mouse (on a desk; solid box model, faces its map angle) | no | [built] |
| Desk with beige PC (single desk, sprite) | yes | [built] |
| Office door: wood veneer, lever handle, kick plate; swings open on use (E) | yes, until opened | [built] (prototype) |
| Double office doors: two such leaves meeting in the middle, for full-width doorways | yes, until opened | [built] (prototype) |
| Sliding glass doors: aluminium frame, frosted band, push bar; open by themselves | yes, until open | [built] (prototype) |
| Reception desk (box model): a cream laminate transaction ledge with a chrome edge over a slatted wood front with "WELCOME" in brass letters, on a recessed plinth; behind, a grey work surface at desk height over a drawer pedestal, a desk phone (`phone`); returns at both ends; the visitors' book on the ledge | yes | [built] |
| "Boomer Industries" sign: lit brass letters on a dark panel, high on the lobby wall behind reception above the glass doors | no | [built] |
| Main breaker: an industrial isolator for a hazardous area: a heavy steel box on a solid wall at chest height, a yellow and black hazard border, corner bolts, a DANGER 415V plate, a big red lever in a slot on a yellow backplate (down at OFF, thrown up to ON) with ON and OFF to its right, and on the left a padlock hasp and two lamps, red over green (red blinking until it's thrown, then steady green); galvanised conduit up through a junction box into the ceiling and down into the floor; a hazard-striped keep-clear mat in front | yes | [built] |
| Server cabinets (box model, `server`, `kind=tape` or `disk`): late-80s minicomputers, cream steel with a blue band, tape reels behind smoked glass or three drive drawers; a row of lamps on each blinking on their own timers, dark until the power's back | yes | [built] |
| Powered things: screens (Macs, the boss's PC) and the lifts' floor indicators, call buttons and car panels are on the main circuit, blank glass in a power cut, lit at full brightness once the power's back; a thing can be on the emergency circuit instead (`circuit=emergency`), lit throughout: the receptionist's Mac is | no | [built] |
| Emergency lighting: until the breaker is thrown, the ceiling panels are dead and the lobby sign is dark; only the exit signs light the way | no | [built] |
| Exit sign: a green box over a main door, EXIT in bold white, lit from inside on its own battery; the emergency light in a power cut | no | [built] |
| Lifts: brushed steel doors, a call button (lit amber when called) and a floor indicator (lit with power); a steel car with a handrail behind | no | [built] |
| Card readers by locked doors: stripe in the pass colour, red/green lamp | no | [built] |
| Desk phone (box model, `phone`): brown 1980s plastic: on the left a raised cradle with the handset lying front to back (one solid box, its cups and narrower grip painted on: shaded beside the grip from above, a dark shadow under it from the side), on a low cradle, on the right a keypad and a column of amber line buttons; three boxes; on the boss's desk and reception's | no | [built] |
| Late-80s business PC (box model, `pc`): pearly off-white, generic (no badge): a wide system unit lying flat (two 5.25" drives, lamps), a big CRT standing on it (deep bezel, the tube's housing behind), a green-phosphor spreadsheet screen that glows while there's power, a long heavy keyboard in front; five boxes, ~1.9x scale; on the boss's desk, turned a little towards the chair. Tap E at its screen (lit) to use it: a pretend DOS with memos to read, and a DOOM.EXE dated 1993 that wants more memory than it has (`claude/dos-pc`, 27 Dec 2026; DESIGN.md, "The boss's PC") | no | [built] |
| Water cooler (box model: cream cabinet, hot and cold taps, an upturned 19-litre bottle nearly as wide as the cabinet, ~1.45 m to its top; faces its map angle). A health dispenser: use it (E) for 5 health, 25 a player (see Pickups) | yes | [built] |
| Filing cabinet (box model: five steel drawers with pulls and label cards, ~1.5 m; faces its map angle). Things rest on its top: the odd mug left there, in reach from the floor; from a sofa you can jump onto one | yes | [built] |
| Potted ficus (box model: octagonal terracotta pot, a single trunk, a crown of crossed see-through leaf cards drawn as individual drooping leaves in a ragged outline) | yes | [built] |
| Fluorescent ceiling light (a panel set into the ceiling) | no | [built] |
| Exit sign (marks the exit) | no | [built] |
| Office swivel chair (box model, `chair`): a black five-star base on casters (one flat box, the star painted on its top), a gas column, a charcoal fabric seat and backrest on a black shell; four boxes; one at each sitter's Mac and reception's, each nudged and turned a little | yes (small) | [built] |
| Posters and pictures (box model, `poster`, one thin box on a wall, `kind=`): motivational posters (SYNERGY over an eagle at sunset, "1 + 1 = 3"; TEAMWORK, a rowing crew; EXCELLENCE, a snowy peak); Employee of the Month, three frames, the same moustached chap in big glasses every month; the founder's portrait in oils in a gilt frame (lobby); a DAYS SINCE LAST ACCIDENT: 0 board (plant room); DANGER HIGH VOLTAGE signs (by the plant room door and the breaker: they point the way to the power); a fire plan of the floor itself, a red dot where it hangs | no | [built] |
| Lobby sofas (box models, `sofa_two`, `sofa_three`, `sofa_corner`): a 1970s-80s modular group in rust velvet, button-tufted seat and back cushions on a brushed steel plinth with a dark wood rim; runs and a corner unit make an L; three boxes a seat | yes | [built] |
| Coffee table (`coffee_table`): amber glass in a dark frame on four chrome legs, three magazines at one end, upright to someone walking up from the open side: two side by side, one fanned over them, each a masthead band, a picture (a skyline, a chart, a portrait) and cover lines; things rest on it, the fern at the other end. A small fern (`fern`) in a copper bowl, for a table or a desk | yes (the fern: no) | [built] |
| Coffee cup (`coffee_cup`, a pickup): a chunky white office mug with a blue band, full of coffee, its handle turned to its map angle; on the odd desk beside the keyboard. Walk up to it: +5 coffee (a HUD message, "Coffee +5"); left lying if your coffee's full. Four boxes and a handle: a box whose faces across it have a dark square in them, a square loop (see-through, as a C, looked wrong). ~1.9x real size (16 cm across: bigger than the desk things' 1.6x, to catch the eye) | no | [built] |
| Kitchen area (kitchenette): a run of counter units with a sink, a kettle, a microwave, a fridge, a few mugs, a "PLEASE WASH YOUR OWN CUPS" sign | yes | planned |
| Washrooms (loos), box models against the walls: runs of toilet cubicles (`cubicles_two` to `_five`, a run of five across a room's end wall, `kind=gents` or `ladies`), big enough to step into: beige laminate partitions on a gap above the floor (the doors on a bigger one, 0.2, since 21 Dec 2026, so the feet under the ENGAGED one show from across the room) under a chrome headrail, a lighter return either side of each, so the door between is narrower than the cubicle; a close-coupled WC in each (the pan one solid block of white porcelain, a black lid down on top, a white cistern with a chrome lever); a loo roll on a chrome arm on the partition beside it (drawn, never in the way); a door each, hinged on the left as you face it, opening outwards on use (E), with a small VACANT/ENGAGED slot and knob by the latch on the right, a thumb-turn inside. The first of a run starts open; the second is ENGAGED for good, with someone sitting there, seen under the door (redone 21 Dec 2026: before, only shoes, flat blocks): shins straight down in front of the pan to feet pointing at the door; in the gents bare shins, navy socks, black lace-ups, grey trousers in a heap round the ankles, the belt still in them, its brass buckle on the front catching the light; in the ladies knees together in tan tights, plain red shoes and a brown handbag with a gold clasp beside them ("Engaged: someone's in there"). Step in, shut the door, jump onto the loo: hidden, your feet off the floor. Square wall-hung urinals (`urinals_two` to `_four`), low on the wall, a blue deodorising block, a chrome flush valve and pipe, screens between and at the ends. Vanity units (`basins_two` to `_four`): brown wood-grain doors with chrome knobs, a dark marbled counter with white basins let in, a chrome pillar tap and spout over each, a mirror (a grey sheen: no reflections) the unit's width. White hand dryers (PRESS), in rows. A yellow CAUTION WET FLOOR A-frame (solid since 20 Dec 2026: stacked slices narrowing to the ridge, so it's an A from the side, a carrying handle, black feet), and a yellow mop bucket on castors beside the mop (`mop_bucket`: grey water, the wringer, its lever up). Door plates (`poster kind=gents`, `ladies`): the standard pictograms, black on a white plate in an aluminium edge, after the user's reference sign (10 Dec 2026; the woman's A-line dress and angled arms, the man's square shoulders, white gaps between arms and body), no words (they'd be a smudge at this resolution); a WASH HANDS card (`kind=wash_hands`) with a tap and cupped hands. The ground floor: Gents (5 cubicles, 5 urinals a cell clear of the cubicles (a sixth by them left a gap a player wedged in), 4 basins, 4 dryers), Ladies (5 cubicles, 4 basins, 4 dryers) | yes (not the dryers, plates or card); the toilets, a sofa or a coffee table can be stood on | [built] |
| Office bins (`bin`, and `bin_tall`: ~80 cm, for lounges, corridors, washrooms and plant rooms; box model, one box, `kind=`): a rectangular bin, RUBBISH lettered on its front and back, an open top (a black hole, a screwed-up sheet of paper in it). Charcoal steel with a white stencil (`steel`, the default: offices, plant room), brown wood-effect with cream letters (`wood`: the executive suite), orange moulded plastic (`orange`: lounge, corridor), brushed steel with a swing-flap top (`chrome`: washrooms). At pod ends and by desks, never in an aisle | yes (small; you can hop onto one) | [built] |
| Photocopier (inert) | yes | planned |
| Fax machine on stand | yes | planned |
| Vending machine (box model, `vending_machine`): a snack machine as they were, a dark charcoal cabinet with chrome trim; a big window onto a dark interior (lit from inside while there's power, a light strip along its top), six rows of silver spiral coils holding bright packets, a few slots sold out; a narrow panel to the right (red LED display, keypad, coin slot); a pale PUSH flap; a louvred kick plate. A health dispenser (see Pickups) | yes | [built] |
| Coffee machine (box model, `coffee_machine`): the snack machine's twin, a hot drinks machine in brown wood effect; a lit picture of a steaming cup on orange and brown stripes, a column of buttons, a bay with a cup under the spout. A coffee dispenser (see Pickups) | yes | [built] |
| Coat stand | yes | planned |
| Ashtray bin | yes | planned |
| Flip chart | yes | planned |
| Overhead projector on trolley | yes | planned |
| Fire extinguisher | no | planned |

## Areas [built]

Each cell of a floor is one of six kinds of space (`[areas]` in the map). The
area sets the floor, the ceiling, and how plain walls (`#`) look from that
side, so the same wall can be stone in the lobby and blockwork in the plant
room behind it.

| Area | Map letter | Plain walls | Floor | Ceiling |
|---|---|---|---|---|
| Open-plan office | `o` (default) | Beige woodchip above a painted dado, skirting | Blue-grey carpet tiles, laid quarter-turned | Suspended ceiling: fissured tiles in a white grid 4 x 4 per cell, lined up with its edges; a light panel is the middle 2 x 2, the grid carried across it |
| Executive | `e` | Wood panelling: four tall raised panels across, dado rail, short panels below | Deep blue carpet tiles | Suspended ceiling |
| Lobby | `l` | Pale polished stone slabs | Terrazzo slabs | Smooth plaster |
| Service | `s` | Painted breeze block: cream gloss above a grey dado | Grey flecked lino | Bare concrete, formwork marks |
| Lift car | `c` | Brushed stainless panels with a handrail stopping short of the corners (the car walls `k`: a tinted mirror on the back wall) | Black studded rubber | Perforated brushed steel |
| Washroom | `w` | Avocado tiles to the ceiling (the `7` tiles), a row of darker ones at dado height | Small terracotta quarry tiles, each a slightly different tone, dark grout | Smooth painted plaster |

Windows (`4`) are cut into the wall of the area they face, as plain walls
are dressed: in the office, an aluminium frame with a short top light over
the main pane, a sill at desk height, the beige wall round it; in the
executive suite, tall panes nearly floor to ceiling in dark wood mullions
over a deep sill; in service areas, a small high window of wired glass
(you can't see out) in a steel frame in the blockwork; in washrooms, a
high window of pale dimpled obscured glass in a white frame. Through the office
and executive windows, the lobby's curtain wall and its entrance doors you
see the city at night, from the ground floor: flat dark ground up to the
horizon, black towers on it against a dark sky, small yellow lit windows,
a red light on some roofs, and a big full moon low in the west (~16
degrees across, its lower half still behind a ragged line of buildings
over the entrance: rising), its seas laid out after a photograph of one, drawn
finer than the city so it's round. It's one panorama all round, like Doom's sky:
it turns with you but doesn't move as you walk, so it reads as far off,
and it lights itself (the city has power when the office hasn't). No
blinds (their slats aliased into noisy stripes). The curtain wall
(`f`), lift doors and furniture keep their own textures wherever they are. Where a ceiling steps down (over a doorway), the face above
looks like the area you see it from. A doorway's side walls are a door
lining (painted plaster, timber architraves), whichever rooms it joins.
Doors stand flush with the room they open into, the doorway a recess on the
corridor side.

Soffits, the underside of a doorway's lintel, are lined rather than tiled:
painted plaster framed in timber (office), timber boards in a moulding
(executive), veined stone in a steel edge (lobby), concrete (service),
perforated steel (lift car). A balcony carries on its room: its front is
the area's wall (stone in the lobby) and its floor the area's floor
(terrazzo); the stairs up to it have the area's walls for sides and a blue
carpet runner on the treads, each with a metal nosing. Plain raised floors
(`e`) are fitted blue carpet.

Lifts [built]: one cell off the lobby, the brushed stainless doors the
car's outer wall, in a steel architrave with a sill; a black indicator strip
above (the floor the car's at in amber, an arrow while it moves; dark
without power), a plain call plate beside with one round button (glows
once called), and inside the car a panel by the door: a small amber display
of the floor, round buttons under it, the top one lit as it rides up.

## Walls [built]

| Wall type | Texture | Where |
|---|---|---|
| 1 | Plain wall: looks like the area it faces (see Areas) | Everywhere |
| 2 | Wood panelling, four tall panels across (the executive look, wherever it's placed) | Executive offices |
| 3 | Grey cubicle partition | Open-plan floors |
| 4 | Window, dressed by the area it faces (office, executive, service: see Areas) | Outer walls |
| 5 | Lift doors | Exits |
| 6 | Stairwell brick | Stairs, basement |
| 7 | Toilet / kitchen tiles | Washrooms |
| 8 | Steel panels | Server room |
| 9 | Mainframe cabinet (blinking lights) | Server room |
| a (10) | Plain table: laminate slab on steel legs, open underneath (low block, height 2) | Spare: canteen, meeting rooms |
| b (11) | Executive desk: kneehole between drawer pedestals at the front; solid wood modesty panel and sides (low block, height 2, uses [facing]) | Lesser executives (the boss has `executive_desk`) |
| c (12) | 1980s steel desk: mahogany laminate top, grey steel frame and legs, one drawer pedestal at its left end; open underneath (low block, height 2, uses [facing]) | Single desks |
| d (13) | Two steel desks back to back in one cell, sitters facing each other: both long sides show a desk front (pedestal on the right), both ends are half pedestal panel, half open (low block, height 2; [facing] sets the axis). Its top carries paperwork beside each sitter's Mac (textured, flat things only): manila files shaped like a desktop's folder icons, splayed about, stacked with sheets on, or open flat; loose A4 with lines of type; and, in one variant each, a pencil or two square sticky notes (pink and yellow). Four variants | Open-plan pods |
| e (14) | Raised floor: plain sides with a nosing line every 1/8, blue carpet top (low block; walk up 1/8 steps) | Lobby gallery and its steps |
| f (15) | Glazed curtain wall: aluminium mullions and glass, two storeys meeting at a transom | Lobby outer walls |
| g (16) | Main entrance: closed glass double doors, curtain wall above | Lobby entrance |
| h (17) | Stairs: half a storey per cell ([facing] = up); you walk a smooth slope, drawn as 8 carpeted steps | Lobby stairs |
| i (18) | Balcony floor: raised floor with a railing along edges that drop away; front and floor dressed by its area | Lobby balcony |
| k (20) | Lift car walls: brushed stainless panels and a handrail inside the car, a tinted mirror on the back wall (its front: [facing] points into the car); outside, a plain wall dressed by its area | Lift cars |
| l (21) | Pale polished stone slabs (the lobby look, wherever it's placed) | Round lift doors |
| m (22) | A bank of four-drawer filing cabinets, back to back, three to a cell, fronts on the two long sides (low block, height 4, uses [facing]) | Accounts (floor 2) |
| j (19) | Desk pair with cubicle screens: as `d`, plus fabric screens to seated head height (~1.25 m) down the middle and across each cell edge (box models; they block you on the desk tops). Each side of a screen is bare or has things pinned to it: a couple of Post-its, a cluster of them, or a wall calendar | Open-plan cubicles |

## Pickups

- **ID passes** [built]: Boomer Industries ID cards in four colours, staff
  (blue), stationery (green, 20 Dec 2026: the store cupboard's, then the
  print room), facilities
  (red), executive (gold), for locked doors. An enemy can carry one
  (`drops=pass_green` on its map thing): out of sight until it dies, then
  lying where it fell. Mostly the
  pass's colour, BOOMER on a white strip, a big photo (see People), name
  lines and a barcode, the colour's name on a dark band; a
  magnetic stripe on the back. Oversized (~4.5x) and full-bright, hovering
  over the desk and slowly turning, so they read as pickups across a dark
  room; the HUD shows the ones held as the same cards. Shared by the team:
  one player picks it up, everyone can use it. A floor's loop: the staff
  pass gets you off the lobby, the facilities pass into the plant room,
  where the power comes on and the lifts wake up (see Game loop).
  **Colours, not names** (decided 21 Dec 2026): in the game a pass is
  its colour (the card's band, the HUD, "Red pass", "You need the red
  pass"); the department names above are the ground
  floor's flavour, in these docs and on door plates (STATIONERY by the
  store cupboard: STORE since 22 Dec 2026). Names fixed to colours would tie each colour to a room type
  on every generated floor. A design option, parked for the generator
  (LEVELS.md, Planned rules): a map may name its passes
  (`pass_green name=stationery`), shown on the card and in the messages
  beside the colour; a generated floor names each after the room its door
  opens, or leaves it plain.
- **A temp's contract** (`contract`) [built 31 Dec 2026]: lives. The agency
  sends a replacement. One for the team, whoever takes it: a life for each
  player in the game then (DESIGN.md, Runs). A sheet on a clipboard,
  spinning like the passes. You're told on arriving that there's one on
  the floor. To try it: `maps/contract.map`, a test room.
- **Health and coffee** [planned]: each player has two meters.
  - **Health** (0-100): you're out at 0.
  - **Coffee** (0-100): armour. While you have any, it soaks a third of each
    hit: that third comes off your coffee, the rest off your health (30
    damage with coffee at 50: 10 off coffee, 20 off health). Coffee doesn't
    wear off (a caffeine crash is an option to add if it proves too strong).
  - **Pickups** (one-off: walk over it, it's gone): a **coffee cup** (+5
    coffee; small, so cups can be on lots of desks) [built: the cup and the
    coffee meter; it soaks damage once there's damage; in deathmatch a
    cup's back 30 s after it's taken], **biscuits** (+10
    health), a **box of doughnuts** (+25 health, rare), a **sick note**
    (full health, very rare).
  - **Dispensers** (fixed; use with E; each has a budget per player, so one
    player draining it doesn't empty it for the other): the **water
    cooler** [built] (a paper cup of water: 5 health a use, 25 a player per
    floor; the HUD says "+5 health", "Health full", or that it has
    nothing left for you), the **vending
    machine** [built] (a snack, 10 health a use, 40 a player; on the main
    circuit, so it works only once the power's back, a reward for restoring
    it: until then "The vending machine has no power"),
    the **coffee machine** [built 27 Dec 2026] (coffee the same way: 10 a
    use, 30 a player). The two stand in a floor's lobby, its stock area.
  - **Modes**: co-op, pickups are one-off and budgets last the floor;
    deathmatch, pickups come back after ~30 s and your budgets refill when
    you respawn.
  - Amounts are data (in the thing registry), so tuning is editing numbers.
- **Armour**: coffee is the armour (above); shoulder pads, if ever, would be
  a rare big coffee-like boost.
- **Ammo**: nails (the Caretaker's nail gun) and boxes of floppies (the IT
  Guy's disk drive) [built 25 Dec 2026: "The heavy weapons"]; tea bags if the Tea Trolley comes. A **box of staples** for the staple gun
  [built: +20 staples; in deathmatch it's back 30 s after it's taken]:
  maroon card, a yellow oval with
  a staple in it, STAPLES across the top, no maker's name.
- **Weapons as pickups** [built: the mop, picked up, held, swung (15 a
  hit, 25 until 21 Dec 2026, every 0.6 s, a wide arc, about an arm and a mop's reach); the
  staple gun, staples at 20 cells a second, 10 a hit, one every 0.87 s (15% quicker
  than one a second at the user's ask, 22 Dec 2026; four
  until 20 Dec 2026), the view kicking up a little with each (recoil: the
  view only, settled well before the next), 30 with the gun, 20 a box,
  100 at most; a weapon stays where it lay for the next player, but not
  for one who has it: it's gone from your view once you've picked it up
  (20 Dec 2026)]: the
  **staple gun**, a red hand tacker (a flat body, the grip slot through
  it, a straight black rubber-grip lever along the top), held
  like a gun at the bottom right (as a tacker's held to a wall: base
  forward, nose block up, the lever's end the grip), staples out of its
  base; the
  **mop**, a caretaker's string mop (varnished handle, steel clamp,
  grubby off-white strings), swung across the view right to left
  (11 Dec 2026, after playing: "too high in view", "a different swipe"
  [built]: carried low, the head in the lower left under the horizon;
  the swing snaps back low to the right and swabs flat across through
  the middle, at body height, as its hit does, out low on the left).
  Lying about they spin slowly and hover, bigger than in your hands so
  they read across a room. In deathmatch they stay (anyone without one
  can take it); ammo is taken, and comes back. The **keyboard** [built 22
  Dec 2026], the IT Guy's: the boss's PC's long, heavy keyboard (beige,
  a stub of coiled cable), brought down two-handed in an overhead smash:
  20 a hit every 0.8 s (the mop's damage a second), narrow (25 degrees
  either side to the mop's 50), an arm and a bit's reach, so it's for the
  one in front of you where the mop's for a crowd. In your hands: held up
  by its lower corners, keys towards you, low in the view; raised
  overhead and brought down into the middle. Lying about, it stands on
  its edge, keys out. Others see it held as you do, across the front in
  both hands at the waist, keys to the holder (upright by one end like a
  club until 24 Dec 2026: the user, "looks odd"), and raised to the chest,
  keys out, blocking.
- **Right-click** [built 23 Dec 2026, `claude/floor-boss`]: each class's
  melee weapon has a second use, different on purpose (the user: "trying
  to make different mechanics"; a block for the keyboard, a push-back,
  not a block, for the mop). The **keyboard's block**, held: the
  keyboard up across your view, keys to you; it stops 70% of a blow from
  in front (60 degrees either side of where you face) and all of a thrown
  thing (a memo, a brochure, a staple), but not a slam's ring along the
  floor (jump that). Blocking you walk at half speed and can't attack:
  the IT Guy's 80 health gets an answer of skill, not more numbers. The
  **mop's shove**, a press, every 3 s (a thin strip under the crosshair
  fills till it's ready: the user, 31 Dec 2026): the mop head jabbed out at them,
  no damage; the enemies within a cell (45 degrees either side) are
  pushed back 1.5 cells (a Middle Manager 1.2: `EnemyType.heft`) and
  stopped in their tracks 0.6 s, a swing they'd started cancelled. Room
  to breathe for the tank, who wants them at mop's length, or a Manager
  pushed back before it throws. A boss isn't stopped (0.75 cells: heft
  0.5), and is braced against it mid-charge (or the Caretaker could stop
  every charge), but shoved into a wall or a pillar it's dazed 1.2 s:
  the cover in its room is the Caretaker's as well as the IT Guy's.
  Right mouse button (or `alt` keys). Players aren't shoved. Others see
  a blocker's keyboard raised to the chest, keys out
  (`people.held_keyboard_guard`); your own shove plays on the click,
  as your swings do (client/firing.py), and what it pushed comes from
  the server. [Tuning by play.]
- **Fists** [built 11 Dec 2026, the user: "a default punch fist"]:
  everyone's, from the start and after dying, never dropped. Jabs: one
  fist, your right, low and right of the middle, punching out and up
  into the middle (two taking turns looked busy: the user, "just one
  fist ... looks simpler"). Drawn plainly: a skin cube on the end of
  your shirt sleeve, the sleeve a little smaller across, running back
  along your arm and out of the bottom of the view, angled in from your
  shoulder; the jab stays low (the user's pick of several tries, 12 Dec
  2026). The skin and sleeve are your own look's, as are the hands on
  the mop and the staple gun, every 0.4 s, short (0.6) and narrow (30
  degrees either side), at chest height. It shoves more than it hurts
  (the user, 11 Dec 2026): 5 a hit, 12.5 a second to the mop's 42, six
  to put down a Drone, but each knocks a Drone back 0.6 cells (the mop
  0.5, a staple 0.2), out of its own reach for a moment: for holding one
  off, not killing it. Players aren't shoved by anything yet. On key 1
  with the mop (Doom's fist and chainsaw): 1 takes the mop if you have
  it, pressed again your fists, again the mop; out of staples you're switched to the mop, else your
  fists. A Drone hears a punch 4 cells off. Classes may later give each
  character their own melee (the Caretaker's mop): fists are what
  everyone has under it.

## NPC design (how enemies will work in code)

Built to the code design rules in `DESIGN.md`.

- **Server-authoritative.** Enemies live in the shared `World` as entities and
  are moved by `step()`, deterministically (randomness from `world.rng`).
  Clients only draw them from snapshots, interpolated like other players.
- **Data-driven types.** An `EnemyType` registry entry holds the numbers
  (health, speed, radius, sight range, attack, pain chance) and names a
  behaviour. Adding an enemy = one registry entry + sprite art, unless it needs
  a genuinely new behaviour.
- **Behaviours are small state machines**, registered by name and shared
  between enemy types:
  `IDLE -> ALERT -> CHASE -> ATTACK -> (PAIN) -> CHASE ... -> DEAD`.
  The roles above (swarm, charger, turret, soldier, flyer, area denial,
  support) need about five behaviours between them.
- **Sight** is a raycast from the enemy to each player using the shared DDA
  (with a field-of-view check and a reaction delay), so walls block it
  exactly as they block rendering.
- **Movement**: steer straight at the target when it's visible. When it isn't,
  follow a flow field: a breadth-first search over the grid outward from each
  player, recomputed a few times a second. On a 30x30 grid that's ~900 cells,
  cheap even in Python, and every enemy reads the same field, so 50 enemies
  cost about the same as 1.
- **Attacks**: melee (range check), hitscan (the DDA again), or projectiles
  (projectiles are entities with their own movement and collision).
- **Events** (`EnemyAlerted`, `EnemyAttacked`, `EnemyHurt`, `EnemyDied`) drive
  sounds and barks on the client; the AI never touches audio. [built for
  the Drone: a moan every 5-12 s on its own timer (one in four a sniff),
  sniffing and throat clicks while it searches, sometimes two at once
  (from its goal, not an event), a call when
  alerted, a grunt as a swing winds up, a cry when hit, a death; made in code: DESIGN.md, Sound]
- **Sprites**: frame chosen by state (walk, attack, pain, death) and, for
  enemies that face somewhere, by viewing angle, as in Doom (16 rotations,
  baked from voxel models, `client/models.py`, as the players' are
  [built]; animation poses would be one model each). Boxy enemies (the
  photocopier) could instead be box models (`client/boxes/`) [planned].
- **The first enemy, and what comes with it** (decided 8 Dec 2026): the
  Office Drone, melee only, built as the template every later enemy
  follows. A few `drone` spawn points on the ground floor for testing
  (co-op only), there from the start; enemies proper start on floor 1
  once it's built, the ground floor kept as the calm tutorial.
- **Enemies are not bots.** Deathmatch bots (`ok_doomer/bot/`) are
  players: they join as clients, send the inputs a person does and play
  a character, so they can do only what a human could. Enemies are the
  world's own things, moved by the server with their own speeds, poses
  and rules. They share only the low-level tools in `shared/` (sight
  lines, pathfinding); their decisions are kept apart, so tuning one
  never changes the other.
- **The AI, in layers** (approved 8 Dec 2026), each replaceable on its
  own:
  1. *Types are data*: `EnemyType` (health, speed, size, sight range and
     field of view, reaction, pain chance, attacks, a brain's name,
     personality weights: aggression, caution, curiosity). A new enemy
     is one entry and its art, unless it needs a new kind of goal.
  2. *Senses*: sight as above; hearing (shots, swings, doors make noise
     that travels by path distance: round through doorways, not through
     walls); pain (being hurt says by whom).
  3. *Memory*, per enemy: who it knows of, where and when last seen, how
     sure, fading, and which way you were going. It searches where it
     lost you, then gives up [built: it goes on a few cells the way you
     were going, then wanders round there, at each spot stopping to look
     one way and then the other, for 8 s (21 Dec 2026: the user asked for
     more searching; it had only wandered, for 5 s)]. Later
     shared, so one shout alerts a room.
  4. *Decisions: scored goals.* A brain lists goals (idle, wander,
     investigate, chase, attack, recoil, search, return); each tick
     each scores itself from memory and the type's weights, and the best
     runs, the one running getting a bonus so it doesn't dither. A goal
     is a tiny state machine of its own (an attack: wind-up, strike,
     recovery, so it can be read and dodged). New behaviour is a goal
     and its score; adapting is scores reading health, distance, allies
     and your weapon (a hurt drone backs off, a pack grows bolder). Goal
     scoring after F.E.A.R. and Halo; Doom's were plain state machines.
  5. *Movement*: flow fields from each player (one search, shared by
     every enemy chasing them), A* for one-off places (a noise), steering
     (follow the path, cut corners where clear, keep apart, open doors;
     locked ones stop them). Thinking at ~10 Hz, staggered; moving at
     60 Hz.
  6. *Later, slots kept*: attack slots round a target (only so many
     swing at once: they surround you rather than queue), a director
     pacing spawns by how the players are doing (Left 4 Dead's), squads.
  Events (alerted, attacked, hurt, died) drive sounds and barks; the AI
  never touches audio. A debug overlay on the automap (each enemy's
  goal, path, sight cone) for tuning, and scripted tests (it chases you
  through a door, loses you, searches, gives up).
- **Poses per type**: each enemy type has its own (stand, a walk cycle,
  attack, pain, dead) as data with the type. Falling dead [built 21 Dec
  2026, players too]: three frames, 0.12 s each, before the corpse: the
  knees going and the arms flailing, then that tipped back 35 and 65
  degrees (`people.falling`), timed from the death (an enemy's `dead_at`;
  a player's from their respawn time), so nothing new is sent. The Drone shuffles: short
  dragging steps, little arm swing, hunched, a slow cycle.
- **Build order**: 1 the Drone, standing and killable (map things, in
  snapshots, its sprites with glowing eyes) [built: 30 health, three
  staples or two swings of the mop; three on the ground floor's open-plan
  office, then twelve over the whole floor for playtesting (10 Dec 2026:
  none in the lobby, so the start is safe; the rest in the open plan, the
  east office, the gents, the corridor and each room off it, two at the
  meeting; nine more boxes of staples about; then five water coolers, not
  three (125 health a player before the power's on, the only healing until
  health pickups are built), and sofas in the lobby, the open plan's east
  side, the meeting room)]; 2 senses and memory [built: `shared/ai.py`; in the dark
  (the power off, away from an exit sign's glow) a Drone sees only 3 cells
  (decided 8 Dec 2026); 21 Dec 2026, after play: 9 cells in the light, 2
  in the dark (were 12 and 3: it spotted you from too far)]; 3 goals and movement [built: `shared/brains.py`
  (idle, return, recoil, chase, investigate, search), `shared/steering.py`
  (routes with a step's climb, turning, keeping apart, sidestepping when
  stuck, opening unlocked doors); its shuffle drawn by distance moved;
  through a doorway it lines up on the middle first, since the gap is
  barely wider than it (aimed at a jamb it ground on it: crossing from
  an angle took 6-9 s, now under 3)]; a staple gun (on the reception desk,
  by the blue pass) and a box of staples just inside the ground floor's
  doors, to try on them (for testing: the floor starts with only fists in
  the long run; since 20 Dec 2026 it does, the gun behind the green pass,
  since 22 Dec on the secretary's desk);
  4 the melee attack [built 10 Dec 2026: the swipe, an `EnemyAttack`
  (registered, by name, as types are); the attack goal starts one at
  someone it can see in front of it within 0.5 cells (centre to your
  body's edge): a 0.45 s wind-up (0.25-0.45 s since: below), both arms
  raised over its head (it stops, turning after you at half its rate),
  the strike (10 damage, on
  everyone then within 0.6 and 40 degrees either side, the mop's rules:
  walls and shut doors stop it; players only), a 0.7 s recovery; one
  standing still takes ~8.5 health a second. Back off in the wind-up
  and it misses (you're twice its speed). A hit that stuns it (its pain
  chance) cancels the swing: recoil outscores everything. Your death
  says "An Office Drone killed you"; no frag to anyone. Drones in a
  doorway: left as they are until the swipe's been played (a shove
  later, if they still get in the way)]; after playing it (11 Dec 2026:
  "a bit too direct", the wind-up too slow, hits should knock them back
  and show more) [built]: chasing someone in sight it swerves, up to 30
  degrees either side of straight on its own rhythm (1.6-2.6 s) and
  leaning to its own side, fading out as it closes (none within 0.8 cells
  between bodies, none by a doorway), so a group comes at you spread out;
  each walks at its own pace (its type's give or take 12%); its wind-up
  is 0.25-0.45 s, each swing its own (from its id and when it started:
  the client works out the same, nothing more is sent), so you can't learn
  the beat and the shortest are hard to dodge on reaction alone; a hit
  shoves it back 0.02 cells a point of damage (a staple 0.2, the mop 0.5),
  a slide over a fraction of a second that walls stop, not walking while
  it slides; and it flashes red for 0.1 s, on every hit, stunned or not.
  5 the debug overlay, and tuning with several on the ground floor (and
  the benchmark) [built 11 Dec 2026, tuning waits on playing it]: F4
  (`ai` in the keys) shows the automap larger (128 pixels), the whole
  floor revealed, and each enemy on it: a dot and a line the way it
  faces, coloured by its goal (idle grey, return steel, investigate teal,
  search purple, chase orange, attack red, recoil pink, keyed at the
  map's side), its sight cone (dashed; 2 cells in the dark), the route
  it's taking (dashed, in its goal's colour: the next 40 steps of
  `Routes.toward`) and where it thinks each player is (a cross). Routes
  and memories are the server's alone: single-player draws them, a
  client joined over the network draws dots, facings and cones only.
  The benchmark: `python -m ok_doomer.server.bench` (DESIGN.md,
  "Enemies: what they cost").
- **Modes**: enemies appear in co-op. Deathmatch ignores enemy things in the
  map, like other mode-specific things.
