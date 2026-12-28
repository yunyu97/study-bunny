/* Study Bunny - an interactive desktop pet with a 25 / 5 Pomodoro timer and music from any website.
 *
 * The bunny is a cut-out puppet: ears, head, forearms and body are separate layers moved every
 * frame, and the eyes are drawn over the face. A C version of the original Python program.
 *   * Hops along the taskbar on its own; click it to make it jump, double-click for the timer.
 *   * Stroke its head: ears wiggle and hearts float up. Drag it to pick it up or throw it.
 *   * Every finished session earns a carrot; drag it from the badge to its mouth.
 *   * After 2 hours of study it runs to a rabbit hole and naps for 15 minutes. */
#include "pk.h"
#include "assets.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define TITLE "Study Bunny"
#define ASSETS(X) \
    X(player_js, "player.js", "src/petkit/player.js") X(youtube, "youtube.html", "src/petkit/youtube.html") \
    X(arm_l, "arm_l", "sprites/arm_l.png") X(arm_r, "arm_r", "sprites/arm_r.png") X(body, "body", "sprites/body.png") \
    X(ear_l, "ear_l", "sprites/ear_l.png") X(ear_r, "ear_r", "sprites/ear_r.png") X(head, "head", "sprites/head.png") \
    X(side1, "side_1", "sprites/side_1.png") X(side2, "side_2", "sprites/side_2.png") \
    X(side3, "side_3", "sprites/side_3.png") X(side4, "side_4", "sprites/side_4.png")
ASSETS(ASSET_DATA)
const PkAsset pk_assets[] = {ASSETS(ASSET_ROW) {0, 0, 0}};

enum { ARM_L, ARM_R, BODY_, EAR_L, EAR_R, HEAD, PARTS };
/* from sprites/rig.json and side.json (made by the prepare_*.py scripts) */
static struct { const char *name; Pt off, pivot; Img *im; double w, h; } part[PARTS] = {
    {"arm_l", {60, 704}, {96, 712}, NULL, 0, 0},
    {"arm_r", {448, 704}, {504, 712}, NULL, 0, 0},
    {"body", {32, 19}, {0, 0}, NULL, 0, 0},
    {"ear_l", {3, 27}, {150, 70}, NULL, 0, 0},
    {"ear_r", {424, 27}, {450, 70}, NULL, 0, 0},
    {"head", {120, 3}, {295, 292}, NULL, 0, 0},
};
static const double rig_ground = 1191, rig_w = 600;
static const Pt rig_eye[2] = {{232, 147}, {362, 147}}, rig_mouth = {296, 236};
static const double side_scale = 0.43;
static struct { const char *name; Pt anchor; Img *im; double w, h, ax, ay; } side[4] = {
    {"side_1", {180.8, 423}, NULL, 0, 0, 0, 0},
    {"side_2", {229.7, 449}, NULL, 0, 0, 0, 0},
    {"side_3", {271.9, 479}, NULL, 0, 0, 0, 0},
    {"side_4", {189.7, 420}, NULL, 0, 0, 0, 0},
};

#define W 240
#define H 384
#define GROUND_Y 286.0          /* the paws; the badge sits underneath, so she stands on it */
#define SC 0.16                 /* sprite pixels to screen pixels */
#define WORK_MIN 25
#define BREAK_MIN 5
#define REST_AFTER (2 * 60 * 60)
#define REST_MIN 15
#define BADGE_W 150.0

typedef enum { IDLE, HOP, JUMP, CHEER, MUNCH, ANNOUNCE, DIVE, NAPPING, EMERGE, STRETCH, DRAG, FALL, LAND } State;
enum { P_HOP, P_SX, P_SY, P_LEAN, P_HEAD, P_HEADY, P_EARL, P_EARR, P_ARML, P_ARMR, P_SWING, P_N };
enum { EYES_OPEN, EYES_HAPPY, EYES_SLEEPY };
typedef struct { double x, y, s, age, k; } Heart;
typedef struct { double x, y, vx, vy, age; } Crumb;
static struct {
    State state;
    double t, len, x, y, vx, vy, min_x, max_x, floor_y, time;
    double target_x, hop_phase, hop_len, hop_from, hop_time, hop_height, hop_step, hop_dir;
    int side;                   /* side-view picture while hopping, else -1 */
    bool wander, then_dive;
    double pose[P_N], blink, next_blink, blush, perk, droop;
    int eyes;
    bool over_head;
    double hover_t, stroke, last_mx, heart_clock;
    Heart hearts[40];
    Crumb crumbs[60];
    int nhearts, ncrumbs;
    bool pressed, dragging, carrying;
    Pt press, carry;
    double drag_dx, drag_dy, click_at, hist[6][2];
    int nhist;
    bool work, running, resting, controls;
    int remaining, work_seconds, sessions, carrots, hover;
    double second, rest_left, stretch_clock, dive, bubble_t;
    char bubble[80], day[16];
} b;
static struct { double x, ground, grow, clock; bool sleeping; char label[40]; Pt z[12]; double age[12]; int n; } hole;
static PkWin *win, *hole_win;
static unsigned fur = RGB(250, 246, 244);

static double ease(double t) { t = pk_clamp(t, 0, 1); return t * t * (3 - 2 * t); }
static void ell(Cv *c, double x, double y, double rx, double ry) { plutovg_canvas_ellipse(c, (float)x, (float)y, (float)rx, (float)ry); plutovg_canvas_fill(c); }

