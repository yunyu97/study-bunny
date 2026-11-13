"""
Study Bunny - an interactive desktop pet with a 25 / 5 Pomodoro timer.

The bunny is a cut-out puppet (sprites/ + rig.json, made by prepare_bunny_sprites.py):
ears, head, forearms and body are separate layers moved every frame, and the eyes are
drawn over the face for blinking, happy and sleepy looks.

Interactions
  * Hops along the taskbar on its own; click it to make it jump.
  * Double-click: start / pause the 25-minute timer.
  * Hover over its head and it closes its eyes and leans in; stroke it back and forth
    and its ears wiggle and hearts float up.
  * Its ears perk up when the pointer comes near and droop during breaks.
  * Drag it to pick it up; let go and it drops (throw it and it flies).
  * Every finished session it cheers and earns a carrot; drag the carrot from the
    badge to its mouth to feed it. Sessions are counted per day.
  * After 2 hours of study it says "I need some rest now!", runs to a rabbit hole
    and sleeps in it (zzz) for 15 minutes. Click the hole to wake it early.
"""
import json
import math
import random
import sys
from datetime import date
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QCursor, QFont, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QApplication, QMenu, QWidget

WORK_MIN, BREAK_MIN = 25, 5
REST_AFTER_S = 2 * 60 * 60           # accumulated study time before the bunny insists on a rest
REST_MIN = 15                        # nap length in the rabbit hole


def resource_path(rel):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def approach(v, target, step):
    return min(v + step, target) if v < target else max(v - step, target)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def heart_path(cx, cy, s):
    p = QPainterPath()
    p.moveTo(cx, cy + s * 0.35)
    p.cubicTo(cx - s * 1.1, cy - s * 0.35, cx - s * 0.45, cy - s * 1.05, cx, cy - s * 0.45)
    p.cubicTo(cx + s * 0.45, cy - s * 1.05, cx + s * 1.1, cy - s * 0.35, cx, cy + s * 0.35)
    return p


def draw_carrot(p, cx, cy, size, angle=0.0):
    p.save()
    p.translate(cx, cy)
    p.rotate(angle)
    s = size
    leaves = QColor("#5fae4a")
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(leaves)
    for a in (-28, 0, 28):
        p.save()
        p.rotate(a)
        p.drawEllipse(QRectF(-s * 0.12, -s * 0.95, s * 0.24, s * 0.5))
        p.restore()
    body = QPainterPath()
    body.moveTo(-s * 0.26, -s * 0.5)
    body.quadTo(0, -s * 0.62, s * 0.26, -s * 0.5)
    body.quadTo(s * 0.18, s * 0.2, 0, s * 0.62)
    body.quadTo(-s * 0.18, s * 0.2, -s * 0.26, -s * 0.5)
    g = QLinearGradient(QPointF(-s * 0.3, 0), QPointF(s * 0.3, 0))
    g.setColorAt(0, QColor("#f08a24"))
    g.setColorAt(1, QColor("#d9661a"))
    p.setBrush(g)
    p.setPen(QPen(QColor("#a84c10"), max(1.0, s * 0.05)))
    p.drawPath(body)
    p.setPen(QPen(QColor(150, 70, 20, 150), max(1.0, s * 0.04)))
    for y in (-0.25, 0.0, 0.25):
        p.drawLine(QPointF(-s * 0.15, s * y), QPointF(-s * 0.02, s * (y + 0.04)))
    p.restore()


