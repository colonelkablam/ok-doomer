# Level design rules and limits

What a map can contain, where things can go, and what the engine can't do.
Written for hand-built maps now, and as the rule set for a procedural map
generator later: every rule here should become an automatic check.

All numbers come from the code (`ok_doomer/shared/config.py`, `mapfile.py`,
`things.py`, `modes.py`); if this file and the code disagree, the code wins
and this file needs fixing. File format details: `DESIGN.md`, "Map format".

## Scale

| Thing | Size |
|---|---|
| A cell | 1 x 1, square: 2.7 m (a cell is as wide as a storey is tall) |
| A storey (default ceiling) | 1 wall = 8 height units = 2.7 m |
| A height unit | 1/8 wall, ~34 cm |
| Heights in a file | `0`-`9`, then `a`-`z` = 10-35 units (max ~4.4 storeys) |
| Wall types | `1`-`9`, then `a`-`z` = 1-35 |
| Furthest you can see | 64 cells (rays stop there) |

**Walls are whole cells.** There are no thin walls: a partition, a window or
a door is a full 2.7 m cell drawn with a texture. Doors and windows are only
textures (none open yet). Plan rooms on a grid where every wall costs a cell.

## Cells: what each one can be

| Kind | How | Walkable? | Notes |
|---|---|---|---|
| Open floor | `.` in `[walls]` | yes | Floor is always 0. A `[floor]` value here is an error |
| Full wall | wall type, `[floor]` 0 (or >= its ceiling) | no | Drawn from the floor to the ceiling of the space in front |
| Low block / raised floor | wall type, `[floor]` 1 .. ceiling-1 | on top, if you can get up | Desks, counters, platforms. Sides use the wall type's texture |
| Stairs (`h`) | `h`, `[floor]` = height at the top edge, `[facing]` = uphill | yes, from the low end | Rises 4 units across the cell. Two cells = a storey |
| Balcony (`i`) | `i` + `[floor]` | yes | Railing on every edge that drops more than a step |

**One floor and one ceiling per cell.** No room over room, no overhangs you
can walk under, no bridges over a walkway. A balcony is solid underneath.
Different storeys of the building are separate maps.

## Moving around (what the player can do)

| Ability | Limit | Map consequence |
|---|---|---|
| Fit through a gap | Collision box 0.5 x 0.5 | Any 1-cell gap fits |
| Walk up a step | Rises up to 1 unit (0.125) | Steps of 1 unit, or stairs (`h`) |
| Jump onto something | Apex 0.30 walls | 2 units (desk) yes; 3 units (counter) no. Furniture whose top is at most 0.30 (a toilet, a sofa, a coffee table, a vanity counter, basins, a tall bin) can be jumped onto and stood on |
| Walk upright | Body 0.67 | Needs ceiling - floor >= 6 units |
| Crouch | Body 0.42 | 4-5 units of headroom: crouch-only (crawlways, low bulkheads) |
| Stand on a desk | Desk top 2 + body 0.67 | Needs ceiling >= 8 over a desk (the default is fine) |
| Fall | No fall damage (yet) | Any drop is survivable; only railings stop you |
| Climb stairs | Only from the low end | The cell before a stair's low end must be at the low height; stair sides block if more than a step |
| Look up/down | +/- 25 degrees | Very tall spaces and deep drops are partly out of view |

**Getting onto raised floors:** by 1-unit steps, by stairs, or by jumping (2
units at most). Anything higher with no stairs is unreachable.

## Things

