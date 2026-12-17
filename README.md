# Courtyard House — agent-driven architectural visualization

A recreation of the "write Blender Python → render → look → fix" loop: the house is defined in
`spec/house.json`, rebuilt from scratch by scripts, rendered with Cycles on a CPU-only VM, and
iterated by inspecting the renders and a geometry check.

![Hero stills](renders/stills/contact_sheet.png)

| Output | File |
|---|---|
| Six hero stills, 1920×1080 | `renders/stills/*.png` |
| Contact sheet of the stills | `renders/stills/contact_sheet.png` |
| Camera tour, 12 s, 960×540, 24 fps, H.264 | `renders/tour/tour.mp4` |
| Dimensioned floor plan | `plan/floor_plan.svg`, `plan/floor_plan.png` |
| Built scenes | `scene/house.blend`, `scene/tour.blend` |
| Previews and geometry-check reports per phase | `renders/previews/phaseN/`, `renders/checks/phaseN/` |

## Brief

A single-story modern house of about 2,200 sq ft with 3 bedrooms, 2 baths and an office. An open
kitchen/dining/living room opens onto a walled garden through floor-to-ceiling sliding glass. Flat
roof with deep overhangs. White plaster, warm white oak, dark bronze window frames, polished
concrete floors. The garden has gravel paths, a few multi-trunk trees, grasses and ferns, a long
bench and an outdoor dining table. Northern California light, hero shots at golden hour. The
interior should look lived in: furniture, rugs, books, plants, pendant lights. Deliverables: six
1920×1080 hero stills, a camera tour sized to render in about 90 minutes, a contact sheet and this
README. It is a visualization, not construction documents: proportions are kept believable, and
nothing here claims code compliance.

## Assumptions

No answers to the questions below came back before setup finished, so these held.

1. **Plan type.** L-shaped, single story. A public bar along the north holds the open
   kitchen/dining/living room, the office and a laundry/mudroom. A private wing along the east holds
   three bedrooms, two baths and a corridor. The walled garden (about 11 × 13.5 m) sits in the inside
   corner, closed by 2.1 m plaster walls on the west and south.
2. **Size.** About 208 m² (2,240 sq ft) gross, measured to the outside face of the walls.
3. **Orientation and light.** +y is north. The street is on the north side. The great room's sliding
   glass faces south onto the garden. "Golden hour" means sun at azimuth ≈250° and elevation ≈10°,
   roughly late October around 5 pm in the Bay Area. The garden walls will throw long shadows across
   part of the garden at that angle. I'm keeping that because it reads as real.
4. **Construction dimensions.** Exterior walls 0.30 m, interior partitions 0.12 m. Ceilings are 3.0 m
   in the public bar and 2.75 m in the bedroom wing. One flat roof slab sits over everything, with
   overhangs of 1.8 m over the garden terrace, 1.2 m over the bedroom wing's garden side and 0.6–0.9 m
   elsewhere. Doors are 2.1 m high (the front door is 2.6 m).
5. **Not modeled.** No garage or carport, since the brief doesn't ask for one. Bathrooms get simple
   fixtures only, because no hero shot looks into them.
6. **Units and datum.** Everything is in meters. z = 0 is the finished floor. Garden grade is 8 cm
   below the floor and the terrace is 2 cm below it.
7. **Assets.** Poly Haven is blocked from this VM: the proxy refused both `api.polyhaven.com` and
   `dl.polyhaven.org`. Plants, rocks, textures and props are all procedural, and I'm not using any
   other asset host.
8. **Repo.** This repo also holds an unrelated ESPN script (`espn_rosters.py`). I've left it alone
   and put the house project at the root, as the paths in the brief ask.

## Open questions (unanswered; I went with the defaults)

1. Is the street-north orientation with the garden facing south OK, or do you want the glass wall
   facing west into the sunset?
2. Should I add a carport or garage on the street side? It's about +25 m², and I'll leave it out
   unless you ask.
3. I plan the camera tour as street → front door → great room → out through the glass into the
   garden (~12 s). Should it also pass through the bedroom wing?

---

## Rebuild

Everything is regenerated from `spec/house.json` by scripts; no state is edited by hand in Blender.
Setup used here: `python -m venv ~/.venv-blender && ~/.venv-blender/bin/pip install bpy matplotlib
pillow` (bpy 5.3.1, Python 3.13) and `apt-get install ffmpeg`. Set `PY=~/.venv-blender/bin/python`.

