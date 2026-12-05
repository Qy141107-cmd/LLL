#!/usr/bin/env python3
"""把一张单据照片上的手写字搬到另一张单据照片上（只搬墨迹，不带纸色/红圈）。

坐标一律是"摆正后"的坐标：先按 EXIF 转正，再按 --*-upright 把单据转到文字正向。
子命令：
  grid     画坐标网格，帮你读出框选坐标
  tilt     量单据上一条横线的倾角（顺时针为正，单位度）
  inkratio 量目标照片里已有手写字的 墨色/纸色 比（同一支笔时用来配色）
  paste    抠字 → 缩放 → 旋转 → 按指定配色贴到目标 → 转回原方向保存
"""
import argparse, sys
import numpy as np, cv2
from PIL import Image, ImageOps

ROT = {"none": None, "ccw90": cv2.ROTATE_90_COUNTERCLOCKWISE,
       "cw90": cv2.ROTATE_90_CLOCKWISE, "180": cv2.ROTATE_180}
INV = {"none": None, "ccw90": cv2.ROTATE_90_CLOCKWISE,
       "cw90": cv2.ROTATE_90_COUNTERCLOCKWISE, "180": cv2.ROTATE_180}


def load(path, upright="none"):
    """读图并按 EXIF 转正（手机照片常带 Orientation=6），再转到单据正向。返回 BGR float32。"""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    a = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)
    if ROT[upright] is not None:
        a = cv2.rotate(a, ROT[upright])
    return a.astype(np.float32)


def box(s):
    v = [int(float(t)) for t in s.split(",")]
    if len(v) != 4:
        raise argparse.ArgumentTypeError("框格式 x0,y0,x1,y1")
    return v


