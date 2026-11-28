#!/usr/bin/env python3
"""Render the side-by-side demo video from manifest.json (which sits beside this script).

    render_side_by_side.py [--manifest manifest.json] [--out side-by-side.mp4] [--fps 30]
    render_side_by_side.py --snap 20.5,40 --snapdir DIR      # write single PNG frames only
    render_side_by_side.py --poster poster.png --poster-at 33  # write one PNG frame, no video

1920x1080, H.264, yuv420p, no audio. Frames are drawn with Pillow and piped to ffmpeg.
"""
import argparse
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
HERE = os.path.dirname(os.path.abspath(__file__))

TITLE_S, CAP_S, SCREEN_S, CLOCK_S, BOARD_S, CLOSE_S = 4.0, 3.5, 12.5, 9.0, 11.0, 3.0

BG = (10, 14, 19)
PANEL = (17, 25, 35)
BORDER = (45, 62, 82)
BOX = (8, 12, 17)
TEXT = (240, 245, 250)
SOFT = (208, 220, 232)
MUTED = (150, 168, 188)
TRACK = (30, 42, 56)
GREEN = (74, 222, 128)
AMBER = (251, 191, 36)
RED = (248, 113, 113)
TONE = {"good": GREEN, "warn": AMBER, "bad": RED}
TONE_TEXT = {"good": "right", "warn": "warn", "bad": "bad"}

