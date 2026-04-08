#!/usr/bin/env python3
"""
Gravity Wells baseline prototype.
Uses the classic dot_game background/border but runs fullscreen and
adds mouse-driven gravity wells for future gameplay experiments.
"""

import json
import math
import random
from dataclasses import dataclass, asdict
from heapq import heappop, heappush
from pathlib import Path
from typing import List, Tuple

import pygame

# --- Core playfield settings (copied from base demo) ---
SCREEN_WIDTH = 14400
SCREEN_HEIGHT = 4200
BACKGROUND_COLOR = (5, 5, 8)
BORDER_COLOR = (60, 65, 80)
BORDER_WIDTH = 14
PLAY_AREA_WIDTH = SCREEN_WIDTH - 100
PLAY_AREA_HEIGHT = SCREEN_HEIGHT - 100

# --- Gameplay visuals ---
START_ZONE_COLOR = (40, 110, 255)
GOAL_ZONE_COLOR = (40, 200, 80)
DANGER_ZONE_COLOR = (170, 40, 50)
DANGER_ZONE_OUTLINE = (255, 120, 130)
WELL_ATTRACT_COLOR = (120, 200, 255)
WELL_REPEL_COLOR = (255, 120, 170)
PARTICLE_COLOR = (250, 245, 200)

# --- Physics tuning ---
PARTICLE_RADIUS = 30
PARTICLE_BASE_SPEED = 4.5
ATTRACT_STRENGTH = 525  # Weaker by 4x
REPEL_STRENGTH = 857  # Weaker by 7x
WELL_MIN_DISTANCE = 80
WELL_SOFTENING = 3200
FRICTION = 0.993
MAX_SPEED = None
# Hazard progression
INITIAL_HAZARD_BUDGET = 6
MAX_HAZARD_BUDGET = 48

# --- Interaction settings ---
WELL_SELECT_RADIUS = 60
SAFE_ZONE_BLOCKER_MARGIN = 220
PROFILE_PATH = Path(__file__).resolve().parent / "player_profile.json"
TRAIL_MAX_POINTS = 60
TRAIL_FADE_STEP = 4