/* ------------------------------------------------------------------ pictures */
static Img *fitted(const char *name, double k, double *w, double *h) {
    Img *im = pk_image(name);
    if (!im) return NULL;
    *w = plutovg_surface_get_width(im) * k;
    *h = plutovg_surface_get_height(im) * k;
    Img *out = pk_image_resized(im, (int)lround(*w * pk_scale()), (int)lround(*h * pk_scale()));
    plutovg_surface_destroy(im);
    return out;
}
static bool load_parts(void) {
    for (int i = 0; i < PARTS; i++) if (!(part[i].im = fitted(part[i].name, SC, &part[i].w, &part[i].h))) return false;
    double k = side_scale * SC / 0.22;
    for (int i = 0; i < 4; i++) {
        if (!(side[i].im = fitted(side[i].name, k, &side[i].w, &side[i].h))) return false;
        side[i].ax = side[i].anchor.x * k;
        side[i].ay = side[i].anchor.y * k;
    }
    /* eyelid colour: the average fur in a ring around each eye */
    Img *im = pk_image("head");
    int iw = plutovg_surface_get_width(im), ih = plutovg_surface_get_height(im), st = plutovg_surface_get_stride(im), n = 0;
    long sum[3] = {0};
    const unsigned char *d = plutovg_surface_get_data(im);
    for (int e = 0; e < 2; e++) for (int a = 0; a < 360; a += 20) {
        int x = (int)(rig_eye[e].x - part[HEAD].off.x + 48 * cos(a * M_PI / 180)), y = (int)(rig_eye[e].y - part[HEAD].off.y + 46 * sin(a * M_PI / 180));
        if (x < 0 || y < 0 || x >= iw || y >= ih) continue;
        const unsigned char *p = d + y * st + x * 4;        /* blue, green, red, alpha */
        int hi = (int)fmax(p[0], fmax(p[1], p[2])), lo = (int)fmin(p[0], fmin(p[1], p[2]));
        if (p[3] < 250 || (hi + lo) / 2 <= 170) continue;
        for (int c = 0; c < 3; c++) sum[c] += p[c];
        n++;
    }
    if (n) fur = RGB(sum[2] / n, sum[1] / n, sum[0] / n);
    plutovg_surface_destroy(im);
    return true;
}
static void heart(Cv *c, double x, double y, double s) {
    float X = (float)x, Y = (float)y, k = (float)s;
    plutovg_canvas_move_to(c, X, Y + k * 0.35f);
    plutovg_canvas_cubic_to(c, X - k * 1.1f, Y - k * 0.35f, X - k * 0.45f, Y - k * 1.05f, X, Y - k * 0.45f);
    plutovg_canvas_cubic_to(c, X + k * 0.45f, Y - k * 1.05f, X + k * 1.1f, Y - k * 0.35f, X, Y + k * 0.35f);
    plutovg_canvas_fill(c);
}
static void carrot(Cv *c, double x, double y, double size, double angle) {
    float s = (float)size;
    plutovg_canvas_save(c);
    plutovg_canvas_translate(c, (float)x, (float)y);
    plutovg_canvas_rotate(c, (float)(angle * M_PI / 180));
    pk_color(c, RGB(95, 174, 74));
    for (int a = -28; a <= 28; a += 28) {
        plutovg_canvas_save(c);
        plutovg_canvas_rotate(c, (float)(a * M_PI / 180));
        ell(c, 0, -s * 0.70, s * 0.12, s * 0.25);
        plutovg_canvas_restore(c);
    }
    pk_linear(c, -s * 0.3, 0, s * 0.3, 0, (PkStop[]){{0, RGB(240, 138, 36)}, {1, RGB(217, 102, 26)}}, 2);
    plutovg_canvas_move_to(c, -s * 0.26f, -s * 0.5f);
    plutovg_canvas_quad_to(c, 0, -s * 0.62f, s * 0.26f, -s * 0.5f);
    plutovg_canvas_quad_to(c, s * 0.18f, s * 0.2f, 0, s * 0.62f);
    plutovg_canvas_quad_to(c, -s * 0.18f, s * 0.2f, -s * 0.26f, -s * 0.5f);
    plutovg_canvas_close_path(c);
    plutovg_canvas_fill_preserve(c);
    pk_color(c, RGB(168, 76, 16));
    plutovg_canvas_set_line_width(c, fmaxf(1, s * 0.05f));
    plutovg_canvas_stroke(c);
    pk_color(c, RGBA(150, 70, 20, 150));
    plutovg_canvas_set_line_width(c, fmaxf(1, s * 0.04f));
    for (int i = -1; i <= 1; i++) {
        plutovg_canvas_move_to(c, -s * 0.15f, s * 0.25f * (float)i);
        plutovg_canvas_line_to(c, -s * 0.02f, s * (0.25f * (float)i + 0.04f));
    }
    plutovg_canvas_stroke(c);
    plutovg_canvas_restore(c);
}

/* ------------------------------------------------------------------ the rabbit hole */
#define HW 170
#define HH 150
#define HG 118.0
static void draw_hole(Cv *c, double cx, double gy, bool front) {
    double g = ease(hole.grow), rx = 45 * g, ry = 12 * g;
    if (g <= 0.01) return;
    if (!front) {
        pk_radial(c, cx, gy - 4, rx + 30, (PkStop[]){{0, RGB(168, 116, 73)}, {1, RGB(111, 74, 44)}}, 2);
        ell(c, cx, gy + 2, rx + 20 * g, ry + 7 * g);
        pk_radial(c, cx, gy + 3, rx, (PkStop[]){{0, RGB(27, 18, 12)}, {1, RGB(61, 40, 26)}}, 2);
        ell(c, cx, gy, rx, ry);
        return;
    }
    pk_color(c, RGB(140, 93, 55));      /* the near lip, in front of the bunny */
    plutovg_canvas_move_to(c, (float)(cx - rx - 6), (float)gy);
    plutovg_canvas_cubic_to(c, (float)(cx - rx), (float)(gy + ry + 6), (float)(cx + rx), (float)(gy + ry + 6), (float)(cx + rx + 6), (float)gy);
    plutovg_canvas_cubic_to(c, (float)(cx + rx * 0.7), (float)(gy + ry * 0.7), (float)(cx - rx * 0.7), (float)(gy + ry * 0.7), (float)(cx - rx - 6), (float)gy);
    plutovg_canvas_fill(c);
    pk_color(c, RGB(122, 79, 46));
    for (int i = 0; i < 5; i++) ell(c, cx - rx * 0.8 + i * rx * 0.4, gy + ry * 0.75, 3.5 * g, 2.5 * g);
}
static void hole_paint(Cv *c) {
    draw_hole(c, HW / 2.0, HG, false);
    draw_hole(c, HW / 2.0, HG, true);
    for (int i = 0; i < hole.n; i++) {
        double a = fmax(0, 1 - hole.age[i] / 3.2);
        pk_color(c, RGBA(90, 110, 170, (int)(230 * a)));
        pk_text(c, hole.age[i] < 1.4 ? "z" : "Z", true, 11 + hole.age[i] * 5, hole.z[i].x, hole.z[i].y);
    }
    if (hole.sleeping && hole.label[0]) {
        pk_color(c, RGBA(255, 255, 255, 215));
        plutovg_canvas_round_rect(c, HW / 2.0f - 52, 4, 104, 17, 8.5f, 8.5f);
        plutovg_canvas_fill(c);
        pk_color(c, RGB(91, 74, 58));
        pk_text_box(c, hole.label, true, 10, (Rect){HW / 2.0 - 52, 4, 104, 17}, PK_CENTER);
    }
}
static void hole_step(double dt, bool open) {
    hole.grow = pk_approach(hole.grow, open ? 1 : 0, dt * 2.5);
    if (hole.sleeping && (hole.clock += dt) > 0.9 && hole.n < 12) {
        hole.clock = 0;
        hole.z[hole.n] = (Pt){HW / 2.0 + pk_uni(-6, 6), HG - 8};
        hole.age[hole.n++] = 0;
    }
    int n = 0;
    for (int i = 0; i < hole.n; i++) {
        double a = hole.age[i] + dt;
        Pt z = {hole.z[i].x + sin(a * 2.2) * dt * 14, hole.z[i].y - dt * 22};
        if (a < 3.2) { hole.z[n] = z; hole.age[n++] = a; }
    }
    hole.n = n;
    pk_win_redraw(hole_win);
}

