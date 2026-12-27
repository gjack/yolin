"""Lay out a diagram: where each box goes, and how the arrows get between them.

Boxes are arranged in layers that follow the arrows. An arrow that skips a layer
goes around the side of the boxes if it can. Otherwise it gets a slot of its own
in that layer, so it never runs behind a box. An arrow that goes back to an
earlier layer runs along a lane on the other side.

Positions here are (along, across): along the arrows, then across them. They only
become x and y at the end, which is how one layout can go right or down.
"""

import math
from collections import defaultdict

from yolin.shapes import SHAPES

ROOM = (1640, 670)  # the space under a heading in a wide video
FONTS = (40, 36, 32, 28)
NARROW_FONTS = (*FONTS, 24)
NOTE = 0.76  # the size of a note compared with its label
ARROW_FONT = 28
LABEL_HEIGHT = 44
SLOT = 40  # the room for an arrow that passes through a layer
HEAD = 20  # the length of an arrowhead
LANE = 56
GAPS = {"right": (110, 64), "down": (76, 56)}  # between layers, roomy and tight
TURN = 44  # how far an arrow goes past a box before it turns


def text_width(text: str, font: float) -> float:
    return len(text) * font * 0.57


def wrapped(text: str, font: float, width: float) -> int:
    """About how many lines the text takes, or 0 if a word doesn't fit."""
    lines, used = 1, 0.0
    for word in text.split():
        size = text_width(word, font)
        if size > width:
            return 0
        space = text_width(" ", font) if used else 0
        if used + space + size > width:
            lines, used, space = lines + 1, 0.0, 0
        used += space + size
    return lines


def find_layers(ids: list[str], arrows: list[tuple[str, str]]) -> tuple[dict[str, int], set[int]]:
    """Return each box's layer, and which arrows go back to an earlier one."""
    leaving = defaultdict(list)
    for n, (start, end) in enumerate(arrows):
        leaving[start].append((n, end))
    back, state, order = set(), {}, []

    def visit(box):
        state[box] = "open"
        for n, end in leaving[box]:
            if state.get(end) == "open":
                back.add(n)
            elif end not in state:
                visit(end)
        state[box] = "done"
        order.append(box)

    for box in ids:
        if box not in state:
            visit(box)
    forward = [a for n, a in enumerate(arrows) if n not in back]
    layer = dict.fromkeys(ids, 0)
    for box in reversed(order):
        for start, end in forward:
            if start == box:
                layer[end] = max(layer[end], layer[box] + 1)
    # Keep a box that nothing leads to next to the one it leads to.
    for box in ids:
        ends = [layer[end] for start, end in forward if start == box]
        if ends and not any(end == box for _, end in forward):
            layer[box] = min(ends) - 1
    return layer, back


def arrange(layers: list[list], links: list[tuple]) -> None:
    """Reorder the boxes within each layer, to cross fewer arrows and shorten them."""
    listed = {item: n for layer in layers for n, item in enumerate(layer)}

    def cost():
        place = {item: n - (len(layer) - 1) / 2 for layer in layers for n, item in enumerate(layer)}
        crossings = sum(
            (place[a] - place[c]) * (place[b] - place[d]) < 0
            for n, (a, b, at) in enumerate(links) for c, d, other in links[n + 1:] if at == other)
        length = sum(abs(place[a] - place[b]) for a, b, _ in links)
        moved = sum(abs(listed[item] - n) for layer in layers for n, item in enumerate(layer))
        return crossings * 100 + length + moved * 0.01

    best, improved = cost(), True
    while improved:
        improved = False
        for layer in layers:
            for i in range(len(layer)):
                for j in range(i + 1, len(layer)):
                    layer[i], layer[j] = layer[j], layer[i]
                    if (now := cost()) < best - 1e-9:
                        best, improved = now, True
                    else:
                        layer[i], layer[j] = layer[j], layer[i]


def layouts(boxes: list[dict], arrows: list[dict], direction: str | None = None) -> dict:
    """A layout for each shape. One that can't be made to fit is another shape's, but smaller."""
    found, rooms = {}, {}
    for name, shape in SHAPES.items():
        width, height = shape.room
        room = rooms[name] = (min(ROOM[0], width), height - 140)
        if name == "wide":
            found[name] = layout(boxes, arrows, direction, room)
            continue
        # The chosen direction may only suit a wide video.
        for way in dict.fromkeys((direction, None)):
            try:
                found[name] = layout(boxes, arrows, way, room, NARROW_FONTS)
                break
            except ValueError:
                pass
    fitted = {}
    for name, (width, height) in rooms.items():
        def zoom(placed):
            return min(1, width / placed["width"], height / placed["height"])
        best = found.get(name) or max(found.values(), key=zoom)  # the least shrunk
        fitted[name] = {**best, "zoom": round(zoom(best), 3)}
    return fitted