def paper_bg(img, k):
    """闭运算抹掉细笔画得到纸面底色估计。k 要比笔画宽几倍。"""
    bg = cv2.morphologyEx(img, cv2.MORPH_CLOSE,
                          cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    return cv2.GaussianBlur(bg, (0, 0), max(1, k / 5))


def ink_stats(crop, k):
    bg = paper_bg(crop, k)
    diff = (bg - crop).mean(axis=2)
    dark = diff > np.percentile(diff, 99.5) * 0.8
    K = np.median(crop[dark], axis=0)           # 墨色 BGR
    P = np.median(bg[dark], axis=0)             # 墨迹处纸色 BGR
    return bg, diff, K, P


# ---------------------------------------------------------------- grid
def cmd_grid(a):
    img = load(a.image, a.upright).astype(np.uint8)
    h, w = img.shape[:2]
    if a.crop:
        x0, y0, x1, y1 = a.crop
    else:
        x0, y0, x1, y1 = 0, 0, w, h
    sub = img[y0:y1, x0:x1].copy()
    for x in range((x0 // a.step + 1) * a.step, x1, a.step):
        cv2.line(sub, (x - x0, 0), (x - x0, sub.shape[0]), (0, 0, 255), 1)
        cv2.putText(sub, str(x), (x - x0 + 3, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    for y in range((y0 // a.step + 1) * a.step, y1, a.step):
        cv2.line(sub, (0, y - y0), (sub.shape[1], y - y0), (255, 0, 0), 1)
        cv2.putText(sub, str(y), (3, y - y0 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
    f = min(1.0, a.max_side / max(sub.shape[:2]))
    if f < 1:
        sub = cv2.resize(sub, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    cv2.imwrite(a.out, sub)
    print(f"saved {a.out}  upright size {w}x{h}")


# ---------------------------------------------------------------- tilt
def cmd_tilt(a):
    img = load(a.image, a.upright)
    x0, x1 = a.x
    y0, y1 = a.y
    xs = np.linspace(x0, x1, 9).astype(int)
    ys = []
    for x in xs:
        col = img[y0:y1, max(0, x - 2):x + 3].mean(axis=(1, 2))
        ys.append(y0 + int(np.argmin(col)))
    m, _ = np.polyfit(xs, ys, 1)
    print("points", list(zip(xs.tolist(), ys)))
    print(f"tilt {np.degrees(np.arctan(m)):+.2f} deg (正=往右下斜/顺时针)")


# ---------------------------------------------------------------- inkratio
def cmd_inkratio(a):
    img = load(a.image, a.upright)
    x0, y0, x1, y1 = a.box
    _, _, K, P = ink_stats(img[y0:y1, x0:x1], a.bg_kernel)
    T = K / np.maximum(P, 1)
    print("ink RGB", K[::-1].round(1).tolist(), "paper RGB", P[::-1].round(1).tolist())
    print("ratio(BGR) " + ",".join(f"{t:.3f}" for t in T))


# ---------------------------------------------------------------- paste
def extract_alpha(src, b, k, keep_red, red_thr, min_area):
    x0, y0, x1, y1 = b
    crop = src[y0:y1, x0:x1]
    bg, diff, K, P = ink_stats(crop, k)
    denom = (bg - K[None, None, :]).mean(axis=2)
    alpha = np.clip(diff / np.maximum(denom, 1), 0, 1)
    if not keep_red:   # 去掉红笔圈、红色标注
        B, G, R = crop[..., 0], crop[..., 1], crop[..., 2]
        alpha[(R - (B + G) / 2) > red_thr] = 0
    alpha = np.clip((alpha - 0.12) / 0.88, 0, 1)      # 压掉纸面噪点
    m = (alpha > 0.25).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= min_area
    mask = cv2.dilate(keep[lab].astype(np.uint8), np.ones((5, 5), np.uint8))
    alpha *= mask
    ys, xs = np.where(alpha > 0.2)
    if len(xs) == 0:
        sys.exit("框里没抠到墨迹：检查 --src-box 或调小 --bg-kernel")
    touch = xs.min() < 2 or ys.min() < 2 or xs.max() > alpha.shape[1] - 3 or ys.max() > alpha.shape[0] - 3
    if touch:
        print("警告：墨迹碰到框边，可能被截断，框再放大一点", file=sys.stderr)
    alpha = alpha[max(0, ys.min() - 4):ys.max() + 5, max(0, xs.min() - 4):xs.max() + 5]
    return alpha, K, P


def cmd_paste(a):
    src = load(a.src, a.src_upright)
    dst = load(a.dst, a.dst_upright)
    alpha, K, P = extract_alpha(src, a.src_box, a.bg_kernel, a.keep_red, a.red_thr, a.min_area)
    print(f"source ink RGB {K[::-1].round(0).tolist()} paper RGB {P[::-1].round(0).tolist()} "
          f"glyph {alpha.shape[1]}x{alpha.shape[0]}")

    al = cv2.resize(alpha, None, fx=a.scale, fy=a.scale, interpolation=cv2.INTER_CUBIC)
    if abs(a.angle) > 0.01:
        pad = int(0.15 * max(al.shape))
        al = cv2.copyMakeBorder(al, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
        H, W = al.shape
        M = cv2.getRotationMatrix2D((W / 2, H / 2), -a.angle, 1.0)   # cv2 正角=逆时针
        al = cv2.warpAffine(al, M, (W, H), flags=cv2.INTER_CUBIC)
    al = np.clip(al, 0, 1)
    ys, xs = np.where(al > 0.05)
    al = al[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = al.shape

    X, Y = a.at
    x0 = {"topleft": X, "topright": X - w, "center": X - w // 2}[a.anchor]
    y0 = {"topleft": Y, "topright": Y, "center": Y - h // 2}[a.anchor]
    Hd, Wd = dst.shape[:2]
    if x0 < 0 or y0 < 0 or x0 + w > Wd or y0 + h > Hd:
        sys.exit(f"贴图超出画面：({x0},{y0})-({x0+w},{y0+h}) 画面 {Wd}x{Hd}")
    roi = dst[y0:y0 + h, x0:x0 + w]
    A = al[..., None]

    if a.ink == "absolute":                      # 原样 RGB（两张照片光线接近时）
        roi[:] = roi * (1 - A) + K[None, None, :] * A
    else:
        if a.ink == "relative":                  # 保持源照片里 墨/纸 明暗比
            T = K / np.maximum(P, 1)
        else:                                    # 指定比值（来自 inkratio，同一支笔）
            T = np.array([float(t) for t in a.ink.split(",")], np.float32)
        roi[:] = roi * (1 - A * (1 - T[None, None, :]))
    print(f"placed upright box ({x0},{y0})-({x0+w},{y0+h}), glyph {w}x{h}")

    out = np.clip(dst, 0, 255).astype(np.uint8)
    if a.preview:
        m = int(0.5 * max(w, h))
        cv2.imwrite(a.preview, out[max(0, y0 - m):y0 + h + m, max(0, x0 - m):x0 + w + m])
    if INV[a.dst_upright] is not None:
        out = cv2.rotate(out, INV[a.dst_upright])
    # 输出按显示方向存像素，不带 EXIF 方向标记
    Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB)).save(a.out, quality=95, subsampling=0)
    print(f"saved {a.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    ups = list(ROT)

    g = sp.add_parser("grid"); g.add_argument("image"); g.add_argument("out")
    g.add_argument("--upright", choices=ups, default="none")
    g.add_argument("--crop", type=box); g.add_argument("--step", type=int, default=100)
    g.add_argument("--max-side", type=int, default=1600)

    t = sp.add_parser("tilt"); t.add_argument("image")
    t.add_argument("--upright", choices=ups, default="none")
    t.add_argument("--x", type=lambda s: [int(v) for v in s.split(",")], required=True, help="x0,x1")
    t.add_argument("--y", type=lambda s: [int(v) for v in s.split(",")], required=True, help="y0,y1 线所在的窄带")

    r = sp.add_parser("inkratio"); r.add_argument("image")
    r.add_argument("--upright", choices=ups, default="none")
    r.add_argument("--box", type=box, required=True); r.add_argument("--bg-kernel", type=int, default=21)

    q = sp.add_parser("paste")
    q.add_argument("--src", required=True); q.add_argument("--src-box", type=box, required=True)
    q.add_argument("--src-upright", choices=ups, default="none")
    q.add_argument("--dst", required=True); q.add_argument("--dst-upright", choices=ups, default="none")
    q.add_argument("--scale", type=float, required=True, help="目标/源 的同一印刷字尺寸比")
    q.add_argument("--angle", type=float, default=0.0, help="额外顺时针旋转（度）= 目标倾角 − 源倾角")
    q.add_argument("--at", type=lambda s: [int(v) for v in s.split(",")], required=True, help="X,Y")
    q.add_argument("--anchor", choices=["topleft", "topright", "center"], default="center")
    q.add_argument("--ink", default="relative", help="relative | absolute | 比值B,G,R（inkratio 给出）")
    q.add_argument("--bg-kernel", type=int, default=15)
    q.add_argument("--keep-red", action="store_true"); q.add_argument("--red-thr", type=float, default=40)
    q.add_argument("--min-area", type=int, default=25)
    q.add_argument("--out", required=True); q.add_argument("--preview")

    a = p.parse_args()
    {"grid": cmd_grid, "tilt": cmd_tilt, "inkratio": cmd_inkratio, "paste": cmd_paste}[a.cmd](a)


if __name__ == "__main__":
    main()