/* ------------------------------------------------------------------ geometry */
static bool music_row(void) { return b.controls && music.enabled && music_has_source(); }
static double badge_h(void) { return music_row() ? 84 : 40; }
static Rect badge(void) { return (Rect){(W - BADGE_W) / 2, GROUND_Y + 6, BADGE_W, badge_h()}; }
static Rect carrot_rect(void) { Rect r = badge(); return (Rect){r.x + r.w - 34, r.y + 4, 30, 32}; }
static Rect button_rect(int i) { return (Rect){(W - BADGE_W) / 2 + 6 + i * 23.2, GROUND_Y + 6 + 42, 22, 20}; }
static int button_at(double x, double y) {
    for (int i = 0; music_row() && i < B_COUNT; i++) if (pk_in(button_rect(i), x, y)) return i;
    return B_NONE;
}
static Pt head_point(void) { return (Pt){W / 2.0, GROUND_Y - (rig_ground - 150) * SC - b.pose[P_HOP]}; }
static bool in_head(double x, double y) { Pt h = head_point(); return fabs(x - h.x) < 30 && y - h.y > -30 && y - h.y < 22; }
static Pt mouth_point(void) {
    return (Pt){W / 2.0 + (rig_mouth.x - rig_w / 2) * SC, GROUND_Y - (rig_ground - rig_mouth.y) * SC - b.pose[P_HOP]};
}
static double floor_now(void) { Rect a = pk_workarea(); return a.y + a.h - (GROUND_Y + 6 + badge_h() + 4); }

/* ------------------------------------------------------------------ behaviour */
static void enter(State s, double len) {
    b.state = s; b.t = 0; b.len = len;
    if (s != HOP) b.side = -1;
}
static void say(const char *s, double secs) { snprintf(b.bubble, sizeof b.bubble, "%s", s); b.bubble_t = secs; }
static void hop_to(double x, bool run, bool dive) {
    b.target_x = pk_clamp(x, b.min_x, b.max_x);
    b.hop_time = run ? 0.40 : 0.48;
    b.hop_height = run ? 19 : 12;
    b.hop_step = run ? 66 : 34;
    b.hop_phase = 0;
    b.then_dive = dive;
    enter(HOP, 0);
}
static void jump(void) { enter(JUMP, 0.75); }
static void choose_next(void) {
    if (!b.work) { enter(IDLE, pk_uni(4, 8)); return; }
    double r = pk_uni(0, 1);
    if (b.wander && r < 0.5) {
        double dist = pk_rand(4) ? pk_uni(80, 200) : pk_uni(260, 480), d = pk_rand(2) ? 1 : -1;
        if (b.x + d * dist <= b.min_x || b.x + d * dist >= b.max_x) d = -d;
        hop_to(b.x + d * dist, false, false);
    } else if (r < 0.62) jump();
    else enter(IDLE, pk_uni(3, 7));
}
static void add_hearts(int n) {
    Pt h = head_point();
    while (n-- && b.nhearts < 40)
        b.hearts[b.nhearts++] = (Heart){h.x + pk_uni(-30, 30), h.y - 22 + pk_uni(-6, 6), pk_uni(4.5, 7.5), 0, pk_uni(0, 6)};
}

/* ------------------------------------------------------------------ timer, sessions and the nap */
static void today(char *out, size_t n) { time_t t = time(NULL); strftime(out, n, "%Y-%m-%d", localtime(&t)); }
static void new_day(void) {
    char d[16];
    today(d, sizeof d);
    if (!strcmp(d, b.day)) return;
    snprintf(b.day, sizeof b.day, "%s", d);
    b.sessions = 0;
    pk_set_str("day", d);
    pk_set_int("sessions", 0);
}
static void set_running(bool on) { b.running = on; b.second = 0; }
static void start_rest(void) {
    if (b.resting || b.state == DIVE || b.state == EMERGE || b.then_dive) return;
    set_running(false);
    music_pause();
    say("I need some rest now!", 2.6);
    enter(ANNOUNCE, 2.4);
}
static void go_to_hole(void) {
    Rect a = pk_workarea();
    double cx = b.x + W / 2.0, hx = pk_clamp(cx > a.x + a.w / 2 ? cx - 280 : cx + 280, a.x + 100, a.x + a.w - 100);
    hole.x = hx;
    hole.sleeping = false;
    hole.n = 0;
    hole.label[0] = 0;
    hole.grow = 0;
    pk_win_move(hole_win, hx - HW / 2.0, b.floor_y + GROUND_Y - HG);
    pk_win_show(hole_win, true);
    pk_win_raise(win);
    hop_to(hx - W / 2.0, true, true);
}
static void wake_up(void) {
    if (!b.resting) return;
    b.resting = false;
    hole.sleeping = false;
    hole.n = 0;
    b.work_seconds = 0;
    b.work = true;
    b.remaining = WORK_MIN * 60;
    set_running(false);
    pk_win_show(win, true);
    pk_win_raise(win);
    enter(EMERGE, 1.1);
    music_play();
}
static void tick(void) {
    if (b.resting) {
        b.rest_left -= 1;
        int s = (int)fmax(0, b.rest_left);
        snprintf(hole.label, sizeof hole.label, "Napping  %02d:%02d", s / 60, s % 60);
        if (b.rest_left <= 0) wake_up();
        return;
    }
    if (!b.running) return;
    if (b.work) b.work_seconds++;
    if (--b.remaining <= 0) {
        if (b.work) {
            new_day();
            pk_set_int("sessions", ++b.sessions);
            pk_set_int("carrots", ++b.carrots);
            b.work = false;
            b.remaining = BREAK_MIN * 60;
            music_pause();
            say("Session done! Have a carrot!", 4);
            enter(CHEER, 3);
        } else {
            b.work = true;
            b.remaining = WORK_MIN * 60;
            music_play();
            say("Break's over, back to work!", 3);
            jump();
        }
    }
    if (b.work && b.work_seconds >= REST_AFTER && b.state != ANNOUNCE) start_rest();
}
static void start_pause(void) {
    if (b.resting) return;
    set_running(!b.running);
    say(b.running ? "Let's study!" : "Paused", 1.6);
}