def layout(boxes: list[dict], arrows: list[dict], direction: str | None = None,
           room: tuple[int, int] = ROOM, fonts: tuple[int, ...] = FONTS) -> dict:
    """Place everything, using the direction that allows the largest text."""
    ids = [box["id"] for box in boxes]
    ends = [(arrow["from"], arrow["to"]) for arrow in arrows]
    layer, back = find_layers(ids, ends)
    # Two arrows between the same boxes, one each way, run side by side.
    pairs = {n for n in back if (ends[n][1], ends[n][0]) in ends
             and layer[ends[n][0]] - layer[ends[n][1]] == 1}
    # Arrows that skip a layer go around, if nothing is between their boxes and the side.
    around = {n for n, (start, end) in enumerate(ends) if n not in back and layer[end] - layer[start] > 1}
    while True:
        layers = [[] for _ in range(max(layer.values()) + 1)]
        for box in ids:
            layers[layer[box]].append(box)
        routes, links = {}, []
        for n, (start, end) in enumerate(ends):
            if n in back or n in around:
                continue
            stops = [start, *((n, i) for i in range(layer[start] + 1, layer[end])), end]
            for i, slot in enumerate(stops[1:-1], layer[start] + 1):
                layers[i].append(slot)
            links += [(a, b, i) for i, (a, b) in enumerate(zip(stops, stops[1:]), layer[start])]
            routes[n] = stops
        arrange(layers, links)
        enclosed = {n for n in around if any(layers[layer[box]][0] != box for box in ends[n])}
        if not enclosed:
            break
        around -= enclosed

    for font in fonts:
        for way in ([direction] if direction else ["right", "down"]):
            for gap in GAPS[way]:
                placed = place(boxes, arrows, layers, layer, routes, back, pairs, around, font, gap,
                               way == "down", room)
                if placed:
                    return {"font": font, "direction": way, **placed}
    raise ValueError("the diagram doesn't fit. Use fewer boxes, shorter words, or two scenes")