```bash
$PY scripts/plan.py                        # plan/floor_plan.svg + .png from the spec
$PY scripts/build_scene.py                 # empty file -> scene/house.blend (~7 s)
$PY scripts/check_geometry.py --out renders/checks/latest   # support, intersections, openings,
                                           # door swings, normals, rooms, section vs plan (~20 s)
scripts/previews.sh phase6 32              # 640x360 previews + top view + north elevation
$PY scripts/render.py --camera kitchen --res 1920x1080 --samples 64 --noise 0.01 --out k.png
scripts/stills.sh 64 570                   # the six hero stills (FORCE=1 re-renders existing ones)
$PY scripts/contact_sheet.py renders/stills/contact_sheet.png renders/stills/{approach,garden_glass,living_out,kitchen,primary_bed,dusk_exterior}.png
$PY scripts/build_tour.py --report         # scene/house.blend + spec['tour'] -> scene/tour.blend
scripts/tour.sh                            # resumable tour frames + ffmpeg encode (settings from spec)
```

`render.py` takes `--camera` (any key of `spec['cameras']`, or `tour` in tour.blend), `--res`,
`--samples`, `--noise` (adaptive threshold), `--out`, `--light golden|dusk`, `--lights
all|none|pendant,lamp,can,soffit[@level]`, `--exposure`, `--hide roof,ceilings,...`,
`--time-limit`, `--bounces d,g,t,tr` and `--frames a-b[:step]` (writes `frame_NNNN.png` into
`--out`, skipping frames that exist, so an interrupted job resumes). `scene/house.blend` and
`scene/tour.blend` are about 19 MB each and committed. Any `.blend` that passes 50 MB is to be
listed in `.gitignore` and regenerated with the two build scripts. There are no downloaded textures
to regenerate: every material is procedural.

## Render settings and times

All renders: Cycles on the CPU (4 vCPUs, 16 GB), OpenImageDenoise with albedo and normal passes,
AgX view transform with the Medium High Contrast look, persistent data. Golden hour is a 2700 K sun
at azimuth 249° and elevation 10° with the Multiple Scattering sky and a 7000 K white balance.
Dusk is the same sky with the sun 2.5° below the horizon and every interior light on.

**Hero stills:** 1920×1080, adaptive sampling up to 64 spp with a 0.01 noise threshold, full light
paths (diffuse 4, glossy 4, transmission 8, transparent 16), 570 s sampling limit. Times are wall
clock for the whole render from `renders/render_log.jsonl`. The log does not record whether the
living-room still hit the 570 s limit a few samples short of 64.

| Still | Camera | Lights | Time |
|---|---|---|---|
| `approach.png` | 27 mm from the street, northwest corner | none | 326 s |
| `garden_glass.png` | 22 mm from the garden | none | 390 s |
| `living_out.png` | 20 mm, +1.3 EV | lamps and pendants at 15 % | 586 s |
| `kitchen.png` | 24 mm, +1.3 EV | lamps and pendants at 15 % | 532 s |
| `primary_bed.png` | 18 mm, +0.9 EV | none | 510 s |
| `dusk_exterior.png` | 20 mm, dusk | all, full power | 506 s |

The six stills take 47.5 minutes in total. Quick previews (640×360, 16–32 spp) take 3–35 s each.

**Tour:** the brief asked for a tour that renders in about 90 minutes, for example 10–15 s at
24 fps and 1280×720. Measured steady-state cost of one frame (persistent data, so the scene loads
once per 48-frame chunk):

| Resolution | spp | Light paths (diffuse, glossy, transmission, transparent) | s/frame | Tour length in 90 min |
|---|---|---|---|---|
| 1280×720 | 16 | 4, 4, 8, 16 | 67–70 | ~3 s |
| 960×540 | 16 | 4, 4, 8, 16 | 38 | ~6 s |
| 960×540 | 12 | 2, 2, 4, 8 | 25 | ~9 s |
| 960×540 | 10 | 2, 2, 4, 8 | 18–23 (street, interior, garden) | ~10 s |
| **960×540** | **8** | **2, 2, 4, 8** | **~17** | **~13 s** |

The tour uses the last row: 288 frames, 12.0 s at 24 fps, OIDN, 0.03 noise threshold, pendants on
at 15 %. The final pass took 83 minutes, close to the 90-minute budget. Counting the stopped
first pass (37 min) and the proxy (2 min), the tour used about two hours of rendering in all.

## Known issues

Roughly in order of how much they show:

1. **The tour is 960×540 at 8 spp, not 1280×720.** At 1280×720 and 16 spp a tour frame takes
   67–70 s on this 4-vCPU VM, so 90 minutes buys about 3 s of video. I kept 12 s of motion and
   paid for it with resolution, samples and shorter light paths (see "Render settings and times").
   At 8 spp the denoiser smears reflections in the glass into soft blobs; the street-side windows
   in the first second show it most. I compared consecutive frames at a few spots and saw no
   blotches shifting between them, but I can't play the video at speed here, so judge the flicker
   by eye.
2. **Vegetation is procedural and stylized.** Poly Haven is blocked and I didn't use any other
   asset host, so every plant is generated. Leaves are flat cards. Up close the trees read as
   "good CG" rather than photographs, the grasses repeat, and the potted olive looks more like a
   generic indoor tree than an olive.
3. **The neighbourhood is generic.** Context trees are instances of three oak prototypes, there is
   a fence across the street, and the ground is flat to the horizon. There are no neighbouring
   houses, cars, street lights or utility poles. In a few views the flat ground shows under the
   canopies where a real Bay Area street would show houses or hills.
4. **The light is a photographer's choice, not a meter reading.** At 10° elevation the west garden
   wall shades most of the garden floor. The living and kitchen heroes run lamps and pendants at
   15 % with +1.3 EV so the rooms read at golden hour. The primary bedroom has its lamps off and
   +0.9 EV. The tour keeps only the pendants on, because the floor lamp's shade blew out to a white
   blob at +1.3 EV as the camera passed it. The dusk shot turns on every light at full power.
5. **Soft goods are simple.** Sofas, cushions, pillows, duvets and throws are bevelled boxes with no
   wrinkles or sag. There are no curtains or blinds, which a bedroom facing the garden would have.
6. **Things left out.** The baths have basic fixtures and the primary closet is empty. There are no
   switches, outlets, registers, smoke detectors, gutters, scuppers or roof drains. The kitchen has
   no hood: the induction island would need a downdraft or ceiling hood in reality.
7. **One scene state.** One glass panel stays open and the front door stays closed in every still,
   because the scene has a single state. Only the tour opens the front door.
8. **Plan weakness.** The bedroom hall is 7.2 m long and has no window.
9. **The checker is narrow.** It tests support, intersections, opening cuts, door swings, normals,
   room containment and the 1 m wall section against the spec. It does not judge clearances other
   than door swings, ergonomics, or whether something looks right; the renders were reviewed by eye
   for that.
10. **Not construction documents.** Dimensions are plausible (doors 2.1 m, counters 0.92 m,
    ceilings 2.75–3.0 m) but nothing was checked against building code: egress, guardrails,
    energy and structural sizing are out of scope.

## Build log

### Phase 1 — spec and floor plan
- `spec/house.json` holds every wall (axis-aligned rects), opening (range, sill, head, swing), room
  polygon with its ceiling height, the site layout (garden walls, gate, terrace, beds, trees,
  boulders) and the two sun positions. `scripts/spec_lib.py` reads it. `scripts/plan.py` draws
  `plan/floor_plan.svg` and `plan/floor_plan.png` from it.
- Gross area is 208.3 m² (2,242 sf). Net room area is 180.7 m². The great room is 14.3 × 6.0 m with
  6.4 m of sliding glass to the garden. The primary bedroom is 18.2 m², and the other two bedrooms
  are about 12 m² each.
- In the plan I checked that every door swings into its named room and none opens into another
  door. The primary bedroom door hinges on its east side so it opens against the wall and doesn't
  cover the primary bath door. I moved tree T3 west and dropped a fourth tree from the strip south
  of the primary, because their canopies would have run into the roof overhang.
- Circulation weak spot: the bedroom hall is 7.2 m long, 1.1 m wide and has no window.

### Phase 2 — massing
- `scripts/build_scene.py` rebuilds the scene from an empty file every run (about 1 s). Each wall
  is a box with its openings removed by an exact boolean, so every opening is a real hole. The build
  also makes the slab, a ceiling per room at that room's height, a roof slab with per-face materials
  (membrane top, oak soffit, bronze fascia), bronze window frames, four-panel sliders on two tracks,
  door leaves hinged as in the spec, and the garden walls with a slatted gate.
