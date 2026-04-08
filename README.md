# Gravity Wells

Guide a particle from start to goal by placing gravity wells on the field. Each well pulls or repels the particle — your job is to build a field that steers it around hazards without touching them.

---

## How levels are generated

Every level runs a **biased A\*** pathfinder across a 32×14 grid to find a route from left to right. The path becomes a guaranteed safe corridor — hazard rectangles are never placed on it.

The A\* heuristic is asymmetric: moving backward costs +3.0, vertical movement costs +0.2 per step, and a random bias of 0–0.9 is added to each step. This makes the path meander naturally rather than cutting straight across.

Hazards fill the space around the corridor:
- Guard blockers near the start and goal entries
- Staggered "gate" columns with a gap aligned to the path
- Clustered multi-cell rectangles in open space
- Wide horizontal slabs (introduced as the hazard budget grows)

Hazard budget starts at 6 and grows by 1–3 per completed level, capped at 48. Levels get progressively denser.

---

## Physics

The particle launches with a constant rightward velocity and no gravity. Each gravity well applies:

```
strength = ATTRACT_STRENGTH / (dist² + WELL_SOFTENING)
accel = (well_pos - particle_pos) * strength
```

Softening (`3200`) prevents infinite force at close range. Repel wells negate the strength and have a 90-frame lifetime before disappearing. Friction (`0.993`) bleeds off speed each frame.

---

## Controls

| Input | Action |
|---|---|
| Left click | Place well (or remove if one is already nearby) |
| Right click on well | Toggle attract ↔ repel |
| Right click (empty) | Toggle default placement mode |
| `R` | Reset particle to start |
| `Space` | Clear all wells |
| `M` | Cosmetics menu |
| `ESC` | Quit |

---

## Cosmetics

50 dot colors and 50 trail colors, unlocked every 5 levels. Stored in `player_profile.json`. The color palette is procedurally generated — blending base hues with seeded random variation.

---

## Running it

```bash
pip install pygame
python gravity_wells_baseline.py
```

**1,094 lines.**