def generate_color_options():
    palette = [
        ("Core White", (255, 255, 255)),
        ("Neon Aqua", (120, 200, 255)),
        ("Solar Orange", (255, 180, 80)),
        ("Quantum Pink", (255, 120, 220)),
        ("Lime Pulse", (140, 255, 120)),
        ("Violet Storm", (170, 120, 255)),
        ("Ice Blue", (150, 230, 255)),
        ("Sunset Ember", (255, 150, 140)),
        ("Aurora Mint", (120, 255, 210)),
        ("Crimson Burst", (255, 90, 90)),
        ("Amber Beam", (255, 210, 120)),
        ("Cobalt Flash", (100, 160, 255)),
        ("Jade Pulse", (120, 255, 170)),
        ("Magenta Nova", (255, 90, 190)),
        ("Sapphire Drift", (90, 180, 255)),
    ]
    rng = random.Random(4242)
    adjectives = ["Flux", "Glow", "Pulse", "Storm", "Drift", "Surge", "Comet", "Spark", "Lumen", "Arc", "Nova"]
    hues = [
        (255, 80, 100),
        (255, 120, 60),
        (120, 255, 150),
        (140, 210, 255),
        (255, 190, 220),
        (180, 120, 255),
        (120, 255, 230),
        (255, 110, 160),
        (255, 230, 130),
        (100, 240, 200),
    ]
    base_colors = [color for _, color in palette[1:]] + hues
    while len(palette) < 50:
        c1 = rng.choice(base_colors)
        c2 = rng.choice(base_colors)
        blend = tuple(max(0, min(255, (c1[i] + c2[i]) // 2 + rng.randint(-25, 25))) for i in range(3))
        name = f"{rng.choice(adjectives)} Mix {len(palette)}"
        palette.append((name, blend))
    return palette[:50]


def generate_trail_options():
    palette = [
        ("No Trail", None),
        ("White Plasma", (245, 245, 255)),
        ("Gold Sparks", (255, 215, 120)),
        ("Magenta Drift", (255, 140, 255)),
        ("Teal Comet", (120, 255, 230)),
        ("Crimson Wake", (255, 90, 90)),
        ("Mint Echo", (170, 255, 200)),
        ("Azure Ribbon", (120, 200, 255)),
        ("Amber Stream", (255, 200, 150)),
        ("Violet Trail", (190, 130, 255)),
    ]
    rng = random.Random(7777)
    base_colors = [color for _, color in palette[1:]]
    while len(palette) < 50:
        color = rng.choice(base_colors)
        variant = tuple(max(0, min(255, color[i] + rng.randint(-35, 35))) for i in range(3))
        name = f"Trail Flux {len(palette)}"
        palette.append((name, variant))
    return palette[:50]


COLOR_OPTIONS = generate_color_options()
TRAIL_OPTIONS = generate_trail_options()


@dataclass
class LevelDefinition:
    """Simple container describing a Gravity Wells level."""

    name: str
    start: Tuple[float, float]
    start_rect: Tuple[float, float, float, float]
    goal_rect: Tuple[float, float, float, float]
    hazard_rects: List[Tuple[float, float, float, float]]
    default_mode_repelling: bool = False


class HazardOutlineManager:
    """Pixel-perfect outline rendering for overlapping rectangles."""

    def get_segments(self, target: pygame.Rect, all_rects: List[pygame.Rect]):
        rect = target
        segments = []
        edges = [
            ("top", rect.left, rect.top, rect.right, rect.top),
            ("bottom", rect.left, rect.bottom, rect.right, rect.bottom),
            ("left", rect.left, rect.top, rect.left, rect.bottom),
            ("right", rect.right, rect.top, rect.right, rect.bottom),
        ]
        for edge_name, sx, sy, ex, ey in edges:
            segments.extend(self._visible_segments(edge_name, sx, sy, ex, ey, rect, all_rects))
        return segments

    def _visible_segments(self, edge_name, sx, sy, ex, ey, rect, all_rects):
        blocked = []
        for other in all_rects:
            if other is rect:
                continue
            intersection = rect.clip(other)
            if intersection.width <= 0 or intersection.height <= 0:
                continue
            if edge_name in ("top", "bottom") and intersection.top <= sy <= intersection.bottom:
                start = max(sx, intersection.left)
                end = min(ex, intersection.right)
                if start < end:
                    blocked.append((start, end))
            elif edge_name == "left" and intersection.left <= sx <= intersection.right:
                start = max(sy, intersection.top)
                end = min(ey, intersection.bottom)
                if start < end:
                    blocked.append((start, end))
            elif edge_name == "right" and intersection.left <= sx <= intersection.right:
                start = max(sy, intersection.top)
                end = min(ey, intersection.bottom)
                if start < end:
                    blocked.append((start, end))

        blocked.sort()
        merged = []
        for interval in blocked:
            if not merged or interval[0] > merged[-1][1]:
                merged.append(list(interval))
            else:
                merged[-1][1] = max(merged[-1][1], interval[1])

        visible = []
        if edge_name in ("top", "bottom"):
            cursor = sx
            for start, end in merged:
                if cursor < start:
                    visible.append(((cursor, sy), (start, sy)))
                cursor = max(cursor, end)
            if cursor < ex:
                visible.append(((cursor, sy), (ex, sy)))
        else:
            cursor = sy
            for start, end in merged:
                if cursor < start:
                    visible.append(((sx, cursor), (sx, start)))
                cursor = max(cursor, end)
            if cursor < ey:
                visible.append(((sx, cursor), (sx, ey)))
        return visible


def clamp_value(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def build_default_profile():
    return {
        "selected_dot": 0,
        "selected_trail": 0,
        "unlocked_dot": [0],
        "unlocked_trail": [0],
    }


def point_in_rect(rect: Tuple[float, float, float, float], px: float, py: float, margin: float = 0) -> bool:
    x, y, w, h = rect
    return (x - margin) <= px <= (x + w + margin) and (y - margin) <= py <= (y + h + margin)


def rects_overlap(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def try_add_hazard(
    candidate: Tuple[float, float, float, float],
    start_rect: Tuple[float, float, float, float],
    goal_rect: Tuple[float, float, float, float],
    corridor_rects: List[Tuple[float, float, float, float]],
    existing: List[Tuple[float, float, float, float]],
) -> bool:
    if rects_overlap(candidate, start_rect) or rects_overlap(candidate, goal_rect):
        return False
    if any(rects_overlap(candidate, rect) for rect in corridor_rects):
        return False
    if any(rects_overlap(candidate, rect) for rect in existing):
        return False
    existing.append(candidate)
    return True


def reconstruct_path(came_from, current):
    path = [current]
    while current in came_from:
        current = came_from[current]
        path.append(current)
    path.reverse()
    return path


def run_pathfinder(cols: int, rows: int, start: Tuple[int, int], goal: Tuple[int, int], rng: random.Random):
    neighbor_dirs = [
        (1, 0),
        (1, 1),
        (1, -1),
        (0, 1),
        (0, -1),
        (2, 0),
        (-1, 0),
        (-1, 1),
        (-1, -1),
    ]

    open_heap = []
    heappush(open_heap, (0, start))
    came_from = {}
    g_cost = {start: 0.0}
    visited = set()

    def heuristic(node):
        dx = goal[0] - node[0]
        dy = goal[1] - node[1]
        return max(dx, 0) + abs(dy) * 0.7

    while open_heap:
        _, current = heappop(open_heap)
        if current == goal:
            return reconstruct_path(came_from, current)
        if current in visited:
            continue
        visited.add(current)

        for dx, dy in neighbor_dirs:
            nx = current[0] + dx
            ny = current[1] + dy
            if not (0 <= nx < cols and 0 <= ny < rows):
                continue
            neighbor = (nx, ny)

            forward_penalty = 0 if dx >= 0 else 3.0
            vertical_cost = abs(dy) * 0.2
            diag_cost = 0.25 if abs(dx) == abs(dy) and dx != 0 else 0
            random_bias = rng.uniform(0, 0.9)
            step_cost = 1.0 + forward_penalty + vertical_cost + diag_cost + random_bias

            tentative_cost = g_cost[current] + step_cost
            if tentative_cost < g_cost.get(neighbor, float("inf")):
                came_from[neighbor] = current
                g_cost[neighbor] = tentative_cost
                priority = tentative_cost + heuristic(neighbor) + rng.uniform(0, 0.4)
                heappush(open_heap, (priority, neighbor))

    return [start, goal]


def cell_to_rect(col: int, row: int, cell_w: float, cell_h: float, pad_x: float, pad_y: float):
    return (
        col * cell_w + pad_x,
        row * cell_h + pad_y,
        cell_w - pad_x * 2,
        cell_h - pad_y * 2,
    )


def build_detour_level(width: float, height: float, seed: int, label: str, hazard_budget: int) -> LevelDefinition:
    rng = random.Random(seed)
    cols = 32
    rows = 14
    cell_w = width / cols
    cell_h = height / rows

    start_row = rng.randint(rows // 3, rows - rows // 3)
    goal_row = rng.randint(rows // 3, rows - rows // 3)

    path_cells = run_pathfinder(cols, rows, (0, start_row), (cols - 1, goal_row), rng)

    corridor_rects: List[Tuple[float, float, float, float]] = []
    pad_x = cell_w * 0.15
    pad_y = cell_h * 0.2
    for col, row in path_cells:
        corridor_rects.append(cell_to_rect(col, row, cell_w, cell_h, pad_x, pad_y))

    start_rect = (
        30,
        start_row * cell_h + cell_h * 0.15,
        cell_w * 1.6,
        cell_h * 0.7,
    )
    start_point = (start_rect[0] + start_rect[2] * 0.6, start_rect[1] + start_rect[3] / 2)

    goal_rect = (
        width - (cell_w * 1.8) - 30,
        goal_row * cell_h + cell_h * 0.15,
        cell_w * 1.6,
        cell_h * 0.7,
    )
    goal_point = (goal_rect[0] + goal_rect[2] * 0.4, goal_rect[1] + goal_rect[3] / 2)
    corridor_rects.extend([start_rect, goal_rect])

    occupied = [[False for _ in range(rows)] for _ in range(cols)]
    for col, row in path_cells:
        occupied[col][row] = True

    hazard_rects: List[Tuple[float, float, float, float]] = []

    def mark_region(col: int, row: int, span_w: int, span_h: int):
        for cx in range(col, min(cols, col + span_w)):
            for cy in range(row, min(rows, row + span_h)):
                occupied[cx][cy] = True

    def region_is_clear(col: int, row: int, span_w: int, span_h: int):
        for cx in range(col, min(cols, col + span_w)):
            for cy in range(row, min(rows, row + span_h)):
                if occupied[cx][cy]:
                    return False
        return True

    for col, row in path_cells:
        mark_region(col, row, 1, 1)

    def spawn_hazard(col: int, row: int, span_w: int, span_h: int):
        if len(hazard_rects) >= hazard_budget:
            return False
        candidate = (
            col * cell_w + cell_w * 0.08,
            row * cell_h + cell_h * 0.08,
            span_w * cell_w * 0.84,
            span_h * cell_h * 0.84,
        )
        if try_add_hazard(candidate, start_rect, goal_rect, corridor_rects, hazard_rects):
            mark_region(col, row, span_w, span_h)
            return True
        return False

    def attempt_add(candidate):
        if len(hazard_rects) >= hazard_budget:
            return False
        return try_add_hazard(candidate, start_rect, goal_rect, corridor_rects, hazard_rects)

    # Guard start and goal entries with a couple of blockers if budget allows
    for _ in range(2):
        if len(hazard_rects) >= hazard_budget:
            break
        guard_w = rng.uniform(cell_w * 0.8, cell_w * 1.4)
        guard_h = rng.uniform(cell_h * 1.0, cell_h * 2.2)
        guard_x = start_rect[0] + start_rect[2] + rng.uniform(60, cell_w * 1.2)
        guard_y = clamp_value(start_point[1] + rng.uniform(-cell_h * 1.5, cell_h * 1.5) - guard_h / 2, 40, height - guard_h - 40)
        attempt_add((guard_x, guard_y, guard_w, guard_h))

    for _ in range(2):
        if len(hazard_rects) >= hazard_budget:
            break
        guard_w = rng.uniform(cell_w * 0.8, cell_w * 1.4)
        guard_h = rng.uniform(cell_h * 1.0, cell_h * 2.2)
        guard_x = goal_rect[0] - guard_w - rng.uniform(60, cell_w * 1.2)
        guard_y = clamp_value(goal_point[1] + rng.uniform(-cell_h * 1.5, cell_h * 1.5) - guard_h / 2, 40, height - guard_h - 40)
        attempt_add((guard_x, guard_y, guard_w, guard_h))

    # Block the straight middle lanes with staggered "gates" instead of full-height walls
    column = 3
    while column < cols - 3 and len(hazard_rects) < hazard_budget:
        path_rows_in_col = [row for c, row in path_cells if c == column]
        hole_row = path_rows_in_col[rng.randint(0, len(path_rows_in_col) - 1)] if path_rows_in_col else rng.randint(1, rows - 2)
        hole_rect = (
            column * cell_w + cell_w * 0.15,
            hole_row * cell_h - cell_h * 0.2,
            cell_w * 0.7,
            cell_h * 1.6,
        )
        corridor_rects.append(hole_rect)

        column_x = column * cell_w + cell_w * 0.25
        band_width = cell_w * 0.45

        segment_budget = rng.randint(1, 3)
        available_ranges = [
            (0, max(0, hole_rect[1] - cell_h)),
            (min(height, hole_rect[1] + hole_rect[3] + cell_h), height),
        ]
        for low, high in available_ranges:
            if high - low < cell_h * 0.6:
                continue
            pieces = rng.randint(1, segment_budget)
            for _ in range(pieces):
                if len(hazard_rects) >= hazard_budget:
                    break
                seg_height = rng.uniform(cell_h * 0.6, cell_h * 2.4)
                seg_height = min(seg_height, high - low - 20)
                if seg_height <= 0:
                    continue
                seg_start = rng.uniform(low + 10, high - seg_height - 10)
                attempt_add((column_x, seg_start, band_width, seg_height))

        column += rng.randint(3, 5)

    # Generate clustered hazards everywhere else
    col = 0
    while col < cols and len(hazard_rects) < hazard_budget:
        row = 0
        while row < rows and len(hazard_rects) < hazard_budget:
            if occupied[col][row] or rng.random() > 0.55:
                row += 1
                continue
            span_w = rng.randint(1, min(3, cols - col))
            span_h = rng.randint(1, min(4, rows - row))
            if not region_is_clear(col, row, span_w, span_h):
                row += 1
                continue
            if spawn_hazard(col, row, span_w, span_h):
                row += span_h
            else:
                row += 1
        col += 1

    # Add partial blockers nudging into the corridor for detours
    for col, row in path_cells[2:-2]:
        if len(hazard_rects) >= hazard_budget:
            break
        if rng.random() < 0.35:
            span_w = rng.randint(1, 2)
            span_h = rng.randint(2, 3)
            offset_col = int(clamp_value(col + rng.choice([-1, 1]), 1, cols - 2))
            offset_row = int(clamp_value(row + rng.randint(-1, 1), 1, rows - 2))
            spawn_hazard(offset_col, offset_row, span_w, span_h)

    # Wide horizontal slabs to vary silhouette (introduced gradually as budget grows)
    if hazard_budget > INITIAL_HAZARD_BUDGET + 4:
        attempts = 0
        while attempts < 6 and len(hazard_rects) < hazard_budget:
            attempts += 1
            span_w = rng.randint(3, 6)
            span_h = rng.randint(1, 2)
            col = rng.randint(0, cols - span_w - 1)
            row = rng.randint(1, rows - span_h - 1)
            if region_is_clear(col, row, span_w, span_h):
                spawn_hazard(col, row, span_w, span_h)

    default_repelling = rng.choice([False, True])
    return LevelDefinition(
        name=label,
        start=start_point,
        start_rect=start_rect,
        goal_rect=goal_rect,
        hazard_rects=hazard_rects,
        default_mode_repelling=default_repelling,
    )


class Particle:
    """Simple physics particle we will guide through the arena."""

    def __init__(self, x, y):
        self.spawn_x = x
        self.spawn_y = y
        self.reset()

    def reset(self):
        self.x = float(self.spawn_x)
        self.y = float(self.spawn_y)
        self.vx = PARTICLE_BASE_SPEED
        self.vy = 0.0

    def set_spawn(self, x, y):
        self.spawn_x = x
        self.spawn_y = y
        self.reset()

    def update(self):
        self.x += self.vx
        self.y += self.vy

    def clamp_velocity(self):
        if MAX_SPEED is None:
            return
        speed = math.sqrt(self.vx * self.vx + self.vy * self.vy)
        if speed > MAX_SPEED:
            factor = MAX_SPEED / max(speed, 1e-5)
            self.vx *= factor
            self.vy *= factor


class GravityWell:
    """Stores gravity well data and helpers."""

    def __init__(self, x, y, repelling=False):
        self.x = x
        self.y = y
        self.repelling = repelling
        self.timer = 90 if repelling else None

    def toggle_mode(self):
        self.repelling = not self.repelling
        self.timer = 90 if self.repelling else None


class GravityWellsBaseline:
    def __init__(self):
        pygame.init()
        info = pygame.display.Info()
        self.actual_width = info.current_w
        self.actual_height = info.current_h
        self.screen = pygame.display.set_mode(
            (self.actual_width, self.actual_height), pygame.FULLSCREEN
        )
        pygame.display.set_caption("Gravity Wells Baseline")

        self.scale = min(self.actual_width / SCREEN_WIDTH, self.actual_height / SCREEN_HEIGHT)
        self.offset_x = (self.actual_width - PLAY_AREA_WIDTH * self.scale) / 2
        self.offset_y = (self.actual_height - PLAY_AREA_HEIGHT * self.scale) / 2

        self.particle = Particle(0, 0)
        self.goal_rect = pygame.Rect(0, 0, 100, 100)
        self.start_rect = pygame.Rect(0, 0, 100, 100)
        self.danger_rects: List[pygame.Rect] = []
        self.wells: List[GravityWell] = []
        self.default_repelling = False
        self.hazard_outline_manager = HazardOutlineManager()

        self.random_source = random.Random()
        self.level_number = 1
        self.current_hazard_budget = INITIAL_HAZARD_BUDGET
        self.profile = self.load_profile()
        self.dot_color = COLOR_OPTIONS[self.profile["selected_dot"]][1]
        self.trail_color = TRAIL_OPTIONS[self.profile["selected_trail"]][1]
        self.trail_points: List[Tuple[float, float, int]] = []
        self.menu_open = False
        self.load_level_definition(self.generate_level_definition())

        # Text
        self.ui_font = pygame.font.SysFont("consolas", 28)
        self.big_font = pygame.font.SysFont("consolas", 56)
        self.menu_font = pygame.font.SysFont("consolas", 24)

        self.clock = pygame.time.Clock()
        self.message = ""
        self.message_timer = 0
        self.level_message_timer = 0
        self.menu_info_message = ""

    # --- Coordinate helpers -------------------------------------------------

    def world_to_screen(self, x, y):
        sx = int(x * self.scale + self.offset_x)
        sy = int(y * self.scale + self.offset_y)
        return sx, sy

    def screen_to_world(self, sx, sy):
        wx = (sx - self.offset_x) / self.scale
        wy = (sy - self.offset_y) / self.scale
        return wx, wy

    # --- Gameplay helpers ---------------------------------------------------

    def show_message(self, text, duration=180):
        self.message = text
        self.message_timer = duration

    def show_level_banner(self, name):
        self.level_label = name
        self.level_message_timer = 120

    def load_profile(self):
        if PROFILE_PATH.exists():
            try:
                data = json.loads(PROFILE_PATH.read_text())
            except Exception:
                data = build_default_profile()
        else:
            data = build_default_profile()

        data["unlocked_dot"] = sorted(set(data.get("unlocked_dot", [0])))
        data["unlocked_trail"] = sorted(set(data.get("unlocked_trail", [0])))
        data["selected_dot"] = data["unlocked_dot"][0] if data["selected_dot"] not in data["unlocked_dot"] else data["selected_dot"]
        data["selected_trail"] = data["unlocked_trail"][0] if data["selected_trail"] not in data["unlocked_trail"] else data["selected_trail"]
        PROFILE_PATH.write_text(json.dumps(data, indent=2))
        return data

    def save_profile(self):
        PROFILE_PATH.write_text(json.dumps(self.profile, indent=2))

    def unlock_rewards_for_level(self):
        if self.level_number < 5:
            target_dot = target_trail = 0
        else:
            target_dot = min(len(COLOR_OPTIONS) - 1, self.level_number - 4)
            target_trail = min(len(TRAIL_OPTIONS) - 1, self.level_number - 4)
        changed = False
        for idx in range(target_dot + 1):
            if idx not in self.profile["unlocked_dot"]:
                self.profile["unlocked_dot"].append(idx)
                changed = True
        for idx in range(target_trail + 1):
            if idx not in self.profile["unlocked_trail"]:
                self.profile["unlocked_trail"].append(idx)
                changed = True
        if changed:
            self.profile["unlocked_dot"].sort()
            self.profile["unlocked_trail"].sort()
            self.save_profile()
            self.show_message("Unlocked new cosmetic options!", 150)

    def generate_level_definition(self) -> LevelDefinition:
        label = f"Route {self.level_number}"
        seed = self.random_source.randint(0, 1_000_000_000)
        hazard_budget = min(MAX_HAZARD_BUDGET, self.current_hazard_budget)
        return build_detour_level(PLAY_AREA_WIDTH, PLAY_AREA_HEIGHT, seed, label, hazard_budget)

    def load_level_definition(self, level: LevelDefinition):
        self.current_level = level
        self.start_rect = pygame.Rect(level.start_rect)
        self.goal_rect = pygame.Rect(level.goal_rect)
        self.danger_rects = [pygame.Rect(r) for r in level.hazard_rects]
        self.particle.set_spawn(*level.start)
        self.default_repelling = level.default_mode_repelling
        self.wells.clear()
        self.trail_points.clear()
        self.show_level_banner(f"Level {self.level_number}: {level.name}")
        self.show_message(f"{level.name} ready!", 90)

    def reset_run(self):
        self.particle.reset()
        self.trail_points.clear()
        self.show_message("Reset!", 120)

    def succeed(self):
        self.show_message(f"Level {self.level_number} complete! 🎯", 120)
        self.level_number += 1
        self.current_hazard_budget = min(
            MAX_HAZARD_BUDGET, self.current_hazard_budget + self.random_source.randint(1, 3)
        )
        self.unlock_rewards_for_level()
        self.load_level_definition(self.generate_level_definition())

    def apply_wells(self):
        ax = ay = 0.0
        wells_to_keep = []
        for well in self.wells:
            dx = well.x - self.particle.x
            dy = well.y - self.particle.y
            dist_sq = max(dx * dx + dy * dy, WELL_MIN_DISTANCE ** 2)
            softened = dist_sq + WELL_SOFTENING
            strength = (REPEL_STRENGTH if well.repelling else ATTRACT_STRENGTH) / softened
            if well.repelling:
                strength *= -1
                if well.timer is not None:
                    well.timer -= 1
                    if well.timer <= 0:
                        continue
            wells_to_keep.append(well)
            ax += dx * strength
            ay += dy * strength
        self.wells = wells_to_keep

        self.particle.vx += ax
        self.particle.vy += ay

    def handle_danger_and_goal(self):
        point = (self.particle.x, self.particle.y)
        for rect in self.danger_rects:
            if rect.collidepoint(point):
                self.show_message("Hazard hit!", 150)
                self.particle.reset()
                return

        if self.goal_rect.collidepoint(point):
            self.succeed()

    def bounce_walls(self):
        # Horizontal
        left = BORDER_WIDTH + PARTICLE_RADIUS
        right = PLAY_AREA_WIDTH - BORDER_WIDTH - PARTICLE_RADIUS
        top = BORDER_WIDTH + PARTICLE_RADIUS
        bottom = PLAY_AREA_HEIGHT - BORDER_WIDTH - PARTICLE_RADIUS

        if self.particle.x < left:
            self.particle.x = left
            self.particle.vx = -self.particle.vx * 0.8
        elif self.particle.x > right:
            self.particle.x = right
            self.particle.vx = -self.particle.vx * 0.8

        if self.particle.y < top:
            self.particle.y = top
            self.particle.vy = -self.particle.vy * 0.8
        elif self.particle.y > bottom:
            self.particle.y = bottom
            self.particle.vy = -self.particle.vy * 0.8

    # --- Gravity well management --------------------------------------------

    def find_well_at(self, wx, wy):
        for well in self.wells:
            if math.hypot(well.x - wx, well.y - wy) <= WELL_SELECT_RADIUS:
                return well
        return None

    def add_or_remove_well(self, wx, wy):
        existing = self.find_well_at(wx, wy)
        if existing:
            self.wells.remove(existing)
            self.show_message("Well removed", 90)
            return

        if point_in_rect(self.start_rect, wx, wy, SAFE_ZONE_BLOCKER_MARGIN) or point_in_rect(
            self.goal_rect, wx, wy, SAFE_ZONE_BLOCKER_MARGIN
        ):
            self.show_message("Zone protected", 90)
            return

        self.wells.append(GravityWell(wx, wy, self.default_repelling))
        mode = "Repel" if self.default_repelling else "Attract"
        self.show_message(f"{mode} well placed", 90)

    def toggle_well(self, wx, wy):
        target = self.find_well_at(wx, wy)
        if target:
            target.toggle_mode()
            mode = "Repel" if target.repelling else "Attract"
            self.show_message(f"Well set to {mode}", 90)
            if target.repelling:
                target.timer = 60
        else:
            self.default_repelling = not self.default_repelling
            mode = "Repel" if self.default_repelling else "Attract"
            self.show_message(f"Default: {mode}", 90)

    def clear_all_wells(self):
        if self.wells:
            self.wells.clear()
            self.show_message("All wells cleared", 90)

    def toggle_menu(self):
        self.menu_open = not self.menu_open
        if not self.menu_open:
            self.menu_info_message = ""

    def build_menu_slots(self):
        slots = []
        panel_width = 1600
        panel_height = 900
        base_x = (self.actual_width - panel_width) // 2 + 60
        dot_y = (self.actual_height - panel_height) // 2 + 140
        padding = 32
        
        # Use a grid layout: 5 columns for both categories
        cols_per_category = 5
        col_width = 280
        row_height = padding

        # Dot colors in grid (top section)
        dot_rows = (len(COLOR_OPTIONS) + cols_per_category - 1) // cols_per_category
        for idx, (name, color) in enumerate(COLOR_OPTIONS):
            col = idx % cols_per_category
            row = idx // cols_per_category
            x = base_x + col * col_width
            y = dot_y + row * row_height
            rect = pygame.Rect(x, y, col_width - 10, 30)
            unlocked = idx in self.profile["unlocked_dot"]
            slots.append((rect, "dot", idx, color, name, unlocked))

        # Trail colors in grid (below dot colors)
        trail_y = dot_y + dot_rows * row_height + 50
        for idx, (name, color) in enumerate(TRAIL_OPTIONS):
            col = idx % cols_per_category
            row = idx // cols_per_category
            x = base_x + col * col_width
            y = trail_y + row * row_height
            rect = pygame.Rect(x, y, col_width - 10, 30)
            unlocked = idx in self.profile["unlocked_trail"]
            slots.append((rect, "trail", idx, color, name, unlocked))

        return slots

    def handle_menu_event(self, event):
        if not self.menu_open:
            return False
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_m, pygame.K_ESCAPE):
            self.toggle_menu()
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            for rect, category, idx, color, name, unlocked in self.build_menu_slots():
                if rect.collidepoint(mx, my) and unlocked:
                    if category == "dot":
                        self.profile["selected_dot"] = idx
                        self.dot_color = color
                    else:
                        self.profile["selected_trail"] = idx
                        self.trail_color = color
                    self.save_profile()
                    self.menu_info_message = f"Equipped {name}"
                    return True
        return False

    def update_trail(self):
        if self.trail_color is None:
            self.trail_points.clear()
            return
        self.trail_points.append([self.particle.x, self.particle.y, TRAIL_MAX_POINTS])
        for point in self.trail_points:
            point[2] -= 1
        self.trail_points = [p for p in self.trail_points if p[2] > 0]

    def draw_trail(self):
        if self.trail_color is None:
            return
        for x, y, life in self.trail_points:
            sx, sy = self.world_to_screen(x, y)
            alpha = max(10, int(220 * (life / TRAIL_MAX_POINTS)))
            radius = max(2, int(14 * self.scale * (life / TRAIL_MAX_POINTS)))
            surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*self.trail_color, alpha), (radius, radius), radius)
            self.screen.blit(surf, (sx - radius, sy - radius))

    def draw_menu(self):
        overlay = pygame.Surface((self.actual_width, self.actual_height), pygame.SRCALPHA)
        overlay.fill((10, 10, 30, 200))
        self.screen.blit(overlay, (0, 0))
        panel = pygame.Rect(self.actual_width // 2 - 800, self.actual_height // 2 - 450, 1600, 900)
        pygame.draw.rect(self.screen, (15, 20, 35), panel, border_radius=8)
        pygame.draw.rect(self.screen, (80, 120, 200), panel, 3, border_radius=8)

        title = self.big_font.render("Cosmetic Loadout", True, (200, 220, 255))
        self.screen.blit(title, (panel.x + (panel.width - title.get_width()) // 2, panel.y + 20))

        subtitle = self.menu_font.render("Click unlocked colors to equip (unlocks every 5 levels)", True, (200, 205, 220))
        self.screen.blit(subtitle, (panel.x + (panel.width - subtitle.get_width()) // 2, panel.y + 90))

        # Column headers (stacked vertically)
        dot_header_x = (self.actual_width - 1600) // 2 + 60
        header_y = (self.actual_height - 900) // 2 + 140
        dot_header = self.menu_font.render("DOT COLORS", True, (180, 200, 255))
        self.screen.blit(dot_header, (dot_header_x, header_y - 30))
        
        # Trail header positioned in the gap between dot and trail sections
        dot_rows = (len(COLOR_OPTIONS) + 4) // 5  # 5 columns
        trail_header_y = header_y + dot_rows * 32 + 25
        trail_header = self.menu_font.render("TRAIL COLORS", True, (180, 200, 255))
        self.screen.blit(trail_header, (dot_header_x, trail_header_y))

        slots = self.build_menu_slots()
        for rect, category, idx, color, name, unlocked in slots:
            pygame.draw.rect(self.screen, (30, 35, 55), rect, border_radius=4)
            pygame.draw.rect(self.screen, (90, 110, 160), rect, 2, border_radius=4)
            swatch = pygame.Rect(rect.x + 4, rect.y + 4, 22, 22)
            swatch_color = color if color is not None else (70, 70, 80)
            pygame.draw.rect(self.screen, swatch_color, swatch)
            if color is None:
                pygame.draw.line(self.screen, (200, 80, 80), (swatch.left, swatch.top), (swatch.right, swatch.bottom), 2)
                pygame.draw.line(self.screen, (200, 80, 80), (swatch.right, swatch.top), (swatch.left, swatch.bottom), 2)
            label_color = (230, 235, 245) if unlocked else (120, 120, 130)
            # Truncate long names to fit
            display_name = name if len(name) <= 12 else name[:10] + ".."
            label_text = f"{display_name}{' (L)' if not unlocked else ''}"
            surf = self.menu_font.render(label_text, True, label_color)
            self.screen.blit(surf, (rect.x + 30, rect.y + 4))
            indicator = ""
            if category == "dot" and idx == self.profile["selected_dot"]:
                indicator = "✓"
            if category == "trail" and idx == self.profile["selected_trail"]:
                indicator = "✓"
            if indicator:
                tag = self.menu_font.render(indicator, True, (160, 255, 200))
                self.screen.blit(tag, (rect.right - tag.get_width() - 6, rect.y + 6))

        footer = self.menu_font.render("Press M or ESC to close", True, (200, 220, 255))
        self.screen.blit(footer, (panel.x + (panel.width - footer.get_width()) // 2, panel.bottom - 40))
        if self.menu_info_message:
            info = self.menu_font.render(self.menu_info_message, True, (255, 255, 180))
            self.screen.blit(info, (panel.x + (panel.width - info.get_width()) // 2, panel.bottom - 80))

    # --- Drawing -------------------------------------------------------------

    def draw_background(self):
        self.screen.fill((0, 0, 0))
        play_rect = pygame.Rect(
            int(self.offset_x - BORDER_WIDTH * self.scale),
            int(self.offset_y - BORDER_WIDTH * self.scale),
            int((PLAY_AREA_WIDTH + BORDER_WIDTH * 2) * self.scale),
            int((PLAY_AREA_HEIGHT + BORDER_WIDTH * 2) * self.scale),
        )
        pygame.draw.rect(self.screen, BORDER_COLOR, play_rect, int(BORDER_WIDTH * self.scale))
        inner_rect = pygame.Rect(
            int(self.offset_x),
            int(self.offset_y),
            int(PLAY_AREA_WIDTH * self.scale),
            int(PLAY_AREA_HEIGHT * self.scale),
        )
        pygame.draw.rect(self.screen, BACKGROUND_COLOR, inner_rect)

    def draw_zones(self):
        # Start zone
        pygame.draw.rect(self.screen, START_ZONE_COLOR, self.scale_rect(self.start_rect), 0, 12)

        # Goal
        pygame.draw.rect(self.screen, GOAL_ZONE_COLOR, self.scale_rect(self.goal_rect), 0, 12)

        # Danger
        for rect in self.danger_rects:
            scaled = self.scale_rect(rect)
            pygame.draw.rect(self.screen, DANGER_ZONE_COLOR, scaled, 0)

        outline_width = max(1, int(3 * self.scale))
        for rect in self.danger_rects:
            segments = self.hazard_outline_manager.get_segments(rect, self.danger_rects)
            for start_world, end_world in segments:
                start_screen = self.world_to_screen(start_world[0], start_world[1])
                end_screen = self.world_to_screen(end_world[0], end_world[1])
                pygame.draw.line(self.screen, DANGER_ZONE_OUTLINE, start_screen, end_screen, outline_width)

    def draw_wells(self):
        for well in self.wells:
            sx, sy = self.world_to_screen(well.x, well.y)
            color = WELL_REPEL_COLOR if well.repelling else WELL_ATTRACT_COLOR
            radius = int(20 * self.scale)
            pygame.draw.circle(self.screen, color, (sx, sy), radius, 4)
            pygame.draw.circle(self.screen, color, (sx, sy), max(6, radius // 2))

    def draw_particle(self):
        sx, sy = self.world_to_screen(self.particle.x, self.particle.y)
        pygame.draw.circle(self.screen, self.dot_color, (sx, sy), int(PARTICLE_RADIUS * self.scale))

    def draw_ui(self):
        help_text = [
            "Left Click: place/remove well",
            "Right Click: toggle well under cursor or default mode",
            "M: cosmetics menu  |  Space: clear wells  |  R: reset  |  ESC: quit",
        ]
        for i, text in enumerate(help_text):
            surf = self.ui_font.render(text, True, (220, 220, 230))
            self.screen.blit(surf, (30, 30 + i * 28))

        level_text = f"Level {self.level_number}  |  Hazards: {len(self.danger_rects)}  |  Budget: {self.current_hazard_budget}"
        surf = self.ui_font.render(level_text, True, (190, 210, 255))
        self.screen.blit(surf, (30, 30 + len(help_text) * 28))

        mode_text = f"Placement mode: {'Repel' if self.default_repelling else 'Attract'}"
        surf = self.ui_font.render(mode_text, True, (200, 200, 210))
        self.screen.blit(surf, (30, 30 + (len(help_text) + 1) * 28))

        if self.message_timer > 0 and self.message:
            surf = self.big_font.render(self.message, True, (255, 255, 255))
            rect = surf.get_rect(center=(self.actual_width // 2, int(self.offset_y * 0.7)))
            self.screen.blit(surf, rect)

        if self.level_message_timer > 0:
            label = getattr(self, "level_label", "")
            if label:
                surf = self.big_font.render(label, True, (120, 200, 255))
                rect = surf.get_rect(center=(self.actual_width // 2, int(self.actual_height * 0.08)))
                self.screen.blit(surf, rect)

    def scale_rect(self, rect: pygame.Rect):
        return pygame.Rect(
            int(rect.x * self.scale + self.offset_x),
            int(rect.y * self.scale + self.offset_y),
            int(rect.width * self.scale),
            int(rect.height * self.scale),
        )

    # --- Main loop -----------------------------------------------------------

    def run(self):
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    continue
                if self.menu_open and self.handle_menu_event(event):
                    continue
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_SPACE:
                        if not self.menu_open:
                            self.clear_all_wells()
                    elif event.key == pygame.K_r:
                        if not self.menu_open:
                            self.reset_run()
                    elif event.key == pygame.K_m:
                        self.toggle_menu()
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if self.menu_open:
                        continue
                    wx, wy = self.screen_to_world(*event.pos)
                    if not (0 <= wx <= PLAY_AREA_WIDTH and 0 <= wy <= PLAY_AREA_HEIGHT):
                        continue
                    if event.button == 1:
                        self.add_or_remove_well(wx, wy)
                    elif event.button == 3:
                        self.toggle_well(wx, wy)

            if self.menu_open:
                if self.message_timer > 0:
                    self.message_timer -= 1
                self.draw_background()
                self.draw_zones()
                self.draw_wells()
                self.draw_trail()
                self.draw_particle()
                self.draw_ui()
                self.draw_menu()
                pygame.display.flip()
                self.clock.tick(60)
                continue

            self.apply_wells()
            self.particle.vx *= FRICTION
            self.particle.vy *= FRICTION
            self.particle.clamp_velocity()
            self.particle.update()
            self.update_trail()
            self.bounce_walls()
            self.handle_danger_and_goal()

            if self.message_timer > 0:
                self.message_timer -= 1

            self.draw_background()
            self.draw_zones()
            self.draw_wells()
            self.draw_trail()
            self.draw_particle()
            self.draw_ui()

            pygame.display.flip()
            self.clock.tick(60)

        pygame.quit()


def main():
    game = GravityWellsBaseline()
    game.run()


if __name__ == "__main__":
    main()

