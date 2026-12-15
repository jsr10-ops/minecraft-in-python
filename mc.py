"""
I Made Minecraft in Python. No Game Engine.
One file. Pygame only. No engine.

    python3 mc.py                    play it
    python3 mc.py --list-beats       show the beats used in the video
    python3 mc.py --beat NAME        render one beat headless to a PNG
    python3 mc.py --all-beats        render every beat to frames/

Keys: WASD move, mouse look, left click break, right click place, Esc quit.
"""

import math
import os
import sys

import pygame
from math import sin, cos, radians

# ----------------------------------------------------------------- the screen

WIDTH, HEIGHT = 960, 540
FOCAL_START = 320           # how wide the view is: bigger focal, more zoom
focal = FOCAL_START
NEAR = 0.15                 # anything closer than this is behind us
STEP = 0.04                 # how far one ray step moves
REACH = 6.0                 # how far the crosshair can reach
MAX_PITCH = radians(89)     # so you cannot flip upside down
MOUSE_SENS = 0.0035
WALK_SPEED = 3.2
FPS_CAP = 20                # the video says "about twenty frames per second"
VIEW_DIST = 26.0

SKY_TOP = (78, 138, 200)
SKY_BOTTOM = (198, 218, 234)

BLOCK_COLOURS = {
    "grass": {"top": (108, 190, 76), "side": (134, 96, 67), "bottom": (110, 78, 54)},
    "dirt": {"top": (134, 96, 67), "side": (122, 87, 61), "bottom": (104, 74, 52)},
    "stone": {"top": (150, 150, 156), "side": (128, 128, 134), "bottom": (108, 108, 114)},
    "wood": {"top": (158, 120, 76), "side": (112, 82, 52), "bottom": (98, 71, 45)},
    "leaf": {"top": (62, 142, 62), "side": (52, 122, 54), "bottom": (42, 100, 46)},
    "sand": {"top": (226, 212, 154), "side": (204, 190, 134), "bottom": (184, 170, 118)},
}

# -------------------------------------------------------------- storing the world

world = {}
world[(0, 0, 0)] = "grass"
for x in range(16):
    for z in range(16):
        world[(x, 0, z)] = "grass"


def give_it_height():
    """A hill, a tree and some stone, so there is something to walk up to."""
    for x in range(11, 15):
        for z in range(3, 7):
            world[(x, 1, z)] = "dirt"
            world[(x, 2, z)] = "dirt"
            world[(x, 3, z)] = "grass"
    for y in range(1, 5):
        world[(4, y, 4)] = "wood"
    for x in range(2, 7):
        for z in range(2, 7):
            world[(x, 5, z)] = "leaf"
            if abs(x - 4) < 2 and abs(z - 4) < 2:
                world[(x, 6, z)] = "leaf"
    for x in range(6, 9):
        for z in range(11, 14):
            world[(x, 1, z)] = "stone"


give_it_height()
START = dict(world)         # so a capture run can put the world back

# -------------------------------------------------------------- the camera

cam = [8, 2, 8]
yaw = 0
pitch = 0


def view_transform(px, py, pz):
    """Move the world so the camera sits at the origin, then turn it to face +z."""
    x = px - cam[0]
    y = py - cam[1]
    z = pz - cam[2]
    cy, sy = cos(yaw), sin(yaw)
    x, z = x * cy - z * sy, x * sy + z * cy
    cp, sp = cos(pitch), sin(pitch)
    y, z = y * cp - z * sp, y * sp + z * cp
    return x, y, z


def project(x, y, z):
    """Flat screen. Divide by depth. That is the whole trick."""
    if z < NEAR:
        return None
    screen_x = x / z * focal
    screen_y = y / z * focal
    return (WIDTH / 2 + screen_x, HEIGHT / 2 - screen_y)


def distance(block):
    """How far a block is from the camera, squared."""
    bx, by, bz = block
    dx = bx + 0.5 - cam[0]
    dy = by + 0.5 - cam[1]
    dz = bz + 0.5 - cam[2]
    return dx * dx + dy * dy + dz * dz


# ------------------------------------------------------------------ drawing

# eight corners per block
CORNERS = [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1),
           (0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)]

# six faces, each four corners and the way it points
FACES = [((4, 5, 6, 7), (0, 1, 0)),
         ((0, 3, 2, 1), (0, -1, 0)),
         ((0, 1, 5, 4), (0, 0, -1)),
         ((2, 3, 7, 6), (0, 0, 1)),
         ((3, 0, 4, 7), (-1, 0, 0)),
         ((1, 2, 6, 5), (1, 0, 0))]