# ---------------------------------------------------------------------------
# The rabbit hole (its own window on the taskbar while the bunny naps)
# ---------------------------------------------------------------------------
class RabbitHole(QWidget):
    W, H = 170, 150
    GROUND = 118          # y of the ground line inside this window

    def __init__(self, bunny):
        super().__init__()
        self.bunny = bunny
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(self.W, self.H)
        self.grow = 0.0          # 0..1 hole opening animation
        self.zs = []             # floating z's: [x, y, age]
        self.z_clock = 0.0
        self.sleeping = False
        self.label = ""

    def place(self, center_x, ground_y):
        self.move(int(center_x - self.W / 2), int(ground_y - self.GROUND))

    def center_x(self):
        return self.x() + self.W / 2

    def advance(self, dt, target_open):
        self.grow = approach(self.grow, 1.0 if target_open else 0.0, dt * 2.5)
        if self.sleeping:
            self.z_clock += dt
            if self.z_clock > 0.9:
                self.z_clock = 0.0
                self.zs.append([self.W / 2 + random.uniform(-6, 6), self.GROUND - 8, 0.0])
        for z in self.zs:
            z[2] += dt
            z[1] -= dt * 22
            z[0] += math.sin(z[2] * 2.2) * dt * 14
        self.zs = [z for z in self.zs if z[2] < 3.2]
        self.update()

    def mousePressEvent(self, e):
        if self.sleeping:
            self.bunny.wake_up()

    def draw_hole(self, p, cx, ground, part):
        g = ease(self.grow)
        if g <= 0.01:
            return
        rx, ry = 45 * g, 12 * g
        if part == "back":
            # dirt mound behind the opening
            mound = QPainterPath()
            mound.addEllipse(QPointF(cx, ground + 2), rx + 20 * g, ry + 7 * g)
            dirt = QRadialGradient(QPointF(cx, ground - 4), rx + 30)
            dirt.setColorAt(0, QColor("#a87449"))
            dirt.setColorAt(1, QColor("#6f4a2c"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(dirt)
            p.drawPath(mound)
            hole = QRadialGradient(QPointF(cx, ground + 3), rx)
            hole.setColorAt(0, QColor("#1b120c"))
            hole.setColorAt(1, QColor("#3d281a"))
            p.setBrush(hole)
            p.drawEllipse(QPointF(cx, ground), rx, ry)
        else:
            # front lip of the hole, drawn over the bunny as it goes in / comes out
            lip = QPainterPath()
            lip.moveTo(cx - rx - 6, ground)
            lip.cubicTo(cx - rx, ground + ry + 6, cx + rx, ground + ry + 6, cx + rx + 6, ground)
            lip.cubicTo(cx + rx * 0.7, ground + ry * 0.7, cx - rx * 0.7, ground + ry * 0.7, cx - rx - 6, ground)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#8c5d37"))
            p.drawPath(lip)
            for i in range(5):
                p.setBrush(QColor("#7a4f2e"))
                p.drawEllipse(QPointF(cx - rx * 0.8 + i * rx * 0.4, ground + ry * 0.75), 3.5 * g, 2.5 * g)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.draw_hole(p, self.W / 2, self.GROUND, "back")
        self.draw_hole(p, self.W / 2, self.GROUND, "front")
        f = QFont("Segoe UI", 1)
        for x, y, age in self.zs:
            a = max(0.0, 1 - age / 3.2)
            f.setPixelSize(int(11 + age * 5))
            f.setWeight(QFont.Weight.Bold)
            p.setFont(f)
            p.setPen(QColor(90, 110, 170, int(230 * a)))
            p.drawText(QPointF(x, y), "z" if age < 1.4 else "Z")
        if self.sleeping and self.label:
            f.setPixelSize(10)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            r = QRectF(self.W / 2 - 52, 4, 104, 17)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 215))
            p.drawRoundedRect(r, 10, 10)
            p.setPen(QColor("#5b4a3a"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.label)
        p.end()


# ---------------------------------------------------------------------------
# The bunny
# ---------------------------------------------------------------------------
class StudyBunny(QWidget):
    W, H = 240, 336
    GROUND_Y = 286            # where the paws touch the floor; the timer badge sits underneath,
                              # so the bunny stands on it and nothing hides behind the taskbar
    S = 0.16                  # sprite px -> screen px (bunny ~190 px tall)
    K = S / 0.22              # size factor relative to the original layout
    BADGE_W, BADGE_H = 150, 40

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.resize(self.W, self.H)
        self.settings = QSettings("StudyBunny", "StudyBunny")
        self.load_parts()

        geo = QApplication.primaryScreen().availableGeometry()
        self.min_x = geo.left() - 45
        self.max_x = geo.right() - self.W + 45
        self.floor_y = geo.bottom() - self.H + 1          # window bottom on the taskbar
        self.x, self.y = float(self.max_x - 160), float(self.floor_y)
        self.vx = self.vy = 0.0

        # behaviour
        self.state, self.state_t, self.state_len = "idle", 0.0, 3.0
        self.wander = True
        self.target_x = self.x
        self.hop_phase, self.hop_len, self.hop_time, self.hop_height = 0.0, 0.0, 0.55, 26.0
        self.after_hops = None
        self.facing = 0.0             # -1 left .. 1 right lean while moving
        self.time = 0.0

        # animated pose (smoothed)
        self.pose = dict(hop=0.0, sx=1.0, sy=1.0, lean=0.0, head=0.0, head_dy=0.0,
                         ear_l=0.0, ear_r=0.0, arm_l=0.0, arm_r=0.0, swing=0.0)
        self.blink_t, self.next_blink = 0.0, random.uniform(2, 5)
        self.eyes = "open"            # open / happy / sleepy
        self.blush = 0.0
        self.perk = 0.0
        self.droop = 0.0

        # petting
        self.over_head = False
        self.head_hover_t = 0.0
        self.stroke = 0.0
        self.last_mx = None
        self.hearts = []
        self.heart_clock = 0.0

        # mouse
        self.pressed = False
        self.press_pos = QPointF()
        self.dragging = False
        self.drag_offset = QPointF()
        self.drag_hist = []
        self.click_timer = QTimer(self)
        self.click_timer.setSingleShot(True)
        self.click_timer.timeout.connect(self.single_click)
        self.carrying = False
        self.carry_pos = QPointF()

        # timer / progress
        self.mode, self.remaining, self.running = "Work", WORK_MIN * 60, False
        self.work_seconds = 0
        today = date.today().isoformat()
        if self.settings.value("day", "") != today:
            self.settings.setValue("day", today)
            self.settings.setValue("sessions", 0)
        self.sessions = int(self.settings.value("sessions", 0))
        self.carrots = int(self.settings.value("carrots", 1))
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(1000)

        # speech bubble / munching / rest
        self.bubble, self.bubble_t = "", 0.0
        self.munch_t = 0.0
        self.crumbs = []
        self.stretch_clock = 0.0
        self.resting = False
        self.rest_left = 0.0
        self.dive = 0.0               # 0 = on the ground, 1 = fully inside the hole
        self.hole = RabbitHole(self)

        self.elapsed = QElapsedTimer()
        self.elapsed.start()
        self.anim = QTimer(self)
        self.anim.setTimerType(Qt.TimerType.PreciseTimer)
        self.anim.timeout.connect(self.step)
        self.anim.start(16)
        self.move(int(self.x), int(self.y))

    # ------------------------------------------------------------------ assets
    def load_parts(self):
        d = resource_path("sprites")
        rig = json.loads((d / "rig.json").read_text())
        self.ground_sprite = rig["ground"]
        self.sprite_w = rig["size"][0]
        dpr = QApplication.primaryScreen().devicePixelRatio()
        self.parts = {}
        for name, info in rig["parts"].items():
            img = QImage(str(d / f"{name}.png"))
            w, h = img.width() * self.S, img.height() * self.S
            scaled = img.scaled(int(round(w * dpr)), int(round(h * dpr)),
                                Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            pm = QPixmap.fromImage(scaled)
            pm.setDevicePixelRatio(dpr)
            self.parts[name] = (pm, QPointF(*info["offset"]) * self.S, QPointF(*info["pivot"]) * self.S)
            if name == "head":
                head_img, head_off = img, info["offset"]
        face = rig["face"]
        self.eye_c = [QPointF(*face["eye_l"]) * self.S, QPointF(*face["eye_r"]) * self.S]
        self.mouth = QPointF(*face["mouth"]) * self.S
        # fur colour for eyelids: average of the fur in a ring around each eye
        cols = []
        for ex, ey in (face["eye_l"], face["eye_r"]):
            for a in range(0, 360, 20):
                px = int(ex - head_off[0] + 48 * math.cos(math.radians(a)))
                py = int(ey - head_off[1] + 46 * math.sin(math.radians(a)))
                if 0 <= px < head_img.width() and 0 <= py < head_img.height():
                    c = head_img.pixelColor(px, py)
                    if c.alpha() > 200 and c.lightness() > 170:
                        cols.append(c)
        n = max(1, len(cols))
        self.fur = QColor(sum(c.red() for c in cols) // n, sum(c.green() for c in cols) // n,
                          sum(c.blue() for c in cols) // n)
        # side view, used while hopping: 4 frames (crouch, push-off, mid-air, landing),
        # paws held at the chest; drawn mirrored when hopping to the left
        self.side = []
        side_json = d / "side.json"
        if side_json.exists():
            meta = json.loads(side_json.read_text())
            k = meta["scale"] * self.K
            for fr in meta["frames"]:
                img = QImage(str(d / fr["file"]))
                scaled = img.scaled(int(round(img.width() * k * dpr)), int(round(img.height() * k * dpr)),
                                    Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                right = QPixmap.fromImage(scaled)
                left = QPixmap.fromImage(scaled.flipped(Qt.Orientation.Horizontal))
                for pm in (right, left):
                    pm.setDevicePixelRatio(dpr)
                ax, ay = fr["anchor"][0] * k, fr["anchor"][1] * k
                w = img.width() * k
                self.side.append({"right": (right, QPointF(-ax, -ay)), "left": (left, QPointF(-(w - ax), -ay))})
        self.side_frame = None          # index into self.side while hopping, else None
        self.hop_dir = 1.0


    # ------------------------------------------------------------------ geometry
    def feet_center(self):
        """Window-local point under the paws (bunny's ground anchor)."""
        return QPointF(self.W / 2, self.GROUND_Y)

    def head_point_local(self):
        """Approximate window-local centre of the face."""
        top = self.GROUND_Y - (self.ground_sprite - 150) * self.S - self.pose["hop"]
        return QPointF(self.W / 2, top)

    def in_head(self, pos):
        hc = self.head_point_local()
        return abs(pos.x() - hc.x()) < 30 and -30 < pos.y() - hc.y() < 22

    def mouth_local(self):
        return QPointF(self.W / 2 + (self.mouth.x() - self.sprite_w * self.S / 2),
                       self.GROUND_Y - (self.ground_sprite * self.S - self.mouth.y()) - self.pose["hop"])

    def badge_rect(self):
        """Timer badge under the bunny's paws (she stands on it); the space above her head
        stays free for hearts and speech bubbles."""
        return QRectF((self.W - self.BADGE_W) / 2, self.GROUND_Y + 6, self.BADGE_W, self.BADGE_H)

    def carrot_icon_rect(self):
        b = self.badge_rect()
        return QRectF(b.right() - 34, b.top() + 4, 30, 32)

    # ------------------------------------------------------------------ states
    def enter(self, state, length=0.0):
        self.state, self.state_t, self.state_len = state, 0.0, length
        if state != "hop":
            self.side_frame = None

    def hop_to(self, x, run=False, then=None):
        self.target_x = max(self.min_x, min(self.max_x, x))
        self.hop_time = 0.40 if run else 0.48
        self.hop_height = 19.0 if run else 12.0
        self.hop_step = 66.0 if run else 34.0
        self.hop_phase = 0.0
        self.after_hops = then
        self.enter("hop")

    def choose_next(self):
        if self.mode == "Break":
            self.enter("idle", random.uniform(4, 8))
            return
        r = random.random()
        if self.wander and r < 0.5:
            dist = random.choice([random.uniform(80, 200)] * 3 + [random.uniform(260, 480)])
            d = -1 if random.random() < 0.5 else 1
            if not (self.min_x < self.x + d * dist < self.max_x):
                d = -d
            self.hop_to(self.x + d * dist)
        elif r < 0.62:
            self.jump()
        else:
            self.enter("idle", random.uniform(3, 7))

    def jump(self):
        self.enter("jump", 0.75)

    def say(self, text, secs=3.0):
        self.bubble, self.bubble_t = text, secs

    # ------------------------------------------------------------------ timer
    def tick(self):
        if self.resting:
            self.rest_left -= 1
            m, s = divmod(max(0, int(self.rest_left)), 60)
            self.hole.label = f"Napping  {m:02d}:{s:02d}"
            if self.rest_left <= 0:
                self.wake_up()
            return
        if not self.running:
            return
        if self.mode == "Work":
            self.work_seconds += 1
        self.remaining -= 1
        if self.remaining <= 0:
            if self.mode == "Work":
                self.sessions += 1
                self.carrots += 1
                self.settings.setValue("sessions", self.sessions)
                self.settings.setValue("carrots", self.carrots)
                self.mode, self.remaining = "Break", BREAK_MIN * 60
                self.say("Session done! Have a carrot!", 4.0)
                self.enter("cheer", 3.0)
            else:
                self.mode, self.remaining = "Work", WORK_MIN * 60
                self.say("Break's over, back to work!", 3.0)
                self.jump()
        if self.mode == "Work" and self.work_seconds >= REST_AFTER_S and not self.resting \
                and self.state not in ("announce", "dive") and self.after_hops != "dive":
            self.start_rest()
        self.update()

    def start_pause(self):
        if self.resting:
            return
        self.running = not self.running
        self.say("Let's study!" if self.running else "Paused", 1.6)
        self.update()

    def reset_timer(self):
        self.running, self.mode, self.remaining = False, "Work", WORK_MIN * 60
        self.update()

    def skip(self):
        self.remaining = 1
        self.running = True

    # ------------------------------------------------------------------ rest in the hole
    def start_rest(self):
        self.running = False
        self.say("I need some rest now!", 2.6)
        self.enter("announce", 2.4)

    def go_to_hole(self):
        geo = QApplication.primaryScreen().availableGeometry()
        cx = self.x + self.W / 2
        hx = cx - 280 if cx > geo.center().x() else cx + 280
        hx = max(geo.left() + 100, min(geo.right() - 100, hx))
        self.hole.place(hx, self.floor_y + self.GROUND_Y)
        self.hole.sleeping, self.hole.zs, self.hole.label = False, [], ""
        self.hole.show()
        self.hole.raise_()
        self.hop_to(hx - self.W / 2, run=True, then="dive")
        self.raise_()

    def wake_up(self):
        if not self.resting:
            return
        self.resting = False
        self.hole.sleeping = False
        self.hole.zs = []
        self.work_seconds = 0
        self.mode, self.remaining, self.running = "Work", WORK_MIN * 60, False
        self.show()
        self.raise_()
        self.enter("emerge", 1.1)

    # ------------------------------------------------------------------ main loop
    def step(self):
        dt = min(self.elapsed.restart() / 1000.0, 0.05)
        self.time += dt
        self.state_t += dt
        P = self.pose
        tgt = dict(hop=0.0, sx=1.0, sy=1.0, lean=0.0, head=0.0, head_dy=0.0,
                   ear_l=0.0, ear_r=0.0, arm_l=0.0, arm_r=0.0, swing=0.0)
        speed = 10.0                              # how fast the pose follows its target
        breathe = math.sin(self.time * 2.2)
        tgt["sy"] = 1.0 + 0.008 * breathe
        tgt["ear_l"] = 1.5 * math.sin(self.time * 1.3)
        tgt["ear_r"] = -1.5 * math.sin(self.time * 1.3 + 0.7)

        # pointer: ears perk when it comes close, head turns a little toward it
        c = QCursor.pos()
        hc = self.mapToGlobal(self.head_point_local().toPoint())
        dx, dy = c.x() - hc.x(), c.y() - hc.y()
        near = math.hypot(dx, dy) < 230 and not self.dragging
        self.perk = approach(self.perk, 1.0 if near else 0.0, dt * 3)
        self.droop = approach(self.droop, 1.0 if (self.mode == "Break" or self.state == "announce") else 0.0, dt * 1.5)
        if abs(dx) < 420 and abs(dy) < 300:
            tgt["head"] = max(-5.0, min(5.0, dx / 60.0))

        s = self.state
        if self.dragging:
            hist_vx = 0.0
            if len(self.drag_hist) >= 2:
                (t0, x0), (t1, x1) = self.drag_hist[0], self.drag_hist[-1]
                hist_vx = (x1 - x0) / max(t1 - t0, 1e-3)
            tgt["swing"] = max(-18, min(18, -hist_vx * 0.03))
            tgt["ear_l"], tgt["ear_r"] = 6 + tgt["swing"] * 0.4, -6 + tgt["swing"] * 0.4
            tgt["arm_l"], tgt["arm_r"] = 14, -14
            tgt["sy"], tgt["sx"] = 1.04, 0.97
            speed = 14
        elif s == "fall":
            self.vy += 2400 * dt
            self.y += self.vy * dt
            self.x = max(self.min_x, min(self.max_x, self.x + self.vx * dt))
            self.vx *= 0.985
            tgt["ear_l"], tgt["ear_r"] = -8, 8
            tgt["arm_l"], tgt["arm_r"] = 30, -30
            if self.y >= self.floor_y:
                self.y, self.vy, self.vx = float(self.floor_y), 0.0, 0.0
                self.enter("land", 0.35)
        elif s == "land":
            k = 1 - self.state_t / self.state_len
            tgt["sy"], tgt["sx"] = 1 - 0.14 * k, 1 + 0.09 * k
            if self.state_t >= self.state_len:
                self.enter("idle", random.uniform(1.5, 3))
        elif s == "hop":
            self.update_hop(dt, tgt)
        elif s == "jump":
            t = self.state_t / self.state_len
            if t < 0.2:
                k = ease(t / 0.2)
                tgt["sy"], tgt["sx"] = 1 - 0.12 * k, 1 + 0.07 * k
            elif t < 0.85:
                a = (t - 0.2) / 0.65
                tgt["hop"] = 50 * math.sin(math.pi * a)
                tgt["sy"], tgt["sx"] = 1.07, 0.95
                tgt["arm_l"], tgt["arm_r"] = 38, -38
                tgt["ear_l"], tgt["ear_r"] = -10 + 18 * a, 10 - 18 * a
            else:
                k = 1 - (t - 0.85) / 0.15
                tgt["sy"], tgt["sx"] = 1 - 0.1 * k, 1 + 0.06 * k
            speed = 22
            if t >= 1:
                self.choose_next()
        elif s == "cheer":
            t = self.state_t
            hop = abs(math.sin(t * math.pi * 2.2)) * 40
            tgt["hop"] = hop
            tgt["arm_l"] = 40 + 22 * math.sin(t * 14)
            tgt["arm_r"] = -40 - 22 * math.sin(t * 14 + 1)
            tgt["ear_l"], tgt["ear_r"] = -6 + hop * 0.15, 6 - hop * 0.15
            speed = 20
            if t >= self.state_len:
                self.enter("idle", 2.0)
        elif s == "munch":
            t = self.state_t
            tgt["head_dy"] = 1.6 * abs(math.sin(t * 13))
            tgt["head"] = 2.5 * math.sin(t * 6)
            tgt["arm_l"], tgt["arm_r"] = -12, 12
            if random.random() < 0.25:
                m = self.mouth_local()
                self.crumbs.append([m.x() + random.uniform(-6, 6), m.y() + 4, random.uniform(-30, 30),
                                    random.uniform(-40, 10), 0.0])
            if t >= self.state_len:
                self.spawn_hearts(4)
                self.say("Yum! Thank you!", 2.2)
                self.enter("idle", 2.5)
        elif s == "announce":
            tgt["head"] = -3.0
            tgt["head_dy"] = 2.0
            if self.state_t >= self.state_len:
                self.go_to_hole()
        elif s == "dive":
            # hop up over the hole, then sink into it
            t = self.state_t / self.state_len
            if t < 0.45:
                a = t / 0.45
                tgt["hop"] = 33 * math.sin(math.pi * a)
                tgt["arm_l"], tgt["arm_r"] = 30, -30
                tgt["sy"] = 1.06
                self.dive = 0.0
            else:
                self.dive = ease((t - 0.45) / 0.55)
                tgt["ear_l"], tgt["ear_r"] = -14 * self.dive, 14 * self.dive
            speed = 24
            if t >= 1:
                self.dive = 1.0
                self.resting = True
                self.rest_left = REST_MIN * 60
                self.hole.sleeping = True
                self.hide()
                self.enter("napping")
        elif s == "emerge":
            t = self.state_t / self.state_len
            self.dive = 1 - ease(min(1.0, t / 0.6))
            if t > 0.6:
                tgt["arm_l"], tgt["arm_r"] = 50, -50
                tgt["sy"] = 1.06
            if t >= 1:
                self.dive = 0.0
                self.say("I feel great! Let's study!", 2.6)
                self.enter("idle", 3.0)
        elif s == "idle":
            if self.mode == "Break":
                self.stretch_clock += dt
                if self.stretch_clock > 14:
                    self.stretch_clock = 0.0
                    self.enter("stretch", 1.8)
            if self.state_t >= self.state_len:
                self.choose_next()
        elif s == "stretch":
            k = math.sin(math.pi * min(1.0, self.state_t / self.state_len))
            tgt["arm_l"], tgt["arm_r"] = 55 * k, -55 * k
            tgt["sy"], tgt["sx"] = 1 + 0.06 * k, 1 - 0.03 * k
            tgt["head"] = -4 * k
            if self.state_t >= self.state_len:
                self.enter("idle", 3)

        # ears: perk near the pointer (outward + up), droop on breaks (inward, hanging)
        tgt["ear_l"] += 4.5 * self.perk - 4.0 * self.droop
        tgt["ear_r"] += -4.5 * self.perk + 4.0 * self.droop
        if self.droop > 0:
            tgt["head_dy"] += 2.5 * self.droop

        # petting: hover over the head -> eyes close happily; stroking -> ears wiggle, hearts
        self.stroke = max(0.0, self.stroke - dt * 120)
        petting = self.over_head and not self.dragging and not self.carrying
        self.head_hover_t = self.head_hover_t + dt if petting else 0.0
        if petting and self.head_hover_t > 0.35:
            tgt["head"] = max(-7.0, min(7.0, (QCursor.pos().x() - hc.x()) / 9.0))
            tgt["head_dy"] += 2.0
        if self.stroke > 60:
            wig = math.sin(self.time * 20) * 5
            tgt["ear_l"] += wig
            tgt["ear_r"] += wig
            self.heart_clock += dt
            if self.heart_clock > 0.28:
                self.heart_clock = 0.0
                self.spawn_hearts(1)
        self.blush = approach(self.blush, 1.0 if (petting and self.head_hover_t > 0.35) or s in ("munch", "cheer") else 0.0, dt * 3)

        # eyes
        happy = (petting and self.head_hover_t > 0.35) or s in ("cheer", "munch")
        self.eyes = "happy" if happy else ("sleepy" if self.droop > 0.6 and self.mode == "Break" else "open")
        self.next_blink -= dt
        if self.next_blink <= 0:
            self.blink_t = 0.16
            self.next_blink = random.uniform(2.5, 6.0)
        self.blink_t = max(0.0, self.blink_t - dt)

        # move the window
        for k, v in tgt.items():
            P[k] += (v - P[k]) * min(1.0, dt * speed)
        if not self.dragging:
            self.move(int(round(self.x)), int(round(self.y)))
        # particles
        for h in self.hearts:
            h[1] -= dt * 30
            h[0] += math.sin(h[3] * 3 + h[4]) * dt * 10
            h[3] += dt
        self.hearts = [h for h in self.hearts if h[3] < 1.8]
        for c in self.crumbs:
            c[0] += c[2] * dt
            c[1] += c[3] * dt
            c[3] += 260 * dt
            c[4] += dt
        self.crumbs = [c for c in self.crumbs if c[4] < 0.7]
        if self.bubble_t > 0:
            self.bubble_t -= dt
            if self.bubble_t <= 0:
                self.bubble = ""
        if self.hole.isVisible():
            self.hole.advance(dt, self.resting or s in ("dive", "emerge") or self.after_hops == "dive")
            if not self.resting and s not in ("dive", "emerge") and self.after_hops != "dive" and self.hole.grow <= 0.01:
                self.hole.hide()
        self.update()

    def update_hop(self, dt, tgt):
        dist = self.target_x - self.x
        if abs(dist) < 2 and self.hop_phase == 0.0:
            nxt, self.after_hops = self.after_hops, None
            if nxt == "dive":
                self.enter("dive", 1.3)
            else:
                self.enter("idle", random.uniform(2.5, 6))
            return
        direction = 1.0 if dist > 0 else -1.0
        self.hop_dir = direction
        if self.hop_phase == 0.0:
            self.hop_len = min(abs(dist), self.hop_step) * direction
            self.hop_from = self.x
        self.hop_phase = min(1.0, self.hop_phase + dt / self.hop_time)
        t = self.hop_phase
        # side frames: crouch -> push-off -> mid-air -> landing
        self.side_frame = 0 if t < 0.20 else 1 if t < 0.38 else 2 if t < 0.74 else 3
        tgt["arm_l"], tgt["arm_r"] = -7, 7          # forearms tucked in toward the body
        if t < 0.22:                                   # crouch: gather the weight
            k = ease(t / 0.22)
            tgt["sy"], tgt["sx"] = 1 - 0.10 * k, 1 + 0.06 * k
            tgt["head_dy"] = 3 * k
            tgt["ear_l"], tgt["ear_r"] = 3 * k, -3 * k
        elif t < 0.80:                                 # push off and fly in an arc
            a = (t - 0.22) / 0.58
            tgt["hop"] = self.hop_height * math.sin(math.pi * a)
            stretch = math.sin(math.pi * min(1.0, a * 1.6))      # stretched on the way up
            tgt["sy"], tgt["sx"] = 1 + 0.06 * stretch, 1 - 0.035 * stretch
            self.x = self.hop_from + self.hop_len * ease(a)
            # ears lag: pressed down while rising, flop up as it falls
            lag = math.cos(math.pi * a)
            tgt["ear_l"], tgt["ear_r"] = -6 * lag - direction * 2, 6 * lag - direction * 2
        else:                                          # land and absorb
            self.x = self.hop_from + self.hop_len
            k = math.sin(math.pi * (t - 0.80) / 0.20)
            tgt["sy"], tgt["sx"] = 1 - 0.08 * k, 1 + 0.05 * k
            tgt["ear_l"], tgt["ear_r"] = 5 * k, -5 * k
        if self.hop_phase >= 1.0:
            self.hop_phase = 0.0

    def spawn_hearts(self, n):
        hc = self.head_point_local()
        for _ in range(n):
            self.hearts.append([hc.x() + random.uniform(-30, 30), hc.y() - 22 + random.uniform(-6, 6),
                                random.uniform(4.5, 7.5), 0.0, random.uniform(0, 6)])

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        pos = e.position()
        if e.button() != Qt.MouseButton.LeftButton or self.state in ("dive", "napping"):
            return
        if self.carrots > 0 and self.carrot_icon_rect().contains(pos):
            self.carrying, self.carry_pos = True, pos
            return
        if self.badge_rect().contains(pos):
            return
        self.pressed, self.press_pos = True, e.globalPosition()
        self.drag_offset = e.globalPosition() - QPointF(self.x, self.y)
        self.drag_hist = []

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.carrying:
            self.carry_pos = pos
            return
        if self.pressed and not self.dragging and \
                (e.globalPosition() - self.press_pos).manhattanLength() > 6:
            self.dragging = True
            self.click_timer.stop()
            self.enter("drag")
        if self.dragging:
            p = e.globalPosition() - self.drag_offset
            self.x, self.y = p.x(), min(p.y(), self.floor_y)
            self.drag_hist = (self.drag_hist + [(self.time, self.x)])[-6:]
            self.move(int(self.x), int(self.y))
            return
        over = self.in_head(pos)
        if over and self.last_mx is not None:
            self.stroke = min(400.0, self.stroke + abs(pos.x() - self.last_mx) * 1.6)
        self.over_head = over
        self.last_mx = pos.x() if over else None

    def leaveEvent(self, e):
        self.over_head = False
        self.last_mx = None

    def mouseReleaseEvent(self, e):
        if self.carrying:
            self.carrying = False
            m = self.mouth_local()
            if (self.carry_pos - m).manhattanLength() < 70 and self.state not in ("drag", "fall"):
                self.carrots -= 1
                self.settings.setValue("carrots", self.carrots)
                self.enter("munch", 2.4)
            return
        if not self.pressed:
            return
        self.pressed = False
        if self.dragging:
            self.dragging = False
            vx = 0.0
            if len(self.drag_hist) >= 2:
                (t0, x0), (t1, x1) = self.drag_hist[0], self.drag_hist[-1]
                vx = (x1 - x0) / max(t1 - t0, 1e-3)
            self.vx, self.vy = max(-900, min(900, vx)), 0.0
            if self.y < self.floor_y - 2:
                self.enter("fall")
            else:
                self.enter("land", 0.3)
            return
        # a click: wait to see whether it becomes a double-click
        self.click_timer.start(QApplication.doubleClickInterval())

    def single_click(self):
        if self.state in ("idle", "hop", "land"):
            self.jump()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.badge_rect().contains(e.position()):
            self.click_timer.stop()
            self.start_pause()

    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.addAction("Pause timer" if self.running else "Start timer", self.start_pause)
        m.addAction("Reset timer", self.reset_timer)
        m.addAction("Skip to " + ("break" if self.mode == "Work" else "work"), self.skip)
        a = m.addAction("Hop around", lambda: setattr(self, "wander", not self.wander))
        a.setCheckable(True)
        a.setChecked(self.wander)
        m.addSeparator()
        info = m.addAction(f"Sessions today: {self.sessions}   Carrots: {self.carrots}")
        info.setEnabled(False)
        study = m.addAction(f"Studied {self.work_seconds // 60} min (rest at 120)")
        study.setEnabled(False)
        m.addAction("Take the 2-hour rest now", self.start_rest)
        m.addSeparator()
        m.addAction("Exit", QApplication.quit)
        m.exec(e.globalPos())

    # ------------------------------------------------------------------ drawing
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        P = self.pose
        feet = self.feet_center()
        sink = self.dive * (self.ground_sprite * self.S + 10)       # into the hole

        # contact shadow
        if not self.dragging and self.dive < 0.95:
            w = 80 * (1 - min(1.0, P["hop"] / 90.0) * 0.5)
            g = QRadialGradient(feet, w / 2)
            g.setColorAt(0, QColor(0, 0, 0, 60))
            g.setColorAt(1, QColor(0, 0, 0, 0))
            p.save()
            p.translate(feet)
            p.scale(1, 0.16)
            p.translate(-feet)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(feet, w / 2, w / 2)
            p.restore()

        # rabbit hole drawn by the bunny window while diving / emerging (for a clean overlap)
        diving = self.state in ("dive", "emerge")
        if diving:
            self.hole.draw_hole(p, feet.x(), feet.y(), "back")

        if self.side_frame is not None and self.side and not self.dragging:
            pm, off = self.side[self.side_frame]["right" if self.hop_dir > 0 else "left"]
            # mid-air frame already shows the bunny up in the air; add a gentle arc on top
            lift = 0.0
            if self.side_frame == 2:
                a = max(0.0, min(1.0, (self.hop_phase - 0.38) / 0.36))
                lift = 6 * math.sin(math.pi * a)
            p.drawPixmap(feet + off + QPointF(0, -lift), pm)
            self.draw_overlays(p)
            p.end()
            return

        p.save()
        if diving and self.dive > 0:
            p.setClipRect(QRectF(0, 0, self.W, feet.y() + 2))
        p.translate(feet.x(), feet.y() - P["hop"] + sink)
        if self.dragging:
            p.translate(0, -self.ground_sprite * self.S)          # hang from the scruff
            p.rotate(P["swing"])
            p.translate(0, self.ground_sprite * self.S)
        p.rotate(P["lean"])
        p.scale(P["sx"], P["sy"])
        p.translate(-self.sprite_w * self.S / 2, -self.ground_sprite * self.S)
        self.draw_puppet(p)
        p.restore()
        if diving:
            self.hole.draw_hole(p, feet.x(), feet.y(), "front")
        self.draw_overlays(p)
        p.end()

    def draw_overlays(self, p):
        # hearts and crumbs
        for x, y, s, age, _ in self.hearts:
            a = max(0.0, 1 - age / 1.8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(240, 98, 138, int(235 * a)))
            p.drawPath(heart_path(x, y, s))
        for x, y, *_ in self.crumbs:
            p.setBrush(QColor("#e8822a"))
            p.drawEllipse(QPointF(x, y), 1.8, 1.8)

        if self.bubble:
            self.draw_bubble(p)
        if self.dive < 0.5 and not self.dragging:
            self.draw_badge(p)
        if self.carrying:
            draw_carrot(p, self.carry_pos.x(), self.carry_pos.y(), 22, -35)

    def draw_part(self, p, name, angle):
        pm, off, pivot = self.parts[name]
        p.save()
        p.translate(pivot)
        p.rotate(angle)
        p.translate(-pivot)
        p.drawPixmap(off, pm)
        p.restore()

    def draw_puppet(self, p):
        P = self.pose
        self.draw_part(p, "arm_l", P["arm_l"])      # arms tuck under the sleeve cuffs
        self.draw_part(p, "arm_r", P["arm_r"])
        self.draw_part(p, "body", 0)
        _, _, hpiv = self.parts["head"]
        p.save()
        p.translate(hpiv)
        p.rotate(P["head"])
        p.translate(0, P["head_dy"])
        p.translate(-hpiv)
        self.draw_part(p, "ear_l", P["ear_l"])
        self.draw_part(p, "ear_r", P["ear_r"])
        self.draw_part(p, "head", 0)
        self.draw_face(p)
        p.restore()

    def draw_face(self, p):
        rx, ry = 40 * self.S, 38 * self.S
        # blush
        if self.blush > 0.01:
            for c in (QPointF(205, 205) * self.S, QPointF(392, 205) * self.S):
                g = QRadialGradient(c, 30 * self.S)
                g.setColorAt(0, QColor(244, 140, 160, int(150 * self.blush)))
                g.setColorAt(1, QColor(244, 140, 160, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(g)
                p.drawEllipse(c, 34 * self.S, 22 * self.S)
        closed = 0.0
        if self.blink_t > 0:
            closed = math.sin(math.pi * (1 - self.blink_t / 0.16))
        if self.eyes in ("happy", "sleepy"):
            closed = 1.0
        if closed <= 0.02:
            return
        lash = QColor(70, 52, 50)
        for c in self.eye_c:
            # eyelid: fur coming down from the top of the eye
            p.save()
            top = c.y() - ry
            p.setClipRect(QRectF(c.x() - rx - 2, top - 2, 2 * rx + 4, 2 * ry * closed + 2))
            g = QRadialGradient(c, rx * 1.05)
            g.setColorAt(0.0, self.fur)
            g.setColorAt(0.86, self.fur)
            g.setColorAt(1.0, QColor(self.fur.red(), self.fur.green(), self.fur.blue(), 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(c, rx * 1.05, ry * 1.05)
            p.restore()
            pen = QPen(lash, 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.eyes == "happy":
                # ^ ^  smiling closed eyes
                path = QPainterPath(QPointF(c.x() - rx * 0.7, c.y() + ry * 0.15))
                path.quadTo(QPointF(c.x(), c.y() - ry * 0.75), QPointF(c.x() + rx * 0.7, c.y() + ry * 0.15))
                p.drawPath(path)
            elif closed > 0.85:
                # closed / sleepy: a soft downward curve
                path = QPainterPath(QPointF(c.x() - rx * 0.7, c.y()))
                path.quadTo(QPointF(c.x(), c.y() + ry * 0.45), QPointF(c.x() + rx * 0.7, c.y()))
                p.drawPath(path)
            else:
                edge = top + 2 * ry * closed
                p.drawLine(QPointF(c.x() - rx * 0.75, edge), QPointF(c.x() + rx * 0.75, edge))
        if self.state == "munch":
            m = self.mouth
            draw_carrot(p, m.x() + 3, m.y() + 4, 16 * (1 - 0.6 * min(1.0, self.state_t / self.state_len)), -60)

    def draw_bubble(self, p):
        f = QFont("Segoe UI", 1)
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(self.bubble) + 22
        if self.side_frame is not None and self.side:
            head_top = self.GROUND_Y + self.side[self.side_frame]["right"][1].y()
        else:
            head_top = self.GROUND_Y - self.ground_sprite * self.S - self.pose["hop"]
        top = max(2.0, head_top - 36)
        r = QRectF((self.W - tw) / 2, top, tw, 28)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)
        tail = QPainterPath()
        tail.moveTo(r.center().x() - 8, r.bottom() - 1)
        tail.lineTo(r.center().x() + 2, r.bottom() + 8)
        tail.lineTo(r.center().x() + 10, r.bottom() - 1)
        path = path.united(tail)
        a = min(1.0, self.bubble_t / 0.25)
        p.setPen(QPen(QColor(120, 100, 110, int(160 * a)), 1.4))
        p.setBrush(QColor(255, 252, 248, int(245 * a)))
        p.drawPath(path)
        p.setPen(QColor(70, 55, 60, int(255 * a)))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.bubble)

    def draw_badge(self, p):
        b = self.badge_rect()
        path = QPainterPath()
        path.addRoundedRect(b, 11, 11)
        g = QLinearGradient(b.topLeft(), b.bottomLeft())
        g.setColorAt(0, QColor(255, 255, 255, 235))
        g.setColorAt(1, QColor(246, 240, 248, 235))
        p.setPen(QPen(QColor(150, 140, 170, 120), 1))
        p.setBrush(g)
        p.drawPath(path)
        m, s = divmod(max(0, self.remaining), 60)
        f = QFont("Segoe UI", 1)
        f.setPixelSize(14)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("#4a3f63") if self.mode == "Work" else QColor("#2f7d6a"))
        p.drawText(QRectF(b.left() + 10, b.top() + 3, 100, 19), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"{'Study' if self.mode == 'Work' else 'Break'} {m:02d}:{s:02d}")
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor("#7a6f86"))
        status = ("double-click me to start" if not self.running and self.mode == "Work" and self.remaining == WORK_MIN * 60
                  else "paused" if not self.running else f"{self.sessions} session{'s' if self.sessions != 1 else ''} today")
        p.drawText(QRectF(b.left() + 10, b.top() + 21, 106, 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, status)
        # carrot stash: drag a carrot to the bunny's mouth to feed it
        cr = self.carrot_icon_rect()
        if self.carrots > (1 if self.carrying else 0):        # the one being carried is in hand
            draw_carrot(p, cr.center().x() - 2, cr.center().y() - 2, 19, 20)
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("#b0581a") if self.carrots else QColor("#aaa"))
        p.drawText(QRectF(cr.right() - 16, cr.bottom() - 14, 16, 14), Qt.AlignmentFlag.AlignCenter,
                   f"{self.carrots}")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Study Bunny")
    bunny = StudyBunny()
    bunny.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
