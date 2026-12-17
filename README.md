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