- `scripts/check_geometry.py` checks support (floating or sunk), intersections, openings (probed
  every 20 cm across sill, mid and head heights against *all* walls), 90° door swings, inverted
  normals and furniture outside its room. It also compares a wall section at 1.0 m with the spec on a
  4 cm grid. I tested it on a deliberately broken copy of the scene with a floating chair, a sofa in
  a wall, a cabinet in a door swing, an inverted box, a tree through the roof and a plugged slider.
  It flagged all six.
- Result: 0 issues, and 0 mismatched interior cells between the model section and the spec
  (`renders/checks/phase2/`). The walls were sunk 10 cm below grade at first, which the checker
  flagged. That depth is intentional, a footing, so they now carry a tolerance.
- From the previews (`renders/previews/phase2/`): the north bar and east wing read correctly from
  the street and the garden, and the top view matches the plan room for room. Sun patches with
  mullion shadows land on the kitchen floor. That shows the glass shader passes shadow rays without
  caustic noise. The ground is still a flat placeholder, and in the north elevation its edge shows
  as a heavy black band. Each preview renders in 3–13 s at 640×360 and 24 spp.

### Phase 3 — materials, sun and sky
- `scripts/materials.py` is fully procedural and driven by world or object coordinates, so it needs
  no UVs or downloads. It covers warm white plaster (trowel noise plus fine bump), polished concrete
  (mottling, exposed aggregate specks, faint saw-cut joints, light coat), rift white oak (straight
  grain, ray fleck), an oak-plank soffit with per-board tint and shadow gaps, dark bronze, gravel
  (Voronoi stones with dark crevices), running-bond concrete pavers, asphalt and summer-dry ground.
- Glass uses Glass BSDF for camera and glossy rays and Transparent for shadow and diffuse rays. Sun
  patches come out crisp without caustic noise. Cycles light portals sit in every exterior opening
  over 1.2 m².
- `scripts/lighting.py` uses the Multiple Scattering sky with its disc off, plus a sun lamp. I
  confirmed that the sky node's `sun_rotation` equals compass azimuth by rendering a pole's shadow.
  I A/B-tested three settings on three cameras and kept a 2700 K sun at 5.2 W/m², sky at 0.26,
  aerosol 3.0 (haze) and a 7000 K white balance. The sun sits at azimuth 249° and elevation 10°.
  Interior cameras carry +0.8 to +0.9 EV in the spec.
- What I saw: the first pass looked like noon in a pale blue haze. After tuning, the wing's west face
  glows amber, the soffit planks read as wood, and long mullion shadows cross the floor. The north
  elevation's black band came from looking through the 30 cm ground box. The ground is now 6 m deep
  and reads as a solid poché.
- Open issue: at 10° the west garden wall shades almost the whole garden floor. Facades, the upper
  glass and the future tree canopies get sun. I'm keeping it and judging again once there are plants.

### Phase 4 — garden and site
- `scripts/landscaping.py` builds everything from code. Multi-trunk trees grow a branch skeleton
  inside an ellipsoidal crown, then fill the crown with leaf clusters. Each cluster sits near a
  branch point and joins it with a twig, so none float. The module also makes clumping grasses with
  upright plumes (in the spirit of Karl Foerster), Western sword ferns with individual pinnae,
  low sedges and a dry front meadow. Ferns favor the shade near walls. Plants keep clear of walls,
  and a plant shrinks when it is too close. Branches and leaves steer around the garden walls. The
  rest is granite boulders, 6 mm steel bed edging, concrete stepping pads, a 3.2 m oak and concrete
  bench, a teak table with six slatted chairs, cedar fences on the side and rear lot lines, and 30
  coast-live-oak context trees instanced from 3 prototypes. That makes 1,418 plants placed as
  linked duplicates, about 4.6 M instanced triangles, and a 4 s build.
- Iterations, all driven by the renders:
  1. The first trees grew leaves only at the branch tips and read as saplings.
  2. Adding a branching level made it worse, with bare twigs poking far out of the crown.
  3. The crown envelope plus skeleton-anchored clusters fixed it. I look-devved this on an
     isolated test before putting it back in the scene.
  4. The beds started at 6–7 plants/m² on near-black mulch and looked bald. They now run 11–12
     plants/m² with lighter soil and more sedge filler.
  5. The front meadow plumes looked like a wheat field, so most were cut and the meadow sits on dry
     ground instead of mulch.
  6. A flat empty horizon showed behind the house, which the fences and extra oaks now close.
- Checks: the checker caught branches of T1 and T3 through the garden walls, two clumps clipping the
  walls, and T3 leaves on the south wall's cap. All were fixed in the generator, not by moving
  things by hand. The current result is 0 issues.