/* ------------------------------------------------------------------ one step, about 60 times a second */
static void update_hop(double dt, double *g) {
    double dist = b.target_x - b.x;
    if (fabs(dist) < 2 && b.hop_phase == 0) {
        bool dive = b.then_dive;
        b.then_dive = false;
        if (dive) enter(DIVE, 1.3); else enter(IDLE, pk_uni(2.5, 6));
        return;
    }
    if (b.hop_phase == 0) {
        b.hop_dir = dist > 0 ? 1 : -1;
        b.hop_len = fmin(fabs(dist), b.hop_step) * b.hop_dir;
        b.hop_from = b.x;
    }
    double t = b.hop_phase = fmin(1, b.hop_phase + dt / b.hop_time), d = b.hop_dir;
    b.side = t < 0.20 ? 0 : t < 0.38 ? 1 : t < 0.74 ? 2 : 3;      /* crouch, push off, mid-air, landing */
    g[P_ARML] = -7; g[P_ARMR] = 7;
    if (t < 0.22) {
        double k = ease(t / 0.22);
        g[P_SY] = 1 - 0.10 * k; g[P_SX] = 1 + 0.06 * k; g[P_HEADY] = 3 * k; g[P_EARL] = 3 * k; g[P_EARR] = -3 * k;
    } else if (t < 0.80) {
        double a = (t - 0.22) / 0.58, st = sin(M_PI * fmin(1, a * 1.6)), lag = cos(M_PI * a);
        g[P_HOP] = b.hop_height * sin(M_PI * a);
        g[P_SY] = 1 + 0.06 * st; g[P_SX] = 1 - 0.035 * st;
        b.x = b.hop_from + b.hop_len * ease(a);
        g[P_EARL] = -6 * lag - d * 2; g[P_EARR] = 6 * lag - d * 2;
    } else {
        double k = sin(M_PI * (t - 0.80) / 0.20);
        b.x = b.hop_from + b.hop_len;
        g[P_SY] = 1 - 0.08 * k; g[P_SX] = 1 + 0.05 * k; g[P_EARL] = 5 * k; g[P_EARR] = -5 * k;
    }
    if (t >= 1) b.hop_phase = 0;
}
static void step(double real) {
    double dt = fmin(real, 0.05), speed = 10;
    b.time += dt;
    b.t += dt;
    music_step();
    if ((b.running || b.resting) && (b.second += fmin(real, 1)) >= 1) { b.second -= 1; tick(); }
    if (b.click_at > 0 && pk_now() > b.click_at) {          /* it wasn't a double-click */
        b.click_at = 0;
        if (!b.then_dive && (b.state == IDLE || b.state == HOP || b.state == LAND)) jump();
    }
    /* the taskbar, the screen or the badge's height may have changed: glide to the new floor */
    static double geo;
    if ((geo += dt) > 0.5) { geo = 0; Rect a = pk_workarea(); b.min_x = a.x - 45; b.max_x = a.x + a.w - W + 45; }
    double fl = floor_now();
    if (fl != b.floor_y) {
        bool on = b.y >= b.floor_y - 0.5;
        b.floor_y = pk_approach(b.floor_y, fl, dt * 260);
        if (on && !b.dragging && b.state != FALL) b.y = b.floor_y;
        if (pk_win_visible(hole_win)) pk_win_move(hole_win, hole.x - HW / 2.0, b.floor_y + GROUND_Y - HG);
    }

    double g[P_N] = {[P_SX] = 1, [P_SY] = 1 + 0.008 * sin(b.time * 2.2), [P_EARL] = 1.5 * sin(b.time * 1.3), [P_EARR] = -1.5 * sin(b.time * 1.3 + 0.7)};
    Pt c = pk_cursor(), hp = head_point();
    double dx = c.x - (b.x + hp.x), dy = c.y - (b.y + hp.y), t = b.len > 0 ? b.t / b.len : 1;
    b.perk = pk_approach(b.perk, hypot(dx, dy) < 230 && !b.dragging ? 1 : 0, dt * 3);
    b.droop = pk_approach(b.droop, !b.work || b.state == ANNOUNCE ? 1 : 0, dt * 1.5);
    if (fabs(dx) < 420 && fabs(dy) < 300) g[P_HEAD] = pk_clamp(dx / 60, -5, 5);

    State s = b.state;
    bool done = b.t >= b.len;
    if (b.dragging) {
        double v = 0;
        if (b.nhist >= 2) v = (b.hist[b.nhist - 1][1] - b.hist[0][1]) / fmax(b.hist[b.nhist - 1][0] - b.hist[0][0], 1e-3);
        g[P_SWING] = pk_clamp(-v * 0.03, -18, 18);
        g[P_EARL] = 6 + g[P_SWING] * 0.4; g[P_EARR] = -6 + g[P_SWING] * 0.4;
        g[P_ARML] = 14; g[P_ARMR] = -14; g[P_SY] = 1.04; g[P_SX] = 0.97;
        speed = 14;
    } else switch (s) {
    case FALL:
        b.vy += 2400 * dt;
        b.y += b.vy * dt;
        b.x = pk_clamp(b.x + b.vx * dt, b.min_x, b.max_x);
        b.vx *= 0.985;
        g[P_EARL] = -8; g[P_EARR] = 8; g[P_ARML] = 30; g[P_ARMR] = -30;
        if (b.y >= b.floor_y) { b.y = b.floor_y; b.vx = b.vy = 0; enter(LAND, 0.35); }
        break;
    case LAND:
        g[P_SY] = 1 - 0.14 * (1 - t); g[P_SX] = 1 + 0.09 * (1 - t);
        if (done) enter(IDLE, pk_uni(1.5, 3));
        break;
    case HOP: update_hop(dt, g); break;
    case JUMP:
        if (t < 0.2) { double k = ease(t / 0.2); g[P_SY] = 1 - 0.12 * k; g[P_SX] = 1 + 0.07 * k; }
        else if (t < 0.85) {
            double a = (t - 0.2) / 0.65;
            g[P_HOP] = 50 * sin(M_PI * a);
            g[P_SY] = 1.07; g[P_SX] = 0.95; g[P_ARML] = 38; g[P_ARMR] = -38; g[P_EARL] = -10 + 18 * a; g[P_EARR] = 10 - 18 * a;
        } else { double k = fmax(0, 1 - (t - 0.85) / 0.15); g[P_SY] = 1 - 0.1 * k; g[P_SX] = 1 + 0.06 * k; }
        speed = 22;
        if (done) choose_next();
        break;
    case CHEER: {
        double h = fabs(sin(b.t * M_PI * 2.2)) * 40;
        g[P_HOP] = h;
        g[P_ARML] = 40 + 22 * sin(b.t * 14); g[P_ARMR] = -40 - 22 * sin(b.t * 14 + 1);
        g[P_EARL] = -6 + h * 0.15; g[P_EARR] = 6 - h * 0.15;
        speed = 20;
        if (done) enter(IDLE, 2);
        break;
    }
    case MUNCH:
        g[P_HEADY] = 1.6 * fabs(sin(b.t * 13));
        g[P_HEAD] = 2.5 * sin(b.t * 6);
        g[P_ARML] = -12; g[P_ARMR] = 12;
        if (pk_uni(0, 1) < 0.25 && b.ncrumbs < 60) {
            Pt m = mouth_point();
            b.crumbs[b.ncrumbs++] = (Crumb){m.x + pk_uni(-6, 6), m.y + 4, pk_uni(-30, 30), pk_uni(-40, 10), 0};
        }
        if (done) { add_hearts(4); say("Yum! Thank you!", 2.2); enter(IDLE, 2.5); }
        break;
    case ANNOUNCE: g[P_HEAD] = -3; g[P_HEADY] = 2; if (done) go_to_hole(); break;
    case DIVE:                          /* hops up over the hole, then sinks into it */
        if (t < 0.45) { g[P_HOP] = 33 * sin(M_PI * t / 0.45); g[P_ARML] = 30; g[P_ARMR] = -30; g[P_SY] = 1.06; b.dive = 0; }
        else { b.dive = ease((t - 0.45) / 0.55); g[P_EARL] = -14 * b.dive; g[P_EARR] = 14 * b.dive; }
        speed = 24;
        if (done) {
            b.dive = 1;
            b.resting = true;
            b.second = 0;
            b.rest_left = REST_MIN * 60;
            hole.sleeping = true;
            hole.clock = 0;
            pk_win_show(win, false);
            enter(NAPPING, 0);
        }
        break;
    case EMERGE:
        b.dive = 1 - ease(fmin(1, t / 0.6));
        if (t > 0.6) { g[P_ARML] = 50; g[P_ARMR] = -50; g[P_SY] = 1.06; }
        if (done) { b.dive = 0; say("I feel great! Let's study!", 2.6); enter(IDLE, 3); }
        break;
    case IDLE:
        if (!b.work && (b.stretch_clock += dt) > 14) { b.stretch_clock = 0; enter(STRETCH, 1.8); }
        else if (done) choose_next();
        break;
    case STRETCH: {
        double k = sin(M_PI * fmin(1, t));
        g[P_ARML] = 55 * k; g[P_ARMR] = -55 * k; g[P_SY] = 1 + 0.06 * k; g[P_SX] = 1 - 0.03 * k; g[P_HEAD] = -4 * k;
        if (done) enter(IDLE, 3);
        break;
    }
    default: break;
    }
    /* ears perk up near the pointer and droop on breaks */
    g[P_EARL] += 4.5 * b.perk - 4 * b.droop;
    g[P_EARR] += -4.5 * b.perk + 4 * b.droop;
    g[P_HEADY] += 2.5 * b.droop;

    /* petting: her eyes close; stroking makes the ears wiggle and hearts rise */
    b.stroke = fmax(0, b.stroke - dt * 120);
    bool petting = b.over_head && !b.dragging && !b.carrying;
    b.hover_t = petting ? b.hover_t + dt : 0;
    bool loved = petting && b.hover_t > 0.35;
    if (loved) { g[P_HEAD] = pk_clamp(dx / 9, -7, 7); g[P_HEADY] += 2; }
    if (b.stroke > 60) {
        double wig = sin(b.time * 20) * 5;
        g[P_EARL] += wig;
        g[P_EARR] += wig;
        if ((b.heart_clock += dt) > 0.28) { b.heart_clock = 0; add_hearts(1); }
    }
    bool happy = loved || s == MUNCH || s == CHEER;
    b.blush = pk_approach(b.blush, happy ? 1 : 0, dt * 3);
    b.eyes = happy ? EYES_HAPPY : b.droop > 0.6 && !b.work ? EYES_SLEEPY : EYES_OPEN;
    if ((b.next_blink -= dt) <= 0) { b.blink = 0.16; b.next_blink = pk_uni(2.5, 6); }
    b.blink = fmax(0, b.blink - dt);

    for (int i = 0; i < P_N; i++) b.pose[i] += (g[i] - b.pose[i]) * fmin(1, dt * speed);
    int n = 0;
    for (int i = 0; i < b.nhearts; i++) {
        Heart h = b.hearts[i];
        h.y -= dt * 30; h.x += sin(h.age * 3 + h.k) * dt * 10; h.age += dt;
        if (h.age < 1.8) b.hearts[n++] = h;
    }
    b.nhearts = n;
    n = 0;
    for (int i = 0; i < b.ncrumbs; i++) {
        Crumb q = b.crumbs[i];
        q.x += q.vx * dt; q.y += q.vy * dt; q.vy += 260 * dt; q.age += dt;
        if (q.age < 0.7) b.crumbs[n++] = q;
    }
    b.ncrumbs = n;
    if (b.bubble_t > 0 && (b.bubble_t -= dt) <= 0) b.bubble[0] = 0;
    if (pk_win_visible(hole_win)) {
        bool open = b.resting || b.state == DIVE || b.state == EMERGE || b.then_dive;
        hole_step(dt, open);
        if (!open && hole.grow <= 0.01) pk_win_show(hole_win, false);
    }
    pk_win_move(win, b.x, b.y);
    static unsigned frame;          /* 30 pictures a second are enough while she stands */
    bool still = b.state == IDLE && b.stroke <= 0 && !b.carrying && b.blink <= 0;
    if (!still || ++frame % 2 == 0) pk_win_redraw(win);
}

