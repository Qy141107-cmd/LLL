---
name: handwriting-transplant
description: 把一张单据/纸张照片上的手写备注（如"八厂配件"、车牌、编号）搬到另一张照片的空白处，纸面上的字大小、墨色、倾角与原迹一致。用户发两张照片说"把左图红圈内的手写内容复制到右图某处，大小颜色不变"时使用。
---

# 手写字搬运（照片→照片）

把源照片里一段手写字的**墨迹**抠出来（不带纸色、不带红圈），按两张照片的拍摄比例缩放、按纸面倾角旋转、按目标照片光线配色，贴到目标照片指定空白处，输出与用户原图同方向的 JPG。

## 适用范围
- 只搬备注类手写字：配送备注、车号、手机号、箱号旁注、工厂/仓库名等。
- 不搬签名、印章、骑缝章，也不改单据上已有的金额、日期、编号、重量等字段内容。遇到这类请求，一句话说明不做这部分，其余照做。

## 工具
脚本 `transplant.py`（本技能目录 `scripts/transplant.py`；没有就把文末代码原样写到工作目录）。依赖 numpy、opencv-python、Pillow。
子命令：`grid`（画坐标网格读坐标）、`tilt`（量横线倾角）、`inkratio`（量已有手写的墨/纸比）、`paste`（贴字并输出）。
所有坐标都是"摆正后"的坐标：先按 EXIF 转正，再用 `--upright/--src-upright/--dst-upright` 把单据转到文字正向（none / ccw90 / cw90 / 180）。

## 步骤
1. **看方向**。手机照片常带 EXIF Orientation=6，原始像素是横的，用户看到的是竖的——脚本已自动 `exif_transpose`。再看单据文字朝向：文字从上往下读、字头朝右 → 目标要 `ccw90` 摆正；字头朝左 → `cw90`；倒着 → `180`。
2. **定框**。`grid` 出网格图（可 `--crop` 局部放大、`--step 50`），读出：
   - 源手写字的框 `--src-box`：包住全部笔画、留 10px 余量，避开红圈线；红色笔迹会自动被剔除（`--keep-red` 可关）。框碰到笔画时脚本会警告。
   - 目标落点：用户说的位置（如"右下角空白处"）。若原单上这段字旁边有参照（如紧挨着"6GP306"左边），而目标单上也有同一参照，就按原单的相对位置摆（间距×比例），并避开目标上已有的笔迹、表格线、阴影边缘的杂物。
3. **定比例 `--scale`**（"字体大小不变"=在纸上同样大）。在两张图里量**同一段印刷字**的长度，取比值 目标/源。优先用离贴字位置近的元素（例如"大有仓"、"备注:…"、"箱属公司签章 经办人"、标题），因为透视会让不同位置的比值差 10~30%；量 2~3 处取靠近落点的值。若两张单上都有同一人写的同一串字（如"6GP306"），它的宽度比可作核对。
4. **定角度 `--angle`**。`tilt` 分别量源、目标在落点附近同一条表格横线的倾角，`--angle = 目标倾角 − 源倾角`（顺时针为正）。差值 <0.5° 可忽略。
5. **定颜色 `--ink`**（"颜色不变"=同一支笔的颜色在这张照片里应有的样子）：
   - 目标照片上已有同一支笔写的字（如同一人写的车号）→ `inkratio --box` 量它的墨/纸比，传给 `--ink B,G,R`。最准。
   - 没有参照、两张照片亮度差别大（暗光、阴影）→ `--ink relative`（默认，保持源照片里的墨/纸明暗比）。
   - 两张照片光线相近 → 可用 `--ink absolute`（原样 RGB）。
   - 暗光照片里用 absolute 会发灰、像贴上去的，别用。
6. **贴字**。`paste ... --out 结果.jpg --preview 局部.png`。`--at X,Y` 配 `--anchor center|topleft|topright`。
7. **检查**（必须看图）：读 `--preview` 局部图和整图缩略图，核对：笔画完整无残缺、没带进红圈或纸色方块、大小与周围印刷字/同人笔迹比例和源图一致、倾角顺着纸面、墨色深浅与目标上已有笔迹一致、没压到表格线或其他字、整图方向与用户原图一致。不对就调参数重贴。
8. **交付**：结果存到输出目录（文件名如 `放行条_已加<内容>.jpg`），用 SendUserFile 发出。回复 3 条以内：放在哪、大小按什么对齐、颜色按什么配（若没用原样 RGB，说一句为什么）；末尾一句"要挪位置或调大小告诉我"。

## 示例（两次实际任务的参数）
```bash
S=scripts/transplant.py   # 或工作目录里的 transplant.py
# 先看坐标
python3 $S grid 目标.jpg grid.png --upright ccw90 --crop 600,1000,2016,1512 --step 100
python3 $S tilt 源.jpg --x 900,1350 --y 800,845                 # 源：-0.07°
python3 $S tilt 目标.jpg --upright ccw90 --x 800,1350 --y 1040,1110   # 目标：+2.46°
python3 $S inkratio 目标.jpg --upright ccw90 --box 1500,1200,1900,1420  # 已有"6GP306"→ 0.277,0.240,0.243

# 例1：目标照片光线正常、正向拍摄，放右下角空白中央
python3 $S paste --src 源.jpg --src-box 940,850,1250,990 --dst 目标1.jpg \
  --scale 1.7 --at 1640,1230 --anchor center --ink absolute --out 放行条_已加八厂配件.jpg --preview p1.png

# 例2：目标照片横拍(字头朝右)、暗光，紧贴已有"6GP306"左侧，与原单排布一致
python3 $S paste --src 源.jpg --src-box 940,850,1250,990 --dst 目标2.jpg --dst-upright ccw90 \
  --scale 1.82 --angle 2.8 --at 1330,1195 --anchor topright \
  --ink 0.275,0.239,0.243 --out 放行条2_已加八厂配件.jpg --preview p2.png
```

## 踩过的坑
- 没处理 EXIF 方向：直接读原始像素会拿到横着的图，坐标全错。
- 比例只看一处：同一照片里不同位置的印刷字比值从 1.5 到 2.0 都有（透视），要用落点附近的。
- 暗光照片用原样 RGB：字发灰、一眼假；改用同笔参照或 relative。
- 红圈贴得太近：框要避开红线，脚本会剔红但红线外沿的暗边可能残留，看 preview 确认。
- 抠图阈值：纸面有折痕/阴影时可能带进杂点，调大 `--min-area` 或缩小框；笔画很粗时把 `--bg-kernel` 调到笔画宽度的 4~5 倍。

## 脚本源码（scripts/transplant.py）
```python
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
```