- As predicted in phase 3, the 10° sun leaves the garden floor in cool shade while the canopies,
  the wing's west face and the upper glass catch warm light. It reads like a real late-October
  garden, so I'm keeping it.

### Phase 5 — interior furnishing
- What changed: `spec/house.json` now has a `furniture` list (48 pieces, each with type, room,
  position, size and rotation) and a `lights` block. `scripts/furniture.py` builds every piece
  parametrically in a local frame and places it from the spec.
  - Living: sofa, two oak-and-leather lounge chairs, coffee table, side table, floor lamp,
    credenza with a lamp, art, an olive in a terracotta pot.
  - Dining: table with six chairs, three opal globe pendants, a bowl of lemons.
  - Kitchen: a 0.92 m oak-and-quartzite run with an undermount sink and bronze faucet under the
    window, open shelves, and tall units with an oven and fridge that run up to a plaster bulkhead.
    A waterfall island with an induction top, three stools and three bronze cylinder pendants.
  - Office: desk, chair, desk lamp, a 2.4 m bookshelf with procedurally filled books (standing
    rows, leaning books, stacks, ceramics).
  - Bedrooms: three beds with duvets, pillows and throws, nightstands with lamps, a bench, a
    dresser and a lounge chair in the primary. Built-in wardrobes run floor to ceiling on the
    shared wall between bedrooms 2 and 3.
  - Baths and utility: a tub, vanities with mirrors, toilets, a glass-screened shower, a laundry
    pair and a water heater.
  - Lighting fixtures: recessed downlights in each room on a 2.2 m grid, plus 12 soffit
    downlights under the overhangs.
- Lights are spec-driven and switchable. Every lamp, pendant and downlight has a light object
  and an emissive material. `render.py --lights all|none|pendant,lamp,can,soffit[@level]` turns
  groups on and dims them. Cameras can carry a default, and `--light dusk` turns everything on.
  All lights are 3000 K.
- The floor plan now draws furniture footprints: rugs dashed, plants as circles, beds with
  pillows and throw, the sink in the kitchen run, the shower glass. Room labels moved to clear
  floor via `label_at` in the spec.
- What the renders showed, and the fixes:
  1. The first living-room camera stood behind the sofa, which filled a quarter of the frame. The
     kitchen camera looked across the dining table, and the globes covered the kitchen window.
     Both cameras moved. The living camera now looks straight out over the sofa, centred on the
     glass wall. The kitchen camera now frames the island, the run and the tall units.
  2. At 10° sun the north-facing kitchen and the deep living room are dim. Lamps at full power
     turned both rooms saturated orange, because 2700 K sources sit under the golden preset's
     7000 K white balance. I settled on lamps and pendants at 15 % and 3000 K with +1.3 EV for
     the two interior heroes. The primary bedroom gets direct sun through the west slider and
     needs no lamps.
  3. The fiddle-leaf fig read as a conifer because its leaves were too upright. They now sit at
     12–42° on short petioles.
  4. The furniture oak showed zebra stripes on large panels, so I lowered the grain contrast.
  5. The olive was too sparse, so it got denser sprays. At preview size it still reads more
     like a generic potted tree than an olive.
- Checks: the checker found a fridge handle running into the end of the counter (I shortened the
  run 5 cm), a shower arm 5 mm into the wall, and the pendant globes flagged against their own
  canopies (now parented). It also flagged one false positive. Under the coffee table the shelf
  has only 23 cm of clearance, so the support probe started inside the table top. The probe now
  skips downward-facing hits. Before the first build I also checked clearances by hand and moved
  four things: a nightstand inside a door swing, a downlight that would have landed inside a
  wardrobe, a vanity mirror covering the bath window, and a primary-bedroom fig crowding the slider
  (dropped).
  Result: 1,687 objects, 0 issues, 0.00 % plan mismatch.
- Previews take 21–35 s each at 640×360 and 24–32 spp. The dusk preview takes 26 s with 69 lights.

### Phase 6 — hero stills
- What changed: `scripts/stills.sh` renders the six heroes at 1920×1080 in Cycles with adaptive
  sampling (at most 64 spp, noise threshold 0.01), OIDN denoising (albedo and normal passes,
  accurate prefilter), AgX with the Medium High Contrast look and a 570 s time limit per still.
  Before committing to settings I timed one final still: `living_out` took 540 s at 64 spp. That is
  under the 10-minute budget, so resolution and samples stayed as they were. Times are in "Render
  settings and times".