Any thing can say `alone=yes` (there only when playing alone) or `alone=no`
(never then), for a floor that differs with classes and without
(`world.for_mode`; the ground floor's keyboard, 28 Dec 2026). The map
checker walks such a floor both ways.

| Thing | Purpose | Rules |
|---|---|---|
| `coop_start` | Where co-op players arrive | Exactly 1 for co-op. On open floor or a raised floor, never in a full wall. The first player stands on it, the others beside it as walls allow (`shared/spawn.py`), so leave a body width (half a cell) clear round it. In a lift car there's no room beside: arriving players share the spot (harmless while players don't collide; a wider car if that changes) |
| `exit` | Co-op level exit (drawn as a hanging EXIT sign) | Exactly 1 for co-op. Must be reachable on foot from `coop_start` |
| `dm_spawn` | Deathmatch spawn | At least 4 for deathmatch. Reachable; spread out (see checks) |
| `desk`, `water_cooler`, `filing_cabinet`, `ficus` | Blocking furniture | Square footprints, half-widths 0.32 / 0.12 / 0.16 / 0.16. Cabinets, coolers and ficuses are box models; things rest on a cabinet's top (a mug, say): against a wall use `at=` (it turns them to face into the room); a ficus in a corner `at=nw` etc.; the ficus's crown spreads wider than its footprint |
| `mac` | Macintosh SE/30, keyboard and mouse | Put it in a desk/counter cell; it stands on the top. Its angle is where the screen faces (towards the sitter): in a pod, 270 on the north half, 90 on the south. Solid boxes: costs more than a sprite per thing in view, fine for dozens. Its screen is blank until the power's on; `circuit=emergency` (also on `pc`) keeps it lit in a power cut: use it for one that matters (security, reception) |
| `welcome_sign` | "Boomer Industries" in lit letters | Stand it just in front of a wall's face (e.g. x = 7.99 for the face at 8), angle out of the wall. About 4 cells wide, 1.09 to 1.46 storeys up: needs a two-storey wall |
| `reception_desk` | Two-level reception desk | Angle: the way its front (the visitors' side) faces. 1.84 cells long, 0.61 deep (0.31 in front of its position, 0.30 behind). Things placed over it rest on it: the ledge (front 0.17 cells) or the work surface (behind). Leave the receptionist a way round to the back |
| `pass_blue`, `pass_green`, `pass_red`, `pass_gold` | ID passes: staff, stationery, facilities, executive | Walk over (or reach) to take; the team shares it. On a counter or desk, put it within 0.5 of the edge you approach from (you're stopped at the edge; reach is 0.75 from your centre, 0.6 up). Behind a counter on the desk is fine if it's that close: the ground floor's blue pass is on reception's desk, past the counter |
| `door_lift` | Lift doors and the floor's exit | The lift is one cell off the lobby: put the door in that cell, angle out of it (towards the lobby); the cell is the car, its doors on the lobby line. Ceiling `6`, area `c`, a `ceiling_light` in it (main circuit: dark until the power's on). Wall it in with `k`: the cell behind, [facing] towards the car (its mirror); the cells either side, [facing] away from the lobby (their lobby faces take the lobby's look). Co-op needs a lift or an `exit`. `car=B3` (any floor of `shared/building.py`): where its car waits as the floor starts (default: here), so a call makes it travel and count. `lock=gold`: the pass needed to call it or send it up (an executive floor). A floor the team arrives on by lift has its `coop_start` in a car (facing out): that car's here and opens after a second |
| `door_hinged`, `door_double`, `door_sliding` | Office door / double office doors (use to open) / automatic glass doors | In a doorway cell: open floor between two full walls, the doorway one cell wide. Angle: across the doorway, the way it opens: hinged and double towards the corridor (they stand at the room's end and swing out into the doorway), sliding towards the room (they stand at that end); see Doors and corridors. Give the doorway cell a ceiling of `6` (a lintel at ~2 m: the face over the door). `lock=blue` (or green, red, gold): opens only for a team with that pass; card readers appear beside it. Not in a two-storey cell, and nothing blocking within a cell either side |
| `breaker` | Main breaker: restores the power | `at=` a solid wall (not a window) (a wall-mounted isolator: it blocks 0.24 out from the wall, its lever's reach, 0.44 wide; its keep-clear mat in front doesn't block). A map with one starts on emergency lighting: put `exit_sign`s over the main doors on the way there (and out), including the plant room's, so the route is lit in pools. Put it behind a lock (the plant room), before the lifts |
| `executive_desk` | The boss's absurd desk, with its chair (box model) | Mid-room, two cells long across its facing: angle = towards visitors, the boss's chair behind it (1 cell back). Leave a cell clear round it. Things on it rest on its top: put a pass within 0.5 of the visitors' edge |
| `phone` | 1980s desk phone (box model, 3 boxes) | On a desk, angle towards its user (as a Mac: +x is the user's side), clear of the Mac and keyboard. Keep them few (the boss's desk, reception) |
| `pc` | Late-80s PC with a green screen (box model, 5 boxes) | The boss's computer, in place of a Mac: on a big desk (it's ~0.3 wide, ~0.45 deep with its keyboard), angle towards its user as a Mac. The IT Guy's charge source (GAME.md, "Specials"): 60; reach it from the desk's front |
| `chair` | Office swivel chair (box model, 4 boxes; blocks, radius 0.1) | One per sitter: ~0.25-0.36 out from the desk edge in front of their Mac, angle towards the desk; nudge each a few cm and turn it up to ~30 degrees at random so a row looks used. Between a pod and a wall one cell away, keep chairs at least 0.6 from the wall so a player (0.5 wide) gets past |
| `poster` | A poster or picture, `kind=` synergy, teamwork, excellence, employee_mar/apr/may, founder, accident, high_voltage, plan; washroom door plates gents, ladies; wash_hands; door plates stationery (STATIONERY / PRINT ROOM) and store (STORE / STAFF ONLY); the store cupboard's exhibit labels caretaker and it_guy (wide) | `at=` the wall it hangs on, at one of the wall cell's three **slots**: a third of the way along each, their middles at 1/6, 1/2 and 5/6 (e.g. `y = 5.17, 5.5, 5.83`), one poster to a slot (decided 10 Dec 2026: a generator dresses a wall by picking a wall cell and a slot). Every poster is at most a slot wide (0.33); the wide ones (the founder's portrait, the exhibit labels caretaker and it_guy, high up: 0.83-0.98) take the middle of their wall cell, nothing else on it. Loading a map checks all of this. Three on one wall cell make a set (the employees of the month). Hang a `plan` by each way in (it draws the floor, marking where it hangs) and a `high_voltage` by the plant room door and its breaker, so the power is signposted. A `gents` or `ladies` plate on the corridor wall beside each washroom door |
| `server` | Minicomputer cabinet, `kind=tape` or `disk`; its lamps blink once the power's on | In the plant room (or a computer room): `at=` a solid wall, in a row 0.38 apart (0.38 wide, blocks 0.36 out). Leave the breaker and the way to it clear. Each is the IT Guy's charge source (15, with the power on) |
| `cubicles_two` .. `_five` | Toilet cubicles: a run (0.6 wide each, five across a 3-cell wall; 0.9 deep; doors 0.52 between fixed returns), `kind=gents` or `ladies` (the feet under the ENGAGED door). A player fits in one; doors open on use, swinging out a quarter turn, hinged on the run's +y side (your left as you face it) | `at=` the wall they back onto (the run's middle where you write it along the wall); a run of five fills a 3-cell wall exactly. Keep 0.6 clear in front for the doors (an open one stands 0.52 out), urinals and basins included. Put nothing where the end doors fold back: a run's first door (its +y end) lies along that end's wall |
| `urinals_two`, `_three`, `_four` | Urinals, screens between and at the ends (0.36 apart, 0.26 out) | `at=` a wall; runs can sit end to end. Gents only |
| `basins_two`, `_three`, `_four` | Vanity unit: basins (0.3 apart, 0.26 deep), a mirror over it | `at=` a wall |
| `bin_clinical` | A clinical waste bin: bright yellow, a biohazard sign and CLINICAL WASTE on its front and back, a pedal lid (0.24 wide, 0.18 deep, ~70 cm; blocks). The Caretaker's charge source (GAME.md, "Specials"): 50 | Washrooms (by the cubicles) and lounges, against a wall with `at=`, its sign facing out (angle: the way it faces). Count it in the floor's charge (Planned rules, "Supplies") |
| `bin`, `bin_tall` | Office bin, `kind=` steel (default), wood, orange, chrome (0.18 wide, 0.13 deep, ~50 cm; blocks). `bin_tall`: the same, ~80 cm, 0.22 wide, 0.17 deep | Steel in offices and service areas, wood in the executive suite, orange in break areas and corridors, chrome in washrooms (one in each). Small ones beside desks; tall ones in lounges, corridors, washrooms and plant rooms. Against a wall (`at=`, its RUBBISH front then faces out) or on the floor beside a desk or a pod's end; keep it out of aisles: the aisle between a wall and a pod's chairs has no room for one |
| `hand_dryer` | Hand dryer (0.11 wide) | `at=` a wall, near the basins, in a row about 0.23 apart; doesn't block |
| `wet_floor_sign` | Yellow CAUTION WET FLOOR A-frame | Anywhere on a floor, any angle; blocks (radius 0.08) |
| `mop_bucket` | Yellow mop bucket on castors, wringer at its back | Anywhere on a floor; angle = the way its front (CAUTION) faces; blocks (radius 0.11) |
| `drone`, `manager` | Enemies (co-op only): the Office Drone, the Middle Manager | In an open cell, angle = the way it faces at the start. `drops=pass_<colour>`: it carries that pass, out of sight, and drops it where it dies (the checks count it as reachable where the enemy starts). The Manager throws from 6 cells: give it a room at least that deep |
| `sales_manager` (and any boss: shared/bosses.py) | A floor's boss (co-op only), holding its lift pass (`drops=pass_<colour>`) | One a floor, in its own room: it charges up to 8 cells in a straight line and its slam's ring goes 5 cells out, so a room ~8 cells or more across, with cover (a desk, cabinets) and the floor's charge sources near; it stands its ground at 4 cells and throws from 12. On floor 1: the sales conference room, 11 x 15, four pillars and a 3 x 2 table (the break room, 11 x 4, was too cramped in play) |
| `sofa_two`, `sofa_three`, `sofa_corner`; `coffee_table`; `fern` | Lobby seating: modular sofa runs (0.28 a seat, 0.32 deep) and a corner unit; a low table; a small fern | Angle = the way the sitters face, backs against a wall. Make an L: a corner unit in the room's corner (backs west and north at angle 0), runs either side of it, the table in front, 0.2 or so clear of the seats (a nook: you needn't fit between). Keep it out of the way in: the map checker tells you if it cuts the route. The fern on the table: it rests on its top |
| `coffee_cup` | A cup of coffee: a pickup, +5 coffee | On a desk, counter or filing cabinet's top (0.55, ~1.5 m: in reach from the floor, which reaches 0.6 up), within reach of where a player stands (0.75 from their centre: near the edge they walk up to), clear of the Mac and keyboard; angle turns its handle. A few on a floor, not every desk |
| `staple_gun`, `mop`, `keyboard` | Weapons: walk over one to take it (it stays for the next player). In co-op the mop and the keyboard are classes' (shared/roles.py): the first you take makes you its class, the other then isn't yours; put one of each where a run starts (the ground floor's store cupboard), and not on later floors (a boss's floor has their heavy weapons instead: "Supplies"). They spin and hover; don't block | On open floor or a raised floor, in the open (they're seen by their spin). Deathmatch: one of each per arena is enough (weapons stay); put the staple gun somewhere contested, not on the high ground |
| `staples` | A box of staples: staple gun ammo; doesn't block | A few round the map, some on the high ground (it's taken and comes back) |
| `vending_machine` | Snack machine: a health dispenser (10 a use, 40 a player), working once the power's on | `at=` a solid wall (0.36 wide, blocks 0.3 out): in a corridor where it widens, a kitchen, a break area. Not on the critical path: it's a reward |
| `coffee_machine` | Hot drinks machine: a coffee dispenser (10 a use, 30 a player), working once the power's on | As the vending machine, the same size; the two side by side in the lobby (Planned rules) |
| `exit_sign` | Green EXIT sign over a door, always lit; in a power cut, a dim emergency light (a pool ~1-2 cells round it) | At the face of the wall over the doorway, on the side people leave from (e.g. x = 9.02 for a doorway whose office-side wall face is x = 9), angle out of the wall. One per main door on the route: office -> lobby -> street, and the plant room. Over glazed doors that run up to the storey line (the entrance's), `kind=transom`: on the transom bar above them, not on the glass |
| `ceiling_light` | Light panel in the ceiling; lights the room (baked light map). `circuit=emergency`: stays lit without power | Marks the cell; drawn at that cell's ceiling height. Space them 3-6 cells apart for pools of light with darker gaps (every 2 cells saturates a room flat). Light stops at full walls, goes through doorways, and reaches ~6 cells. A room with none sits at ambient (dark): use that on purpose |
| `spotlight` | A display spotlight: a black can on the ceiling, on its own battery (lit in a power cut), a tight pool of light straight down (~0.35 cells; Rendering, Lighting) | Over what it shows (the store cupboard's exhibits), a storey's ceiling (it's drawn at 1.0). A few at most: each is a light map patch |

- Positions are cell coordinates (`3.5` = centre of cell 3). Use cell centres
  unless there's a reason not to.
- **Blocking furniture in a 1-cell-wide passage blocks it completely**: the
  player is 0.5 wide and any footprint leaves less than that. Keep blocking
  things out of 1-wide corridors, balcony walkways and the cells at the top
  and bottom of stairs.
- Things in a low-block cell stand on its top (on stairs, on the slope).
- Unknown thing types are a load error.

A map says which floor of the building it is with a `storey:` header (G if
none: `shared/building.py` has the floors, and which have maps). Taking a
lift up loads the next floor up that has one.

Supported modes are derived from the things: **co-op** needs a `coop_start`
and an `exit`; **deathmatch** needs at least 4 `dm_spawn`s.

## Furniture and layout conventions

- **Desk pods**: rows of `d` cells (two desks back to back), `[facing]` `n`
  (sitters north and south) or `e`. Leave an aisle along both long sides for
  the sitters. A row of identical cells is drawn as one (cheaper; see
  Performance). `j` is the same with cubicle screens (a booth per sitter):
  give neighbouring cells in a row the same facing so their shared edge has
  one screen. Screens block you on the desk tops; under a storey-high
  ceiling you can't jump over them from a desk (no headroom), so a `j` pod
  is no desk-top route, only booths. Under a tall ceiling they can be jumped.
- **Single desks** `c` face where you sit; **executive desks** `b` likewise.
- **Areas** (`[areas]`): mark every open cell of a room with its kind of
  space: `e` the boss's suite, `l` the entrance and lift lobby, `s` plant
  rooms and back corridors, `w` washrooms, the rest office (default). Build room walls from
  plain `#` and let the areas dress them: a wall between two areas shows
  each side its own look. Use an explicit wall type only for something
  that's the same from both sides (a window, brick, the curtain wall).
  Doorway cells take the area of the room they open from (the floor changes
  under the door). Keep areas to whole rooms: a change of carpet mid-room
  looks like a mistake.
- **Against walls and in corners** [built]: give a thing `at=` and let it
  place itself (DESIGN.md, Map format): `at=w` (or `n`, `e`, `s`) stands it
  0.01 off that wall of its cell, facing out of it, at the position along
  the wall you wrote; `at=nw` (or `ne`, `sw`, `se`) puts it in that corner,
  turned as you wrote it (plants get a random turn); it mustn't face into
  either of that corner's walls (a load error: in `at=se` face west or north).
  Write the cell's
  centre for the axis it snaps, e.g. `server 12.5 13.4 0 kind=tape at=e`,
  `ficus 1.5 1.5 0 at=nw`. Use it for everything that stands against a
  wall: servers, cabinets, coolers, vending machines, the breaker,
  posters, plants in corners. The generator should always use it. It
  needs a full wall in that cell beside it, so signs over doorways (the
  wall over a doorway is the doorway's cell) are still written by hand.
  Leaves reaching past a wall are hidden by it.
- **Macs on desk pairs** go at the sitter's end of each half, at (0.68,
  0.25) and (0.32, 0.75) of a north/south pod's cell (a quarter turn for
  east/west), facing their sitter: the tops' paperwork (`areas.desk_top`)
  keeps to the other end of each half, so a Mac elsewhere sits on it.
- **Desk-top things** (`mac`): turn each a few degrees off square (3-10 deg,
  either way, varied between neighbours), so a row of them looks used rather
  than lined up, and nudge it 0.02-0.06 cells along the desk (up to 0.015
  towards or away from the sitter). Keep the turn under ~12 deg: the
  keyboard turns with the Mac and would reach past the desk's edge. Every
  corner of the Mac, keyboard and mouse should stay ~0.05 inside the cell.
- **Counters**: wall type `2`, height 3: too high to jump onto (cover).
- **Tall spaces**: `[ceiling]` `g` (16) for two storeys. Generated floors:
  the boss's room (`build.TALL`; the user, 31 Dec 2026). It costs about 4 ms
  a frame there (9.4 to 13.2 ms, worst view 17.8, on the cloud VM). Walls get their
  upper-storey texture above one storey; a bulkhead face appears where the
  ceiling drops.
- **Two-storey glazing**: `f` (curtain wall); main doors `g`.
- **Balconies**: `i` at 8 (one storey) along a wall, reached by two stair
  cells arriving level with it.

## Doors and corridors

Walls are whole cells (2.7 m thick), so every door is in a doorway cell: a
one-cell gap in a wall line. The door stands at the end of it on the side
it opens into, flush with that room's wall; the rest is a recess on the
other side. The rules that follow from that, for hand-made and generated
floors:

1. **Doors are flush with rooms, recessed off circulation.** A door between
   a corridor (or the lobby) and a room stands at the room's end of the
   doorway: the room gets a clean, flush wall with the door in it; the
   corridor gets a one-cell recess. Hinged and double doors face the
   corridor (they swing out, into the recess, never into the corridor
   itself); glass sliding
   doors face the room. Between two rooms, the door belongs to the more
   private one (the boss's office off his secretary's).
2. **Lift doors are the exception**: flush with the lobby (they face out of
   the car), as real landing doors are, the car behind.
3. **The doorway cell belongs to the corridor**: its area, a `6` ceiling
   (the lintel), and its side walls are door linings (automatic).
4. **A room at the end of a corridor**: the corridor's last cell is the
   doorway, its door flush with the room's wall.
5. **Corridors at least 2 cells wide**, so co-op players pass and fights
   have room. Door recesses are cover: step into one to break line of
   sight, or wait in one; a natural place for enemies to lurk.
6. **No door in a two-storey cell, nothing blocking a cell either side.**

A future option, if 2.7 m walls feel too thick for offices: thin walls on
cell edges (Doom's linedefs), which the ray caster would test as it
crosses each grid line. Not needed for the rules above.

## Performance budget

60 fps means 16.7 ms per frame. Current costs on the ground floor (32 x 24):
rooms and corridors ~6-8 ms, desk pods with Macs ~11 ms, the two-storey
lobby with stairs and balcony ~16 ms (on the cloud VM; faster desktops have
more headroom).
What costs:

- **Changes along a ray.** Every time a ray crosses into a different kind of
  space (a desk, a raised floor, a different ceiling) is another layer of
  drawing. Keep views to roughly 5 or fewer such changes. Runs of identical
  cells (same type, height, ceiling, facing) count as one.
- **Large open spaces full of low blocks** (big open-plan floors with many
  pods, tall rooms with balconies) are the most expensive. Break long
  sightlines with full walls.
- **Map size**: no hard limit, but rays stop at 64 cells; keep maps within
  about 48 x 48.
- Lights and sprites are cheap to draw; dozens are fine. Lighting (the baked
  light map) costs ~1.5-3 ms per frame regardless of how many panels. Box models (Macs) and
  stairs (8 boxes per cell) cost per box per column: dozens of boxes in view
  are fine, hundreds aren't.

## Checks a generator (or a hand-made map) must pass

1. **Loads**: `parse_map` succeeds (valid characters, things not in walls,
   raised floors have a wall type, ceilings above floors).
2. **Modes**: co-op ready (1 `coop_start`, 1 `exit`) and/or deathmatch ready
   (>= 4 `dm_spawn`).
3. **Can be finished** [built: `shared/validate.py`; run
   `python -m ok_doomer.shared.validate maps/<name>.map`]: from `coop_start`,
   walking by the game's own movement rules (steps up to 1 unit, stairs
   from the low end, a jump onto a desk but not a counter, railings,
   furniture and screens in the way), every locked door's pass is reachable
   before the door it opens (no pass behind its own door), the `breaker`
   (if any) is reachable, and a lift car (with the power on) or an `exit`
   after them all. It says what's wrong in a sentence. A test runs it on
   every map in `maps/`.
4. **No blocked passages**: covered by 3 where it matters (furniture that
   cuts off the route fails it); still worth keeping blocking furniture out
   of 1-cell-wide passages and the ends of stairs. Deathmatch spawns
   reachable from each other [built: `check_arena`, with check 7's
   spacing; `check_map` runs the checks for each mode a map supports].
5. **Stairs are well formed**: the cell before the low end is at the low
   height; the cell beyond the top end is level with the top (a landing,
   balcony or raised floor).
6. **Desks and pods**: every `d` has an open aisle cell on both long sides;
   every `c`/`b` has an open cell on its front.
7. **Spawns**: `dm_spawn`s at least 4 cells apart [built]; none on a
   1-cell ledge or in a crouch-only space.
8. **A walk to the end**: on a made start floor, the way from `coop_start` to
   the `exit` above a minimum. A run's floors come and go by one lobby, so
   there it's the walk to the boss that counts ("Checks for a run's
   floors", below).
9. **Pickups on furniture in reach from beside it** [built: `out_of_reach`,
   in both modes' checks; the user, 21 Dec 2026]: anything lying on a desk,
   table, counter or cabinet top (up to 0.6, what a player reaches from the
   floor) can be taken standing beside it, not only by jumping up: within
   0.75 of the centre of where a player stands. Put it near the edge
   you'd walk up to. And everything to take or use (pickups, coolers,
   machines, charge sources) can be got to at all [built 31 Dec 2026; it
   found two cups at the back of the arena's kitchen counter, 0.8 away].
10. **Performance**: estimate changes-of-space per ray over a sample of
   viewpoints; reject layouts that exceed the budget.

Those marked built are in `ok_doomer/shared/validate.py` (standard library
only, so the server can check a generated map too).

### Checks for a run's floors

[built 31 Dec 2026: `shared/run_checks.py`, `check_run_floor`; the command
line runs it on any map with a boss.] What a run's balance counts on, for
generated floors and for `floor1.map`, which stands in if the generator
fails:

- it can be finished **walking**: nobody has to jump a desk;
- **the boss** is 20 cells' walk or more from the lift, in a room of 10 x 11
  or more, with 3 cells of cover standing in it (pillars, a table), and
  can walk to most of it;
- **no enemy within 8 cells' walk of the lift**: the dead come back there;
- **every enemy can walk to the lift** (so to the players), its doors open,
  and has **room beside it** for a team of eight's extras (Enemies by team
  size, below);
- **the contract**, if there's one, is outside the boss's room and at least
  4 cells off the shortest way to him.

The numbers are constants at the top of the file, to tune in play.

## Level structure (later)

Two options, from the brainstorm:

**A. The tower** (recommended first). One map per floor of the office block,
ground floor to the penthouse boss fight. Each level: arrive by the lift
(`coop_start` in the lift lobby), find the way to the lift or stairwell up
(`exit`). Fits the setting, every level is a bounded map the existing engine
handles, and the networking plan already sends the map to clients on join:
the server generates a floor from a seed and sends it (or just the seed and
generator version, if generation is deterministic).

**How a floor's laid out** (agreed 31 Dec 2026) [built:
`shared/generator/`, `generate(seed, storey, team)`]:

1. A plate of 36-40 x 24-28 cells, or on its side.
2. The corridors first, two cells wide: a spine, an L, a T or a ring
   (`plan.SHAPES`), the whole floor then mirrored and turned at random.
3. What's left is cut into rooms, each touching a corridor; the ones to
   fight through get a doorway on each corridor they touch, two on a long
   wall, so a fight can go round.
4. Rooms get their uses: the lift lobby at one end; the boss's room at the
   other, 11-13 cells wide, its double door locked (red); the big ones left
   are the work area and a meeting room; then a break room, Gents and
   Ladies, a supply room and offices. Lobby doors slide; the work area and
   the break room are open doorways.
5. Each is furnished by a function for its use, fitted to its size
   (`furnish.py`). At most six pods of desks in the work area, partitions
   past that: Macs are slow to draw. Cells by a doorway stay clear, and so
   do pillars. A theme changes the mix, so far one: Accounts (floor 2,
   `FloorRules.filing`) has fewer desks, banks of filing cabinets (`m`,
   height 4: you see and shoot over them, and can crouch behind) where the
   rest would be, and twice the cabinets against the walls.
6. Enemies, the boss and supplies (`stock.py`), by the run's schedule
   (`schedule.py`; DESIGN.md, Runs). Four Drones are in the boss's room;
   the red pass is on an office's or the meeting room's table, a Manager by
   it. The team changes only which weapons and boxes lie about: walls,
   furniture and enemies are the same for the same seed.
7. The checks above. Failed: again, from the next numbers; failed too often:
   `floor1.map`.

Why corridors first: cutting the plate into rooms (binary space partition,
the first sketch here) gives rooms opening off rooms and no real corridors;
fixed templates look familiar after a few runs. It writes ordinary map
text. Each stage draws from random numbers of its own (`shared/seeds.py`),
so changing where ammo goes doesn't move the walls.

To look at some (`client/floorplan.py`; `--text` writes the map file too):

```bash
python -m ok_doomer.client.floorplan --seed 1 --count 12 --out out/floors.png
```

To play one (alone; `--loadout it_guy` for a class with its weapons):

```bash
python -m ok_doomer.client --storey 1 --seed 5
```

It takes a few seconds to start: about 30 ms to make a floor, 1.5 s to check
it (Claude's cloud machine). In a run that's spread over the floor below
(DESIGN.md, Runs, "When").

**B. Endless crawl**: an open map generated in chunks as players move, to a
final boss. Much more work: the map stops being a fixed object (the renderer,
collision and pathfinding all assume one), chunks must be generated
identically on server and clients or streamed, and co-op players far apart
need different chunks loaded. Possible later, but A first.

## Planned rules [planned, 20 Dec 2026]

From the new roadmap (DESIGN.md, Milestones), for the generator and for
made floors alike:

- **A boss's room**: every floor has a head of department holding the
  lift pass (GAME.md, Enemies), so a room for the fight: big enough to
  move round them, cover in it, reached after most of the floor.
- **Pass names** [option, parked 21 Dec 2026; GAME.md, Pickups, "Colours,
  not names"]: passes are colours only. If wanted, an optional
  `name=` on a pass thing (the room its door opens: `stationery`,
  `archive`), on the card and in messages beside the colour; the
  generator would name each after the room behind its door, or not at
  all. Colours stay the identity: locks, the HUD, the card readers.
- **The lobby** (decided 27 Dec 2026, changed 31 Dec): every floor starts in
  its lift lobby, with plain sliding doors to the rest. No enemies in it or
  near it: it's where the dead come back. (It was to be locked, its key or
  switch inside. But enemies get through sliding doors once they're
  unlocked, so it protected nobody, and a key beside its door is no
  puzzle.) They may still chase you in. A stock area in it: a coffee
  machine and a snack machine (floor 1's are built). Both need the power
  on: on a floor that starts dark they're dead till the breaker's thrown.
- **Power** (31 Dec 2026) [built 1 Jan 2027: `FloorRules.dark`]: floor 1 is
  lit; floor 2 starts in a power cut, so the two play differently. The
  breaker's in the supply room, its door plate a high-voltage sign, at
  least 25 cells' walk from the lift (about 35 as a rule; the boss is about
  50). Exit signs, the only light, are over the lobby's doors and the
  supply room's (both sides), the boss's from the corridor and the work
  area's from inside. Till it's thrown: no lifts, no drinks or snack
  machine, no charge from the servers; and enemies see only 3 cells. The
  floor's contract isn't in the supply room, as everyone goes there.
- **What a team sees** (decided 27 Dec 2026): class supplies (heavy
  weapons, their ammo) only for the classes in the team. Coffee and
  staples are the team's: one pickup, whoever takes it. The team
  is fixed once the lift goes up (28 Dec 2026), so place only theirs.
- **Lives** (the user, 31 Dec 2026): on each even floor, one `contract` in the
  supply room or the like, worth a life for each player in the team. Off
  the main route, before the boss, never secret: the run's balance counts
  on it being found (DESIGN.md, Runs, "The run's schedule").
- **Enemies by team size** (agreed 28 Dec 2026, to tune in play) [built 28
  Dec 2026]: as many ordinary enemies again for each extra player, and 600
  more boss health for each (`health_per_player`, shared/bosses.py; it was
  300). A map has one player's worth: the rest are put beside each as the
  lift arrives (`shared/reinforce.py`), up to 3 cells off, so leave room
  round them. Not on the ground floor: people are still joining. Floor 1
  has 8 enemies alone, 57 for eight players; a tick of the server then took
  1.6 ms, 3.3 at worst in a hundred (of 16.7), on Claude's cloud machine,
  not the Pi. Scripted fights (27 Dec 2026; one room,
  heavy weapons, 4 Drones + 2 Managers for one player; 20-40 fights a row),
  health lost a player: alone 7% (Caretaker) and 12% (IT Guy); two
  against 1.5 times as many 5-8%, twice 7-12%, two and a half times
  13-19%; three against three times 9%. So as many again for each extra
  player is as hard as alone. The boss: alone 37-47%; two at 300 more
  health 18-28%, 600 more 29-43%, 900 more 41-64%. So 300 is
  too soft for two.
- **Supplies: ammo and charge on a boss's floor** [built 25 Dec 2026:
  `shared/supplies.py`, run by the map checker; the user: balance levels
  with the ammo and the special charges]. Worked out for each class, for
  one player, in points of damage:

  | | Caretaker | IT Guy |
  |---|---|---|
  | **Needs**: each ordinary enemy's health | x 1 | x 1 |
  | and the boss's health | x 1.5 | x 2 |
  | **Has**: a box of its heavy ammo | nails 200 | floppies 200 |
  | and each point of charge | 3 | 3 |

  What it has must be 1 to 1.65 times what it needs. (`floor1.map`: four
  Managers, three Drones and a boss of 600. The Caretaker needs 1190, has
  six boxes and 100 charge: 1500. The IT Guy needs 1490, has seven and
  120: 1760.)
  To make a floor harder or easier, move within that range. Where the
  numbers come from: scripted fights (GAME.md, "The heavy weapons").
  Misses and splash are already in the needs: count rounds at full damage.
  - **Charge**: the IT Guy's sources (`pc` 60; `server` 15 each, with the
    power on), the Caretaker's (`bin_clinical` 50 each). Each class 100
    to 250 a floor, neither more than a third above the other. Spread
    out; reachable from the floor (E within a cell, facing it).
  - **Weapons**: only where the schedule puts them, now that dying doesn't
    cost you yours (the checker asked for all three on every boss's floor
    till 31 Dec 2026). Staples aren't counted: they're the slack (a box or
    two).
  - **Where**: about a third of the boxes in or by the boss's room, the
    rest on the way. The IT Guy carries 25 floppies at most (1000), less
    than a boss of 600 needs, so some must be there.
  - **Generated floors** (agreed 31 Dec 2026) [built]: the schedule's
    figure (1.3 on floors 1 and 2) give or take 0.15, as a box is worth
    200 and can't be split; so the checker's most is 1.65, not 1.5. Only
    the team's classes are counted and stocked. Alone, the run picks one
    heavy weapon; its ammo's counted without charge, which the Newb can't
    use.
  - **Health** (agreed 31 Dec 2026) [built]: 140 a player on a floor: 100
    round it, and the lobby's snack machine (40). `floor1.map` has 220, so
    this is harder: to tune in play.
  - **The Newb, alone, on `floor1.map`** [open]: he takes both classes' boxes and has no
    charge. On floor 1 that's 2600 damage of ammo, against the 1190 (the
    Caretaker's count) to 1490 (the IT Guy's) he'd need: about twice, where
    the rule is 1 to 1.5. Left so till it's been played; if it's too easy,
    fewer boxes alone.
  - **Together**, a box of nails or floppies is there for each player of its
    class, once (`Pickup.had`) [built 28 Dec 2026], as charge already was:
    the enemies grow with the team, and two Caretakers sharing one's boxes
    would run dry. So the count above, for one player, holds for each.
    Staples and coffee stay the team's: one box, whoever takes it.
  - A floor without a boss isn't held to it. The ground floor's charge
    (180 and 150) has its own test.