FONTS = {
    ("mono", "r"): ["/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf", "JetBrains Mono"],
    ("mono", "b"): ["/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf", "JetBrains Mono:bold"],
    ("sans", "r"): ["/usr/share/fonts/opentype/inter/Inter-Regular.otf", "Inter"],
    ("sans", "i"): ["/usr/share/fonts/opentype/inter/Inter-Italic.otf", "Inter:italic"],
    ("sans", "s"): ["/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "Inter:semibold"],
    ("sans", "b"): ["/usr/share/fonts/opentype/inter/Inter-Bold.otf", "Inter:bold"],
}
_fc = {}


def font(fam, wt, size):
    k = (fam, wt, size)
    if k not in _fc:
        path, match = FONTS[(fam, wt)]
        if not os.path.exists(path):
            path = subprocess.run(["fc-match", "-f", "%{file}", match], capture_output=True, text=True).stdout.strip()
        _fc[k] = ImageFont.truetype(path, size)
    return _fc[k]


def mix(c, a):
    """Fade colour c toward the background by alpha a in 0..1."""
    return tuple(int(BG[i] + (c[i] - BG[i]) * a) for i in range(3))


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def prog(t, start, dur):
    return clamp((t - start) / dur)


def q(p, n=60):
    return int(round(p * n))


def ease(p):
    return 1 - (1 - p) ** 3


def tw(f, s):
    return f.getlength(s)


def wrap(text, f, width, indent=""):
    out = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            cand = (cur + " " + word) if cur else word
            if tw(f, cand) <= width:
                cur = cand
                continue
            if cur:
                out.append(cur)
                cur = indent + word
            else:
                cur = word
            while tw(f, cur) > width:  # hard-break very long tokens
                k = len(cur)
                while k > 1 and tw(f, cur[:k]) > width:
                    k -= 1
                out.append(cur[:k])
                cur = indent + cur[k:]
        out.append(cur)
    return out


def ctext(d, y, s, f, fill, cx=W // 2):
    d.text((cx - tw(f, s) / 2, y), s, font=f, fill=fill)


# ---------------------------------------------------------------- scenes

def title_scene(man, t):
    a = ease(prog(t, 0.0, 0.7))
    d_img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(d_img)
    f = font("sans", "b", 92)
    y = 250
    for i, line in enumerate(man["title"]):
        ctext(d, y, line, f, mix(TEXT if i < 2 else GREEN, ease(prog(t, 0.2 + i * 0.35, 0.6))))
        y += 120
    ctext(d, y + 60, man["subtitle"], font("sans", "r", 46), mix(MUTED, ease(prog(t, 1.4, 0.7))))
    return d_img


def footer(d, man):
    ctext(d, 1030, man["footer"], font("sans", "r", 30), MUTED)


def caption_scene(man, take, n, total, t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    ctext(d, 190, "Take %d of %d" % (n, total), font("sans", "s", 46), mix(MUTED, ease(prog(t, 0, 0.4))))
    f = font("sans", "b", 76)
    lines = wrap("“%s”" % take["request"], f, 1560)
    y = 320
    for l in lines:
        ctext(d, y, l, f, mix(TEXT, ease(prog(t, 0.2, 0.5))))
        y += 98
    y += 50
    fw = font("sans", "s", 46)
    for l in wrap(take["watch"], fw, 1500):
        ctext(d, y, l, fw, mix(AMBER, ease(prog(t, 0.8, 0.5))))
        y += 62
    if take.get("extra"):
        y += 30
        fe = font("sans", "r", 40)
        for l in wrap(take["extra"], fe, 1500):
            ctext(d, y, l, fe, mix(SOFT, ease(prog(t, 1.2, 0.5))))
            y += 54
    footer(d, man)
    return img


PW, PH, PY = 930, 928, 72
PX = (20, 970)
PAD = 24


def take_params(tt, take):
    return (
        q(ease(prog(tt, 0.3, 1.2))),                     # token bar
        q(prog(tt, 1.9, 1.0)),                           # request typing
        q(prog(tt, 3.4, 1.6)),                           # wrote typing
        q(ease(prog(tt, 5.4, 0.7)), 12),                 # output fade
        q(prog(tt, 6.8, 2.0)),                           # answer typing
        q(ease(prog(tt, 9.2, 0.4)), 8),                  # verdict
    )


def typed(s, p):
    return s[: int(round(len(s) * p / 60))]


def typed_lines(lines, p):
    total = sum(len(l) for l in lines)
    n = int(round(total * p / 60))
    out = []
    for l in lines:
        out.append(l[:n])
        n = max(0, n - len(l))
    return out


def draw_pane(d, x0, label, side, scale_max, tokens_fmt, params, kind_man):
    bar_p, req_p, wrote_p, out_a, ans_p, ver_a = params
    d.rounded_rectangle((x0, PY, x0 + PW, PY + PH), 22, fill=PANEL, outline=BORDER, width=2)
    ix = x0 + PAD
    iw = PW - 2 * PAD
    d.text((ix, PY + 14), label, font=font("sans", "b", 42), fill=TEXT)

    # token badge + bar
    tok = side["tokens"]
    f_b, f_r = font("sans", "b", 38), font("sans", "r", 38)
    y = PY + 78
    d.text((ix, y), "reads ", font=f_r, fill=SOFT)
    x = ix + tw(f_r, "reads ")
    num = "{:,}".format(tok)
    d.text((x, y), num, font=f_b, fill=TEXT)
    x += tw(f_b, num)
    d.text((x, y), " tokens first", font=f_r, fill=SOFT)
    by = PY + 130
    d.rounded_rectangle((ix, by, ix + iw, by + 24), 12, fill=TRACK)
    bw = max(10, int(iw * tok / scale_max))
    cur = max(0, int(bw * bar_p / 60))
    if cur > 0:
        d.rounded_rectangle((ix, by, ix + max(cur, 10) if bar_p else ix, by + 24), 12, fill=SOFT)

    f_tag = font("sans", "s", 30)
    f_t = font("sans", "r", 36)
    f_m = font("mono", "r", 30)
    f_a = font("sans", "r", 34)
    f_i = font("sans", "i", 34)

    # request
    ry = PY + 178
    if req_p:
        d.text((ix, ry), "YOU ASKED", font=f_tag, fill=MUTED)
        rl = wrap("“%s”" % kind_man["request"], f_t, iw)[:2]
        for i, l in enumerate(typed_lines(rl, req_p)):
            d.text((ix, ry + 36 + i * 46), l, font=f_t, fill=TEXT)

    # what it wrote
    wy = PY + 312
    if wrote_p:
        d.text((ix, wy), side["wrote_label"].upper() if side["wrote"] else "WHAT IT WROTE", font=f_tag, fill=MUTED)
        d.rounded_rectangle((ix, wy + 36, ix + iw, wy + 36 + 100), 12, fill=BOX, outline=BORDER)
        if side["wrote"]:
            lines = []
            for w in side["wrote"]:
                pre = "$ " if side["wrote_kind"] == "command" else ""
                ls = wrap(pre + w, f_m, iw - 28, indent="  ")
                lines += ls
            for i, l in enumerate(typed_lines(lines[:2], wrote_p)):
                d.text((ix + 14, wy + 36 + 10 + i * 40), l, font=f_m, fill=TEXT)
        else:
            d.text((ix + 14, wy + 36 + 28), typed(side["wrote_none"], wrote_p), font=f_i, fill=SOFT)

    # tool output
    oy = PY + 462
    if out_a:
        a = out_a / 12
        d.text((ix, oy), "WHAT THE TOOL SENT BACK", font=f_tag, fill=mix(MUTED, a))
        d.rounded_rectangle((ix, oy + 36, ix + iw, oy + 36 + 136), 12, fill=mix(BOX, a), outline=mix(BORDER, a))
        if side["output"]:
            for i, l in enumerate(side["output"][:3]):
                d.text((ix + 14, oy + 36 + 10 + i * 40), l, font=f_m, fill=mix(SOFT, a))
        else:
            d.text((ix + 14, oy + 36 + 50), side["output_none"], font=f_i, fill=mix(SOFT, a))

    # final answer
    ay = PY + 648
    if ans_p:
        d.text((ix, ay), "FINAL ANSWER", font=f_tag, fill=MUTED)
        if side["answer"]:
            lines = []
            for a_ in side["answer"]:
                lines += wrap(a_, f_a, iw)
            for i, l in enumerate(typed_lines(lines[:3], ans_p)):
                d.text((ix, ay + 36 + i * 44), l, font=f_a, fill=TEXT)
        else:
            d.text((ix, ay + 36), typed(side["answer_none"], ans_p), font=f_i, fill=SOFT)

    # verdict chip
    if ver_a:
        a = ver_a / 8
        v = side["verdict"]
        f_v = font("sans", "b", 44)
        cw = int(tw(f_v, v["text"])) + 56
        cy = PY + PH - 14 - 72
        d.rounded_rectangle((ix, cy, ix + cw, cy + 72), 36, fill=mix(TONE[v["tone"]], a))
        d.text((ix + 28, cy + 10), v["text"], font=f_v, fill=mix(BG, a) if a < 1 else BG)


def take_scene(man, take, n, total, tt):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    ctext(d, 18, "Take %d of %d" % (n, total), font("sans", "s", 36), MUTED)
    params = take_params(tt, take)
    scale = max(take["left"]["tokens"], take["right"]["tokens"])
    draw_pane(d, PX[0], man["left_label"], take["left"], scale, None, params, take)
    draw_pane(d, PX[1], man["right_label"], take["right"], scale, None, params, take)
    footer(d, man)
    return img


def board_scene(sb, t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    ctext(d, 40, sb["heading"], font("sans", "b", 72), mix(TEXT, ease(prog(t, 0, 0.5))))
    f_l, f_n, f_v = font("sans", "s", 46), font("sans", "r", 36), font("sans", "b", 48)
    x_name, x_bar, bar_w = 70, 520, 1020
    for i, r in enumerate(sb["rows"]):
        y = sb.get("y0", 165) + i * sb.get("dy", 235)
        t0 = 0.8 + i * 1.7
        fa = ease(prog(t, t0 - 0.2, 0.4))
        d.text((x_name, y), r["label"], font=f_l, fill=mix(TEXT, fa))
        for j, (name, key, col) in enumerate(((sb["left_name"], "left", (150, 168, 188)), (sb["right_name"], "right", GREEN))):
            by = y + 68 + j * 68
            p = ease(prog(t, t0 + j * 0.25, 1.3))
            d.text((x_name, by + 4), name, font=f_n, fill=mix(SOFT, fa))
            d.rounded_rectangle((x_bar, by, x_bar + bar_w, by + 52), 14, fill=mix(TRACK, fa))
            val = r[key]
            w = max(14, int(bar_w * val / r["max"])) if p > 0 else 0
            cw = int(w * p)
            if cw > 0:
                d.rounded_rectangle((x_bar, by, x_bar + max(cw, 14), by + 52), 14, fill=col)
            s = "{:,.{n}f}".format(val * p, n=r.get("decimals", 0)) + (" " + r["unit"] if r.get("unit") else "")
            if p > 0:
                d.text((x_bar + max(cw, 14) + 18, by - 2), s, font=f_v, fill=TEXT)
    fs = font("sans", "r", 32)
    for k, l in enumerate(sb["small"]):
        ctext(d, 925 + k * 46, l, fs, mix(SOFT, ease(prog(t, 6.0 + k * 0.4, 0.6))))
    return img


def close_scene(man, t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    ctext(d, 400, man["closing"][0], font("sans", "b", 120), mix(TEXT, ease(prog(t, 0, 0.6))))
    ctext(d, 570, man["closing"][1], font("mono", "r", 52), mix(GREEN, ease(prog(t, 0.5, 0.6))))
    return img


# ---------------------------------------------------------------- timeline

def build_timeline(man):
    segs = [("title", TITLE_S, None)]
    total = len(man["takes"])
    for i, tk in enumerate(man["takes"]):
        segs.append(("caption", CAP_S, (i, tk)))
        segs.append(("take", SCREEN_S, (i, tk)))
    if man.get("stopwatch"):
        segs.append(("board", CLOCK_S, man["stopwatch"]))
    segs.append(("board", BOARD_S, man["scoreboard"]))
    segs.append(("close", CLOSE_S, None))
    return segs, total


def locate(segs, t):
    acc = 0.0
    for kind, dur, data in segs:
        if t < acc + dur:
            return kind, t - acc, data
        acc += dur
    kind, dur, data = segs[-1]
    return kind, dur, data


def key_and_draw(man, segs, total, t):
    kind, lt, data = locate(segs, t)
    if kind == "title":
        k = (kind, q(prog(lt, 0, 2.2), 66))
        return k, lambda: title_scene(man, lt)
    if kind == "caption":
        i, tk = data
        k = (kind, i, q(prog(lt, 0, 2.0), 66))
        return k, lambda: caption_scene(man, tk, i + 1, total, lt)
    if kind == "take":
        i, tk = data
        k = (kind, i) + take_params(lt, tk)
        return k, lambda: take_scene(man, tk, i + 1, total, lt)
    if kind == "board":
        k = (kind, data["heading"], q(prog(lt, 0, 7.0), 210))
        return k, lambda: board_scene(data, lt)
    k = (kind, q(prog(lt, 0, 1.2), 36))
    return k, lambda: close_scene(man, lt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=os.path.join(HERE, "manifest.json"))
    ap.add_argument("--out", default="side-by-side.mp4")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--snap", help="comma separated times in seconds; write PNGs to --snapdir and stop")
    ap.add_argument("--snapdir", default=".")
    ap.add_argument("--poster", help="write one PNG frame to this path and stop")
    ap.add_argument("--poster-at", type=float, default=0.0)
    a = ap.parse_args()

    with open(a.manifest) as f:
        man = json.load(f)
    segs, total = build_timeline(man)
    dur = sum(s[1] for s in segs)

    if a.snap or a.poster:
        ts = [(float(x), os.path.join(a.snapdir, "snap_%06.2f.png" % float(x))) for x in a.snap.split(",")] if a.snap else [(a.poster_at, a.poster)]
        for t, path in ts:
            key_and_draw(man, segs, total, t)[1]().save(path)
            print(path)
        return

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
           "-r", str(a.fps), "-i", "-", "-an",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-g", str(a.fps * 2),
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-movflags", "+faststart", a.out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nframes = int(round(dur * a.fps))
    last_key, last_bytes = None, None
    for n in range(nframes):
        key, draw = key_and_draw(man, segs, total, n / a.fps)
        if key != last_key:
            last_bytes = draw().tobytes()
            last_key = key
        p.stdin.write(last_bytes)
    p.stdin.close()
    rc = p.wait()
    if rc:
        sys.exit("ffmpeg failed (%d)" % rc)
    print("wrote %s (%.1f s, %d frames)" % (a.out, dur, nframes))


if __name__ == "__main__":
    main()