EDGES = [(0, 1), (1, 2), (2, 3), (3, 0),
         (4, 5), (5, 6), (6, 7), (7, 4),
         (0, 4), (1, 5), (2, 6), (3, 7)]

_fonts = {}


def text(surface, s, size=20, colour=(255, 255, 255), at=(0, 0), shadow=True):
    """Blit one line of text. Cached fonts, because SysFont is slow."""
    if size not in _fonts:
        _fonts[size] = pygame.font.SysFont("dejavusans", size, bold=False)
    img = _fonts[size].render(s, True, colour)
    if shadow:
        dark = _fonts[size].render(s, True, (0, 0, 0))
        surface.blit(dark, (at[0] + 1, at[1] + 1))
    surface.blit(img, at)
    return img.get_width()


def sky(surface):
    """A flat blue sky. Nothing clever, the world does the work."""
    for row in range(HEIGHT):
        t = row / HEIGHT
        colour = (int(SKY_TOP[0] + (SKY_BOTTOM[0] - SKY_TOP[0]) * t),
                  int(SKY_TOP[1] + (SKY_BOTTOM[1] - SKY_TOP[1]) * t),
                  int(SKY_TOP[2] + (SKY_BOTTOM[2] - SKY_TOP[2]) * t))
        pygame.draw.line(surface, colour, (0, row), (WIDTH, row))


def face_visible(centre, normal):
    """Back-face culling: is this face pointing at us?"""
    return (normal[0] * (cam[0] - centre[0]) +
            normal[1] * (cam[1] - centre[1]) +
            normal[2] * (cam[2] - centre[2])) > 0


def block_face_points(block, corner_idx):
    """The four corners of one face, in screen space, or None if it is behind us."""
    bx, by, bz = block
    points = []
    for i in corner_idx:
        ox, oy, oz = CORNERS[i]
        vx, vy, vz = view_transform(bx + ox, by + oy, bz + oz)
        p = project(vx, vy, vz)
        if p is None:
            return None
        points.append(p)
    return points


def draw_block(surface, block):
    """Project all eight corners, draw the faces that point at us, skip the rest."""
    bx, by, bz = block
    kind = world.get(block, "stone")
    palette = BLOCK_COLOURS.get(kind, BLOCK_COLOURS["stone"])
    for corner_idx, normal in FACES:
        centre = (bx + 0.5 + normal[0] * 0.5,
                  by + 0.5 + normal[1] * 0.5,
                  bz + 0.5 + normal[2] * 0.5)
        if not face_visible(centre, normal):
            continue
        points = block_face_points(block, corner_idx)
        if points is None:
            continue
        if normal[1] == 1:
            colour = palette["top"]
        elif normal[1] == -1:
            colour = palette["bottom"]
        else:
            colour = palette["side"]
        pygame.draw.polygon(surface, colour, points)
        edge = (max(colour[0] - 28, 0), max(colour[1] - 28, 0), max(colour[2] - 28, 0))
        pygame.draw.polygon(surface, edge, points, 1)


def draw_outline(surface, block, colour=(255, 255, 255), width=2):
    """Twelve edges around one block, for the block under the crosshair."""
    bx, by, bz = block
    screen = []
    for ox, oy, oz in CORNERS:
        vx, vy, vz = view_transform(bx + ox, by + oy, bz + oz)
        p = project(vx, vy, vz)
        screen.append(p)
    for a, b in EDGES:
        if screen[a] is None or screen[b] is None:
            continue
        pygame.draw.line(surface, colour, screen[a], screen[b], width)


def draw_world(surface, nearest_first=False, highlight=None):
    """Draw every block, farthest first, so the near ones land on top."""
    blocks = [b for b in world if distance(b) < VIEW_DIST * VIEW_DIST]
    blocks.sort(key=distance, reverse=True)
    if nearest_first:
        blocks.reverse()
    for block in blocks:
        draw_block(surface, block)
    if highlight is not None and highlight in world:
        draw_outline(surface, highlight)
    return blocks


def crosshair(surface, colour=(255, 255, 255)):
    cx, cy = WIDTH // 2, HEIGHT // 2
    pygame.draw.line(surface, colour, (cx - 9, cy), (cx - 3, cy), 2)
    pygame.draw.line(surface, colour, (cx + 3, cy), (cx + 9, cy), 2)
    pygame.draw.line(surface, colour, (cx, cy - 9), (cx, cy - 3), 2)
    pygame.draw.line(surface, colour, (cx, cy + 3), (cx, cy + 9), 2)