- What the full-resolution renders showed, and the fixes:
  1. In the approach, tree T5 hid the front door and half the facade. T5 moved east and the lens
     went from 24 to 27 mm.
  2. The kitchen window and the approach looked onto an empty flat horizon that read as sea. I
     added a 1.6 m fence across the street, four more bands of context oaks (each with its own
     seed, so the existing trees didn't move) and extended the ground to ±2 km so it meets the sky
     instead of ending at a visible edge.
  3. The furniture oak first showed wavy zebra stripes. The grain was a band texture, which is
     constant on faces perpendicular to its axis and shows only its distortion noise there. Ring
     grain fixed the stripes, but then the kitchen cabinets read as flat beige laminate at full
     size. The fix that held: each furniture part now writes its grain direction into a per-face
     `grain` attribute (the board's longest side, or a tube's axis for legs), and a new
     `oak_grain` shader reads it. It draws latewood lines around that axis plus colour streaks
     stretched ten times along it. Tall units now show vertical grain, drawer fronts horizontal
     and legs vertical, as real joinery would.
  4. The island's quartzite veins were broad grey blotches that read as stains. Veins now sit on
     the zero crossings of the distorted bands, which gives thin lines.
  5. In the primary bedroom a dresser corner crept into the bottom-right corner. The camera moved
     0.4 m west.
  6. One glass-wall panel now slides open behind its neighbour (`open_panels` in the spec), so the
     garden reads as connected and the tour can walk out through the opening.
  7. The door leaves had ring grain about their width axis: fine horizontal lines that the first
     tour frames showed as corrugated stripes when the camera passed the open front door at a
     grazing angle. Doors now use the same `oak_grain` shader with vertical grain.
- Checks: 1,806 objects, 0 issues in every category, 0.00 % section mismatch
  (`renders/checks/phase6/`). The top view matches the plan.

### Phase 7 — camera tour
- What changed: `spec['tour']` holds timed waypoints, timed look targets, an exposure curve and
  the front-door opening. `scripts/build_tour.py` loads `scene/house.blend`, adds `CAM_tour` and
  saves `scene/tour.blend`. The camera stays level at 1.55 m eye height (no pitch or roll, so
  verticals stay vertical) with a 20 mm lens. Position and yaw both follow cubic Hermite splines
  with Catmull-Rom tangents in time, and every frame is keyed, so playback doesn't depend on
  Blender's interpolation. Exposure ramps from 0 EV outside to +1.3 EV in the great room and
  +0.3 EV in the garden. The front door swings 88° open over t = 0.08–0.23, before the camera
  reaches it at t = 0.29. The route runs from the street through the front door and the great room,
  turns toward the kitchen, and goes out through the open glass panel into the garden.
- `build_tour.py --report` measures the camera's distance to every mesh on every frame. The
  closest approach is 0.54 m, to the front-door jambs at frames 74–81. An earlier route passed
  0.23 m from the floor lamp and was moved.
- Timing and the choice: one interior frame at 1280×720 and 16 spp took 67–70 s, so 90 minutes
  buys about 3 s of video at that quality. I timed street, interior and garden frames at cheaper
  settings (table in "Render settings and times") and chose 288 frames (12 s at 24 fps) at 960×540
  and 8 spp with shorter light paths, at about 17 s a frame. The route is 22.5 m long. At 10 s the
  camera would move at 2.25 m/s, and the fast pans without motion blur would judder more than
  8 spp versus 10 spp shows. I posted these numbers in chat before starting.
- What the frames showed, and the fixes:
  1. The first full pass showed the open front-door leaf as corrugated horizontal stripes (see
     phase 6, item 7). The floor lamp's shade blew out to a large white blob at +1.3 EV as the
     camera passed it. I stopped that pass at frame 124, about 35 minutes of rendering.
  2. Doors now have vertical-grain oak, and the tour runs pendants only (`pendant@0.15`).
  3. Before restarting I rendered a proxy of the whole route (every 6th frame at 480×270 and
     4 spp, two minutes) and reviewed it as one sheet, so a problem late in the route couldn't
     cost a third full pass.
- Final pass: 288 frames in 83 min (17.3 s a frame on average, 14.8–22.7 s).
  `ffmpeg` encodes H.264 (libx264, CRF 18, slow preset, yuv420p, faststart) with no frame
  interpolation: `renders/tour/tour.mp4`, 8.8 MB. The frames themselves are gitignored
  (`renders/tour/frames/`) and come back with `scripts/tour.sh`.
