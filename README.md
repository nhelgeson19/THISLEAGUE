# Courtyard House — agent-driven architectural visualization

A recreation of the "write Blender Python → render → look → fix" loop: the house is defined in
`spec/house.json`, rebuilt from scratch by scripts, rendered with Cycles on a CPU-only VM, and
iterated by inspecting the renders and a geometry check.

## Assumptions (going ahead with these unless you say otherwise)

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

## Open questions (up to 3)

1. Is the street-north orientation with the garden facing south OK, or do you want the glass wall
   facing west into the sunset?
2. Should I add a carport or garage on the street side? It's about +25 m², and I'll leave it out
   unless you ask.
3. I plan the camera tour as street → front door → great room → out through the glass into the
   garden (~12 s). Should it also pass through the bedroom wing?

---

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