def panel(surface, lines, at=(16, 14), size=19):
    """A dark box with a few lines of text, for the frames that explain themselves."""
    if not lines:
        return
    widest = 0
    for line in lines:
        if size not in _fonts:
            _fonts[size] = pygame.font.SysFont("dejavusans", size)
        widest = max(widest, _fonts[size].size(line)[0])
    box = pygame.Surface((widest + 24, len(lines) * (size + 8) + 14), pygame.SRCALPHA)
    box.fill((10, 10, 14, 205))
    surface.blit(box, at)
    for i, line in enumerate(lines):
        text(surface, line, size, (240, 240, 245), (at[0] + 12, at[1] + 8 + i * (size + 8)))


# ---------------------------------------------------------------- the hands

def look_dir():
    """Where the camera is looking, as one unit long vector."""
    cp = cos(pitch)
    return (sin(yaw) * cp, sin(pitch), cos(yaw) * cp)


def ray_steps():
    """Every step along the crosshair, near to far."""
    dx, dy, dz = look_dir()
    steps = []
    for i in range(1, int(REACH / STEP)):
        x = cam[0] + dx * i * STEP
        y = cam[1] + dy * i * STEP
        z = cam[2] + dz * i * STEP
        steps.append((x, y, z, (math.floor(x), math.floor(y), math.floor(z))))
    return steps


def raycast():
    """Step along the line in small steps. The first block we hit is the one we see."""
    for x, y, z, block in ray_steps():
        if block in world:
            return block
    return None


def place_block():
    """Right click adds one next to the block we are looking at."""
    previous = None
    for x, y, z, block in ray_steps():
        if block in world:
            if previous is not None and previous not in world:
                here = (math.floor(cam[0]), math.floor(cam[1]), math.floor(cam[2]))
                if previous != here:
                    world[previous] = "stone"
                    return previous
            return None
        previous = block
    return None


class Held:
    """Stands in for pygame.key.get_pressed() when a capture run needs to hold a key."""

    def __init__(self, *keys):
        self.down = set(keys)

    def __getitem__(self, key):
        return key in self.down


def move(keys, dt):
    """W moves forward, S back, A and D sideways. Forward is flattened to the floor."""
    dx = sin(yaw)
    dz = cos(yaw)
    speed = WALK_SPEED * dt
    if keys[pygame.K_w]:
        cam[0] += dx * speed
        cam[2] += dz * speed
    if keys[pygame.K_s]:
        cam[0] -= dx * speed
        cam[2] -= dz * speed
    if keys[pygame.K_a]:
        cam[0] -= cos(yaw) * speed
        cam[2] += sin(yaw) * speed
    if keys[pygame.K_d]:
        cam[0] += cos(yaw) * speed
        cam[2] -= sin(yaw) * speed


def look(rel_x, rel_y):
    """Mouse left and right changes yaw. Up and down changes pitch, and we clamp it."""
    global yaw, pitch
    yaw = yaw + rel_x * MOUSE_SENS
    pitch = pitch - rel_y * MOUSE_SENS
    pitch = max(-MAX_PITCH, min(MAX_PITCH, pitch))


# -------------------------------------------------------------- the game loop

def draw_frame(surface, overlay=None, nearest_first=False, highlight=None,
               minimap=False, ray_dots=None, path=None, show_fps=None):
    sky(surface)
    draw_world(surface, nearest_first=nearest_first, highlight=highlight)
    crosshair(surface)
    if minimap:
        draw_minimap(surface, ray_dots=ray_dots, highlight=highlight, path=path)
    if overlay:
        panel(surface, overlay)
    if show_fps is not None:
        text(surface, "%d fps" % show_fps, 22, (255, 235, 120), (WIDTH - 96, 14))


def run_game():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("I Made Minecraft in Python. No Game Engine.")
    clock = pygame.time.Clock()
    pygame.event.set_grab(True)
    pygame.mouse.set_visible(False)
    running = True
    while running:
        dt = clock.tick(FPS_CAP) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            elif event.type == pygame.MOUSEMOTION:
                look(event.rel[0], event.rel[1])
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    hit = raycast()
                    if hit is not None:
                        world.pop(hit, None)
                elif event.button == 3:
                    place_block()
        move(pygame.key.get_pressed(), dt)
        draw_frame(screen, show_fps=int(clock.get_fps()))
        pygame.display.flip()
    pygame.quit()