/* ------------------------------------------------------------------ painting */
static void draw_part(Cv *c, int i, double angle) {
    float px = (float)(part[i].pivot.x * SC), py = (float)(part[i].pivot.y * SC);
    plutovg_canvas_save(c);
    plutovg_canvas_translate(c, px, py);
    plutovg_canvas_rotate(c, (float)(angle * M_PI / 180));
    plutovg_canvas_translate(c, -px, -py);
    pk_draw_image(c, part[i].im, part[i].off.x * SC, part[i].off.y * SC, part[i].w, part[i].h, false, 1);
    plutovg_canvas_restore(c);
}
static void draw_face(Cv *c) {
    double rx = 40 * SC, ry = 38 * SC, closed = b.blink > 0 ? sin(M_PI * (1 - b.blink / 0.16)) : 0;
    for (int i = 0; i < 2 && b.blush > 0.01; i++) {
        double x = (i ? 392 : 205) * SC, y = 205 * SC;
        pk_radial(c, x, y, 30 * SC, (PkStop[]){{0, RGBA(244, 140, 160, (int)(150 * b.blush))}, {1, RGBA(244, 140, 160, 0)}}, 2);
        ell(c, x, y, 34 * SC, 22 * SC);
    }
    if (b.eyes != EYES_OPEN) closed = 1;
    for (int i = 0; i < 2 && closed > 0.02; i++) {
        double x = rig_eye[i].x * SC, y = rig_eye[i].y * SC, top = y - ry;
        plutovg_canvas_save(c);         /* the eyelid: fur coming down from the top of the eye */
        plutovg_canvas_clip_rect(c, (float)(x - rx - 2), (float)(top - 2), (float)(2 * rx + 4), (float)(2 * ry * closed + 2));
        pk_radial(c, x, y, rx * 1.05, (PkStop[]){{0, fur}, {0.86, fur}, {1, fur & 0xffffff}}, 3);
        ell(c, x, y, rx * 1.05, ry * 1.05);
        plutovg_canvas_restore(c);
        pk_color(c, RGB(70, 52, 50));
        plutovg_canvas_set_line_width(c, 2.2f);
        plutovg_canvas_set_line_cap(c, PLUTOVG_LINE_CAP_ROUND);
        if (b.eyes == EYES_HAPPY) {
            plutovg_canvas_move_to(c, (float)(x - rx * 0.7), (float)(y + ry * 0.15));
            plutovg_canvas_quad_to(c, (float)x, (float)(y - ry * 0.75), (float)(x + rx * 0.7), (float)(y + ry * 0.15));
        } else if (closed > 0.85) {
            plutovg_canvas_move_to(c, (float)(x - rx * 0.7), (float)y);
            plutovg_canvas_quad_to(c, (float)x, (float)(y + ry * 0.45), (float)(x + rx * 0.7), (float)y);
        } else {
            double e = top + 2 * ry * closed;
            plutovg_canvas_move_to(c, (float)(x - rx * 0.75), (float)e);
            plutovg_canvas_line_to(c, (float)(x + rx * 0.75), (float)e);
        }
        plutovg_canvas_stroke(c);
    }
    if (b.state == MUNCH) carrot(c, rig_mouth.x * SC + 3, rig_mouth.y * SC + 4, 16 * (1 - 0.6 * fmin(1, b.t / b.len)), -60);
}
static void draw_puppet(Cv *c) {
    const double *p = b.pose;
    draw_part(c, ARM_L, p[P_ARML]);
    draw_part(c, ARM_R, p[P_ARMR]);
    draw_part(c, BODY_, 0);
    float x = (float)(part[HEAD].pivot.x * SC), y = (float)(part[HEAD].pivot.y * SC);
    plutovg_canvas_save(c);
    plutovg_canvas_translate(c, x, y);
    plutovg_canvas_rotate(c, (float)(p[P_HEAD] * M_PI / 180));
    plutovg_canvas_translate(c, -x, -y + (float)p[P_HEADY]);
    draw_part(c, EAR_L, p[P_EARL]);
    draw_part(c, EAR_R, p[P_EARR]);
    draw_part(c, HEAD, 0);
    draw_face(c);
    plutovg_canvas_restore(c);
}
static void draw_bubble(Cv *c) {
    double w = pk_text_width(b.bubble, true, 12) + 22;
    double head = b.side >= 0 ? GROUND_Y - side[b.side].ay : GROUND_Y - rig_ground * SC - b.pose[P_HOP];
    double x = (W - w) / 2, y = fmax(2, head - 36), a = fmin(1, b.bubble_t / 0.25), h = 28, r = 14, m = W / 2.0;
#define F(v) ((float)(v))
    plutovg_path_t *p = plutovg_path_create();
    plutovg_path_move_to(p, F(x + r), F(y));
    plutovg_path_line_to(p, F(x + w - r), F(y));
    plutovg_path_arc_to(p, F(r), F(r), 0, false, true, F(x + w - r), F(y + h));
    plutovg_path_line_to(p, F(m + 10), F(y + h));
    plutovg_path_line_to(p, F(m + 2), F(y + h + 8));
    plutovg_path_line_to(p, F(m - 8), F(y + h));
    plutovg_path_line_to(p, F(x + r), F(y + h));
    plutovg_path_arc_to(p, F(r), F(r), 0, false, true, F(x + r), F(y));
    plutovg_path_close(p);
#undef F
    pk_color(c, RGBA(255, 252, 248, (int)(245 * a)));
    plutovg_canvas_fill_path(c, p);
    pk_color(c, RGBA(120, 100, 110, (int)(160 * a)));
    plutovg_canvas_set_line_width(c, 1.4f);
    plutovg_canvas_stroke_path(c, p);
    plutovg_path_destroy(p);
    pk_color(c, RGBA(70, 55, 60, (int)(255 * a)));
    pk_text_box(c, b.bubble, true, 12, (Rect){x, y, w, h}, PK_CENTER);
}
static void draw_badge(Cv *c) {
    Rect r = badge(), cr = carrot_rect();
    char t[900];
    pk_linear(c, 0, r.y, 0, r.y + r.h, (PkStop[]){{0, RGBA(255, 255, 255, 235)}, {1, RGBA(246, 240, 248, 235)}}, 2);
    plutovg_canvas_round_rect(c, (float)r.x, (float)r.y, (float)r.w, (float)r.h, 11, 11);
    plutovg_canvas_fill_preserve(c);
    pk_color(c, RGBA(150, 140, 170, 120));
    plutovg_canvas_set_line_width(c, 1);
    plutovg_canvas_stroke(c);
    pk_color(c, b.work ? RGB(74, 63, 99) : RGB(47, 125, 106));
    snprintf(t, sizeof t, "%s %02d:%02d", b.work ? "Study" : "Break", b.remaining / 60, b.remaining % 60);
    pk_text_box(c, t, true, 14, (Rect){r.x + 10, r.y + 3, 100, 19}, PK_LEFT);
    pk_color(c, RGB(122, 111, 134));
    if (!b.running && b.work && b.remaining == WORK_MIN * 60) snprintf(t, sizeof t, "double-click me to start");
    else if (!b.running) snprintf(t, sizeof t, "paused");
    else snprintf(t, sizeof t, "%d session%s today", b.sessions, b.sessions != 1 ? "s" : "");
    double wide = pk_text_width(t, false, 10);          /* some systems' fonts are wider */
    pk_text_box(c, t, false, 10 * fmin(1, 104 / fmax(1, wide)), (Rect){r.x + 10, r.y + 21, 106, 15}, PK_LEFT);
    if (b.carrots > (b.carrying ? 1 : 0)) carrot(c, cr.x + cr.w / 2 - 2, cr.y + cr.h / 2 - 2, 19, 20);
    pk_color(c, b.carrots ? RGB(176, 88, 26) : RGB(170, 170, 170));
    snprintf(t, sizeof t, "%d", b.carrots);
    pk_text_box(c, t, true, 10, (Rect){cr.x + cr.w - 16, cr.y + cr.h - 14, 16, 14}, PK_CENTER);
    if (!music_row()) return;

    pk_color(c, RGBA(150, 140, 170, 90));
    plutovg_canvas_fill_rect(c, (float)(r.x + 10), (float)(r.y + 39.5), (float)(r.w - 20), 1);
    for (int i = 0; i < B_COUNT; i++) {
        Rect q = button_rect(i);
        if (i == b.hover) {
            pk_color(c, RGBA(150, 130, 190, 60));
            plutovg_canvas_round_rect(c, (float)q.x, (float)q.y, (float)q.w, (float)q.h, 6, 6);
            plutovg_canvas_fill(c);
        }
        music_icon(c, i, q, RGBA(96, 82, 130, music.ready ? 255 : 110));
    }
    music_line(t, sizeof t, "");
    static char measured[900];
    static double tw;
    if (strcmp(measured, t)) { strcpy(measured, t); tw = pk_text_width(t, false, 10); }
    Rect q = {r.x + 10, r.y + 64, r.w - 20, 15};
    plutovg_canvas_save(c);
    plutovg_canvas_clip_rect(c, (float)q.x, (float)q.y, (float)q.w, (float)q.h);
    pk_color(c, RGB(122, 111, 134));
    if (tw <= q.w) pk_text_box(c, t, false, 10, q, PK_CENTER);
    else {
        double off = fmod(b.time * 26, tw + 36);
        for (int k = 0; k < 2; k++) pk_text_box(c, t, false, 10, (Rect){q.x - off + k * (tw + 36), q.y, tw, q.h}, PK_LEFT);
    }
    plutovg_canvas_restore(c);
}
static void overlays(Cv *c) {
    for (int i = 0; i < b.nhearts; i++) {
        pk_color(c, RGBA(240, 98, 138, (int)(235 * fmax(0, 1 - b.hearts[i].age / 1.8))));
        heart(c, b.hearts[i].x, b.hearts[i].y, b.hearts[i].s);
    }
    pk_color(c, RGB(232, 130, 42));
    for (int i = 0; i < b.ncrumbs; i++) ell(c, b.crumbs[i].x, b.crumbs[i].y, 1.8, 1.8);
    if (b.bubble[0]) draw_bubble(c);
    if (b.dive < 0.5 && !b.dragging) draw_badge(c);
    if (b.carrying) carrot(c, b.carry.x, b.carry.y, 22, -35);
}
static void bunny_paint(Cv *c) {
    const double *p = b.pose;
    double fx = W / 2.0, fy = GROUND_Y, sink = b.dive * (rig_ground * SC + 10);
    if (!b.dragging && b.dive < 0.95) {         /* contact shadow */
        double r = 40 * (1 - fmin(1, p[P_HOP] / 90) * 0.5);
        plutovg_canvas_save(c);
        plutovg_canvas_translate(c, (float)fx, (float)fy);
        plutovg_canvas_scale(c, 1, 0.16f);
        pk_radial(c, 0, 0, r, (PkStop[]){{0, RGBA(0, 0, 0, 60)}, {1, 0}}, 2);
        ell(c, 0, 0, r, r);
        plutovg_canvas_restore(c);
    }
    bool diving = b.state == DIVE || b.state == EMERGE;
    if (diving) draw_hole(c, fx, fy, false);
    if (b.side >= 0 && !b.dragging) {
        double lift = b.side == 2 ? 6 * sin(M_PI * pk_clamp((b.hop_phase - 0.38) / 0.36, 0, 1)) : 0;
        bool left = b.hop_dir < 0;
        double x = left ? fx - (side[b.side].w - side[b.side].ax) : fx - side[b.side].ax;
        pk_draw_image(c, side[b.side].im, x, fy - side[b.side].ay - lift, side[b.side].w, side[b.side].h, left, 1);
        overlays(c);
        return;
    }
    plutovg_canvas_save(c);
    if (diving && b.dive > 0) plutovg_canvas_clip_rect(c, 0, 0, W, (float)(fy + 2));
    plutovg_canvas_translate(c, (float)fx, (float)(fy - p[P_HOP] + sink));
    if (b.dragging) {                           /* hangs from the scruff */
        float h = (float)(rig_ground * SC);
        plutovg_canvas_translate(c, 0, -h);
        plutovg_canvas_rotate(c, (float)(p[P_SWING] * M_PI / 180));
        plutovg_canvas_translate(c, 0, h);
    }
    plutovg_canvas_rotate(c, (float)(p[P_LEAN] * M_PI / 180));
    plutovg_canvas_scale(c, (float)p[P_SX], (float)p[P_SY]);
    plutovg_canvas_translate(c, (float)(-rig_w * SC / 2), (float)(-rig_ground * SC));
    draw_puppet(c);
    plutovg_canvas_restore(c);
    if (diving) draw_hole(c, fx, fy, true);
    overlays(c);
}