def place(boxes, arrows, layers, layer, routes, back, pairs, around, font, gap, down, room) -> dict | None:
    """Try one text size and direction. Returns nothing if it doesn't fit."""
    across_whole = room[0] if down else room[1]
    along_room, across_room = reversed(room) if down else room
    label = max((text_width(a["label"], ARROW_FONT) + 36 for a in arrows if a["label"]), default=0)
    loops = [n for n in range(len(arrows)) if n in back and n not in pairs]
    lane = max(LANE, label + 16) if down else LANE
    across_room -= lane * (len(loops) + len(around))
    along_room -= 2 * TURN if loops else 0

    # The space after each layer, wider where an arrow has a label
    gaps = [gap] * (len(layers) - 1)
    for n, arrow in enumerate(arrows):
        if arrow["label"] and n not in loops and n not in around:
            i = min(layer[arrow["from"]], layer[arrow["to"]])
            needed = LABEL_HEIGHT if down else text_width(arrow["label"], ARROW_FONT) + 28
            gaps[i] = max(gaps[i], needed + (60 if room[0] == ROOM[0] else 44))

    # Box sizes
    count, most = len(layers), max(sum(isinstance(i, str) for i in items) for items in layers)
    if down:
        side = 60 if room[0] == ROOM[0] else 32
        width = min(420, (across_room - side * (most - 1)) / most)
    else:
        side = 36
        width = min(360, (along_room - sum(gaps)) / count)
    inner = width - 40
    height = 0
    for box in boxes:
        lines = wrapped(box["label"], font, inner)
        extra = wrapped(box["note"], font * NOTE, inner) if box["note"] else 0
        if not lines or lines > 3 or (box["note"] and not extra):
            return None
        height = max(height, lines * font * 1.2 + (extra * font * NOTE * 1.25 + 6 if extra else 0) + 44)
    if pairs and not down:
        height = max(height, 130)  # room for arrows side by side
    size, breadth = (height, width) if down else (width, height)
    length = size * count + sum(gaps)
    sizes = [[breadth if isinstance(item, str) else SLOT for item in items] for items in layers]
    widest = max(sum(s) + side * (len(s) - 1) for s in sizes)
    if length > along_room + 0.1 or widest > across_room + 0.1:
        return None
    # Use spare room for longer arrows, up to a point
    extra = min(36 if down else 80, (along_room - length) / max(1, count - 1))
    gaps = [gap + extra for gap in gaps]
    length += extra * len(gaps)

    # Positions, centered in the space
    first = (along_room - length) / 2 + (TURN if loops else 0)
    start_of = [first + i * size + sum(gaps[:i]) for i in range(count)]
    center = {}
    for items, item_sizes in zip(layers, sizes):
        # Center the boxes. Slots at either end hang over, rather than push them aside.
        real = [n for n, item in enumerate(items) if isinstance(item, str)]
        before = sum(item_sizes[:real[0]]) + side * real[0]
        span = sum(item_sizes[real[0]:real[-1] + 1]) + side * (real[-1] - real[0])
        at = across_room / 2 - span / 2 - before
        for item, item_size in zip(items, item_sizes):
            center[item] = at + item_size / 2
            at += item_size + side
    outside = max(center[item] + s / 2 for items, ss in zip(layers, sizes) for item, s in zip(items, ss))
    inside = [min(center[item] - s / 2 for item, s in zip(items, ss)) for items, ss in zip(layers, sizes)]
    # Where each arrow that goes around runs: just clear of what it passes, short ones first
    around_at = {}
    for n in sorted(around, key=lambda n: layer[arrows[n]["to"]] - layer[arrows[n]["from"]]):
        passed = range(layer[arrows[n]["from"]], layer[arrows[n]["to"]] + 1)
        around_at[n] = min(inside[i] for i in passed) - lane / 2
        for i in passed:
            inside[i] = around_at[n] - lane / 2
    top = min(inside)
    across_total = outside + lane * len(loops)
    if across_total - top > across_whole + 0.1:
        return None

    def xy(along, across):
        return (round(across, 1), round(along, 1)) if down else (round(along, 1), round(across, 1))

    def curve(a, b):
        middle = (a[0] + b[0]) / 2
        return "C" + " ".join("{} {}".format(*xy(*p)) for p in ((middle, a[1]), (middle, b[1]), b))

    def on_curve(a, b, t):
        middle = (a[0] + b[0]) / 2
        u = 1 - t
        return (u**3 * a[0] + 3 * u * u * t * middle + 3 * u * t * t * middle + t**3 * b[0],
                a[1] * (u**3 + 3 * u * u * t) + b[1] * (3 * u * t * t + t**3))

    forward_angle, backward_angle = (90, 270) if down else (0, 180)
    # Into a box from the lanes: the ones for going back, and the ones for going around
    from_back, from_around = (180, 0) if down else (270, 90)
    # Arrows meet a box at the middle of its side. Where two of them run side by side,
    # everything on that side gets a place of its own, in the order it leads away.
    meeting = defaultdict(list)
    for n, (start, end) in enumerate((arrow["from"], arrow["to"]) for arrow in arrows):
        if n in pairs:
            meeting[end, "out"].append((center[start], 1, n))
            meeting[start, "in"].append((center[end], 1, n))
        elif n in routes:
            meeting[start, "out"].append((center[routes[n][1]], 0, n))
            meeting[end, "in"].append((center[routes[n][-2]], 0, n))
    port = {}
    for (box, side_name), meets in meeting.items():
        spacing = 0
        if any(n in pairs for *_, n in meets):
            spacing = min(max(56, label) if down else 56, (breadth - 40) / (len(meets) - 1))
        for i, (*_, n) in enumerate(sorted(meets)):
            port[n, side_name] = center[box] + (i - (len(meets) - 1) / 2) * spacing
    labels, drawn, used = [], [], defaultdict(int)

    def add_label(n, spots):
        if not arrows[n]["label"]:
            return None
        wide = text_width(arrows[n]["label"], ARROW_FONT) + 28

        def overlap(spot):
            x, y = xy(*spot)
            return sum(max(0, (wide + w) / 2 - abs(x - a)) * max(0, LABEL_HEIGHT - abs(y - b))
                       for a, b, w in labels)

        x, y = xy(*min(spots, key=overlap))  # the first spot with the least overlap
        labels.append((x, y, wide))
        return {"text": arrows[n]["label"], "x": x, "y": y}

    for n, arrow in enumerate(arrows):
        a, b = arrow["from"], arrow["to"]
        tail = HEAD if arrow["both"] else 0
        if n in loops or n in around:
            if n in loops:
                across, edge_item, toward = outside + lane * (loops.index(n) + 0.5), -1, 1
                into = from_back
            else:
                across, edge_item, toward, into = around_at[n], 0, -1, from_around
            path_points, angles = [], []
            for box, sign in ((a, 1), (b, -1)):
                on_edge = layers[layer[box]][edge_item] == box
                if on_edge:  # nothing between this box and the lane
                    shift = used[box, toward] * 36
                    used[box, toward] += 1
                    along = start_of[layer[box]] + size / 2 + shift
                    path_points.append([(along, center[box] + toward * breadth / 2)])
                    angles.append(into)
                else:
                    edge = start_of[layer[box]] + (size if sign > 0 else 0)
                    path_points.append([(edge, center[box]), (edge + sign * TURN, center[box])])
                    angles.append(backward_angle if sign > 0 else forward_angle)
            leave, arrive = path_points
            tips = [(arrive[0], angles[1])]
            arrive[0] = pull(arrive[0], angles[1], down)
            if arrow["both"]:
                tips.append((leave[0], angles[0]))
                leave[0] = pull(leave[0], angles[0], down)
            points = [*leave, (leave[-1][0], across), (arrive[-1][0], across), *reversed(arrive)]
            path = rounded([xy(*p) for p in points])
            middle = (leave[-1][0] + arrive[-1][0]) / 2
            spots = [(middle + d, across) for d in (0, -120, 120)]
        elif n in pairs:
            p, q = (start_of[layer[a]], port[n, "in"]), (start_of[layer[b]] + size, port[n, "out"])
            path = "M{} {}".format(*xy(p[0] - tail, p[1])) + curve((p[0] - tail, p[1]), (q[0] + HEAD, q[1]))
            tips = [(q, backward_angle), (p, forward_angle)][:2 if tail else 1]
            spots = [on_curve(p, q, t) for t in (0.5, 0.35, 0.65)]
        else:
            stops = routes[n]
            begin = p = (start_of[layer[a]] + size, port[n, "out"])
            finish = (start_of[layer[b]], port[n, "in"])
            path, spots = "M{} {}".format(*xy(p[0] + tail, p[1])), []
            for i, stop in enumerate(stops[1:], layer[a] + 1):
                q = finish if stop == b else (start_of[i], center[stop])
                line_start = (p[0] + tail, p[1]) if p == begin else p
                path += curve(line_start, (q[0] - HEAD, q[1]) if stop == b else q)
                spots += [on_curve(p, q, t) for t in (0.5, 0.65, 0.35)]
                if stop != b:
                    p = (start_of[i] + size, center[stop])
                    path += "L{} {}".format(*xy(*p))
            tips = [(finish, forward_angle), (begin, backward_angle)][:2 if tail else 1]
        drawn.append({
            "from": a, "to": b, "path": path, "label": add_label(n, spots),
            "tips": [{"x": xy(*spot)[0], "y": xy(*spot)[1], "angle": angle} for spot, angle in tips],
        })

    placed = []
    for box in boxes:
        x, y = xy(start_of[layer[box["id"]]], center[box["id"]] - breadth / 2)
        placed.append({**box, "x": x, "y": y, "width": round(width, 1), "height": round(height, 1)})
    # Trim the empty space above and below, so the diagram sits close to its heading.
    if down:
        spare, total = first - (TURN if loops else 0), length + (2 * TURN if loops else 0)
        shift_x, shift_y = (room[0] - across_total - top) / 2, -spare
        view = (room[0], total)
    else:
        shift_x, shift_y = 0, -top
        view = (room[0], across_total - top)
    return {"boxes": placed, "arrows": drawn, "shift": [round(shift_x, 1), round(shift_y, 1)],
            "width": view[0], "height": round(view[1], 1)}


def step(angle: int, down: bool) -> tuple[int, int]:
    """The (along, across) direction of an angle on the page."""
    x, y = round(math.cos(math.radians(angle))), round(math.sin(math.radians(angle)))
    return (y, x) if down else (x, y)


def pull(point, angle, down):
    """Stop a line short of its box, to leave room for the arrowhead."""
    along, across = step(angle, down)
    return point[0] - along * HEAD, point[1] - across * HEAD


def rounded(points: list[tuple[float, float]], radius: float = 22) -> str:
    """A line through the points, with round corners."""
    path = "M{} {}".format(*points[0])
    for before, corner, after in zip(points, points[1:], points[2:]):
        for other, command in ((before, "L"), (after, "Q")):
            distance = math.dist(corner, other)
            part = min(radius, distance / 2) / distance if distance else 0
            spot = [round(c + (o - c) * part, 1) for c, o in zip(corner, other)]
            path += "L{} {}".format(*spot) if command == "L" else "Q{} {} {} {}".format(*corner, *spot)
    return path + "L{} {}".format(*points[-1])