/* ------------------------------------------------------------------ mouse and menu */
enum { M_START = 1, M_RESET, M_SKIP, M_WANDER, M_REST, M_CONTROLS, M_EXIT };
static void menu(void) {
    char t[120];
    PkMenu *m = pk_menu_new(), *s;
    pk_menu_add(m, b.running ? "Pause timer" : "Start timer", M_START);
    pk_menu_add(m, "Reset timer", M_RESET);
    pk_menu_add(m, b.work ? "Skip to break" : "Skip to work", M_SKIP);
    pk_menu_check(m, "Hop around", M_WANDER, b.wander);
    pk_menu_sep(m);
    if (!music_has_source()) pk_menu_add(m, "Add music (paste a link)...", MC_ADD);
    else {
        s = pk_menu_sub(m, "Music");
        pk_menu_check(s, "Show music controls", M_CONTROLS, b.controls);
        music_menu(s, true);
    }
    pk_menu_sep(m);
    snprintf(t, sizeof t, "Sessions today: %d   Carrots: %d", b.sessions, b.carrots);
    pk_menu_add(m, t, 0);
    snprintf(t, sizeof t, "Studied %d min (rest at 120)", b.work_seconds / 60);
    pk_menu_add(m, t, 0);
    pk_menu_add(m, "Take the 2-hour rest now", M_REST);
    pk_menu_sep(m);
    pk_menu_add(m, "Exit", M_EXIT);
    int id = pk_menu_run(m, win);
    switch (id) {
    case M_START: start_pause(); break;
    case M_RESET: set_running(false); b.work = true; b.remaining = WORK_MIN * 60; break;
    case M_SKIP: set_running(true); b.remaining = 1; break;
    case M_WANDER: b.wander = !b.wander; break;
    case M_REST: start_rest(); break;
    case M_CONTROLS:
        b.controls = !b.controls;
        pk_set_str("ui/music_controls", b.controls ? "true" : "false");
        break;
    case M_EXIT: pk_quit(); break;
    default: if (id) music_command(id);
    }
}
static void on_event(const PkEvent *e) {
    int btn = button_at(e->x, e->y);
    switch (e->type) {
    case PK_DOWN:
        if (b.state == DIVE || b.state == NAPPING) return;
        if (btn != B_NONE) { music_button(btn); return; }
        if (b.carrots > 0 && pk_in(carrot_rect(), e->x, e->y)) { b.carrying = true; b.carry = (Pt){e->x, e->y}; return; }
        if (pk_in(badge(), e->x, e->y)) return;
        b.pressed = true;
        b.press = (Pt){e->gx, e->gy};
        b.drag_dx = e->gx - b.x;
        b.drag_dy = e->gy - b.y;
        b.nhist = 0;
        break;
    case PK_MOVE: {
        b.hover = btn;
        pk_win_hand(win, btn != B_NONE);
        if (b.carrying) { b.carry = (Pt){e->x, e->y}; return; }
        if (b.pressed && !b.dragging && fabs(e->gx - b.press.x) + fabs(e->gy - b.press.y) > 6) {
            b.dragging = true;
            b.then_dive = false;
            b.click_at = 0;
            enter(DRAG, 0);
        }
        if (b.dragging) {
            b.x = e->gx - b.drag_dx;
            b.y = fmin(e->gy - b.drag_dy, b.floor_y);
            if (b.nhist == 6) memmove(b.hist[0], b.hist[1], sizeof b.hist[0] * 5), b.nhist = 5;
            b.hist[b.nhist][0] = b.time;
            b.hist[b.nhist++][1] = b.x;
            return;
        }
        bool over = in_head(e->x, e->y);
        if (over && b.over_head) b.stroke = fmin(400, b.stroke + fabs(e->x - b.last_mx) * 1.6);
        b.over_head = over;
        b.last_mx = e->x;
        break;
    }
    case PK_LEAVE: b.over_head = false; b.hover = B_NONE; break;
    case PK_UP:
        if (b.carrying) {
            Pt m = mouth_point();
            b.carrying = false;
            if (fabs(b.carry.x - m.x) + fabs(b.carry.y - m.y) < 70 && b.state != DRAG && b.state != FALL) {
                pk_set_int("carrots", --b.carrots);
                enter(MUNCH, 2.4);
            }
            return;
        }
        if (!b.pressed) return;
        b.pressed = false;
        if (b.dragging) {
            b.dragging = false;
            b.vx = b.vy = 0;
            if (b.nhist >= 2)
                b.vx = pk_clamp((b.hist[b.nhist - 1][1] - b.hist[0][1]) / fmax(b.hist[b.nhist - 1][0] - b.hist[0][0], 1e-3), -900, 900);
            if (b.y < b.floor_y - 2) enter(FALL, 0); else enter(LAND, 0.3);
            return;
        }
        b.click_at = pk_now() + pk_double_click_ms() / 1000.0;      /* wait: it may become a double-click */
        break;
    case PK_DOUBLE:
        if (btn != B_NONE) music_button(btn);
        else if (!pk_in(badge(), e->x, e->y)) { b.click_at = 0; start_pause(); }
        break;
    case PK_MENU: menu(); break;
    }
}
static void hole_event(const PkEvent *e) { if (e->type == PK_DOWN && hole.sleeping) wake_up(); }

/* --shots DIR: pictures of every pose, for checking a build */
static int shots(const char *dir) {
    char f[600];
    static const char *const names[] = {"idle", "happy", "sleepy", "cheer", "hop0", "hop2", "hop3left", "drag", "munch", "dive", "music"};
    for (int i = 0; i < 11; i++) {
        double *p = b.pose;
        memset(p, 0, sizeof b.pose);
        p[P_SX] = p[P_SY] = 1;
        b.state = IDLE; b.eyes = EYES_OPEN; b.blush = 0; b.side = -1; b.dragging = false; b.dive = 0; b.bubble[0] = 0; b.nhearts = 0;
        b.running = i % 2; b.work = true; b.carrots = 3; music.url[0] = 0;
        if (i == 1) { b.eyes = EYES_HAPPY; b.blush = 1; add_hearts(5); for (int k = 0; k < 5; k++) b.hearts[k].age = 0.3 * k; }
        if (i == 2) { b.eyes = EYES_SLEEPY; b.work = false; p[P_EARL] = -4; p[P_EARR] = 4; }
        if (i == 3) { p[P_HOP] = 30; p[P_ARML] = 45; p[P_ARMR] = -45; say("Session done! Have a carrot!", 4); b.eyes = EYES_HAPPY; }
        if (i == 4) b.side = 0;
        if (i == 5) { b.side = 2; b.hop_dir = 1; b.hop_phase = 0.55; }
        if (i == 6) { b.side = 3; b.hop_dir = -1; }
        if (i == 7) { b.dragging = true; p[P_SWING] = 10; p[P_ARML] = 14; p[P_ARMR] = -14; }
        if (i == 8) { b.state = MUNCH; b.len = 2.4; b.t = 0.6; b.eyes = EYES_HAPPY; }
        if (i == 9) { b.state = DIVE; b.dive = 0.5; hole.grow = 1; }
        if (i == 10) {
            snprintf(music.url, sizeof music.url, "https://b23.tv/x");
            music.enabled = b.controls = music.ready = music.playing = true;
            snprintf(music.title, sizeof music.title, "%s", "\xE6\x99\xB4\xE5\xA4\xA9 lo-fi \xE9\x9F\xB3\xE4\xB9\x90");
        }
        snprintf(f, sizeof f, "%s/%s.png", dir, names[i]);
        pk_render_png(bunny_paint, W, H, 2, f);
    }
    hole.grow = 1; hole.sleeping = true; hole.n = 2;
    hole.z[0] = (Pt){85, 90}; hole.z[1] = (Pt){95, 55}; hole.age[1] = 1.8;
    snprintf(hole.label, sizeof hole.label, "Napping  14:59");
    snprintf(f, sizeof f, "%s/hole.png", dir);
    pk_render_png(hole_paint, HW, HH, 2, f);
    return 0;
}

int main(int argc, char **argv) {
    bool testing = argc > 2 && !strcmp(argv[1], "--test-link");
    pk_init("StudyBunny", testing || (argc > 1 && !strcmp(argv[1], "--demo")) ? "Test" : "StudyBunny", TITLE);     /* --demo: leaves your carrots alone */
    if (testing) return music_test(argc, argv);
    if (!load_parts()) return 1;
    music_init("");
    char v[16];
    pk_get_str("ui/music_controls", "true", v, sizeof v);
    b.controls = !strcmp(v, "true");
    b.wander = b.work = true;
    b.remaining = WORK_MIN * 60;
    b.side = -1;
    b.hover = B_NONE;
    b.pose[P_SX] = b.pose[P_SY] = 1;
    b.next_blink = pk_uni(2, 5);
    if (argc > 2 && !strcmp(argv[1], "--shots")) return shots(argv[2]);
    pk_get_str("day", "", b.day, sizeof b.day);
    b.sessions = pk_get_int("sessions", 0);
    b.carrots = pk_get_int("carrots", 1);
    new_day();
    Rect a = pk_workarea();
    b.min_x = a.x - 45;
    b.max_x = a.x + a.w - W + 45;
    b.floor_y = b.y = floor_now();
    b.x = b.target_x = b.max_x - 160;
    hole_win = pk_win_new(TITLE, HW, HH, false, hole_paint, hole_event);
    win = pk_win_new(TITLE, W, H, false, bunny_paint, on_event);
    enter(IDLE, 3);
    pk_win_move(win, b.x, b.y);
    pk_win_show(win, true);
    music_start();
    pk_run(step);
    return 0;
}
