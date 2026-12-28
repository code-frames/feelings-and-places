"""blender -b --factory-startup --python make.py -- scene.json [--still]
Reads one scene (what happened, which feelings, which place) and writes out/<name>/film.mp4 and still.png. Uses only Blender.
With a .vrm file in place of scene.json it draws a sheet of all feelings of that character."""
import bpy, json, math, os, struct, sys, time, zlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'feelings')); sys.dont_write_bytecode = True
import character as C
FPS, HOLD, W, H = 24, 3, 1920, 1080                                       # 24 pictures a second, a new drawing on every third: 8 drawings a second
FEEL = json.load(open(HERE + '/feelings/feelings.json', encoding='utf8')); PLACES = json.load(open(HERE + '/places/places.json', encoding='utf8'))
FRAMING = dict(full=(None, .17, 1.00, 0), mid=(1.24, .24, 1.10, 1.2), waist=(.94, .28, 1.20, 1.4), bust=(.66, .38, 1.42, 2.8))   # metres seen, height of the eyes, zoom of the place, its blur


# ---------------------------------------------------------------- pictures
def load(p):
    i = bpy.data.images.load(p, check_existing=False); a = np.empty(i.size[0] * i.size[1] * 4, np.float32); i.pixels.foreach_get(a); a = a.reshape(i.size[1], i.size[0], 4)[::-1].copy(); bpy.data.images.remove(i); return a
def save(p, a):
    a = (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8); h, w, c = a.shape; raw = np.zeros((h, w * c + 1), np.uint8); raw[:, 1:] = a.reshape(h, -1); k = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    open(p, 'wb').write(b'\x89PNG\r\n\x1a\n' + k(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, {3: 2, 4: 6}[c], 0, 0, 0)) + k(b'IDAT', zlib.compress(raw.tobytes(), 1)) + k(b'IEND', b''))
def blur(a, s):
    if s <= 0: return a
    r = max(1, int(round(s * .9)))
    for _ in range(3):
        for ax in (0, 1):
            q = np.concatenate([np.repeat(a.take([0], ax), r + 1, ax), a, np.repeat(a.take([-1], ax), r, ax)], ax).cumsum(ax, dtype=np.float64); n = a.shape[ax]; a = ((q.take(range(2 * r + 1, 2 * r + 1 + n), ax) - q.take(range(n), ax)) / (2 * r + 1)).astype(np.float32)
    return a


# ---------------------------------------------------------------- acting
ease = lambda a, b, t: (lambda x: x * x * (3 - 2 * x))(max(0., min(1., (t - a) / (b - a))))
WHEN = dict(BRW=(.00, .18), EYE=(.05, .24), MTH=(.10, .32), head=(.08, .48), chest=(.10, .54), arms=(.10, .72), skin=(.30, 1.1))      # brows first, then eyes, mouth, head, hands
def lift(t): return -.14 * math.sin(math.pi * t / .12) if t < .12 else ease(.12, .40, t) * (1 + .18 * math.sin(math.pi * max(0., min(1., (t - .28) / .46))))      # shoulders: a small dip, past the goal, rest
def get(n):
    if n not in FEEL['feelings']: raise SystemExit(f'No feeling called "{n}". There are: ' + ', '.join(FEEL['feelings']))
    return FEEL['feelings'][n]
LOOK = dict(us=(0, 0, 0, 0, 0), down=(9, 0, 0, 0, -.8), up=(-9, 0, 0, 0, .7), left=(0, -2, -12, -.8, 0), right=(0, 2, 12, .8, 0))      # head: down, tilt, turn; eyes: sideways, up. Left and right of the picture
def arm(n): return FEEL['arms'][n]
def pose(ch, plan, t, turn, calm=False):
    """the character t seconds into the scene"""
    i = max(k for k, q in enumerate(plan) if q['at'] <= t + 1e-6); b = plan[i]; a = plan[i - 1] if i else dict(feel='neutral', arms='rest', at=-9); A, B = get(a['feel']), get(b['feel']); u = (t - b['at']) * B.get('fast', 1.) + (9 if i == 0 and calm else 0)
    if i == 0 and not calm: u = t * B.get('fast', 1.) - .12 if B is not get('neutral') else 9
    g = lambda k: ease(*WHEN[k], u); m = lambda p, q, w: [x * (1 - w) + y * w for x, y in zip(p, q)]; F = {}
    for n in {**A['face'], **B['face']}: w = g(n[:3]); F[n] = A['face'].get(n, 0) * (1 - w) + B['face'].get(n, 0) * w
    shut = max([F.get(n, 0) for n in ('EYE_Close', 'EYE_Joy', 'EYE_Close_L', 'EYE_Close_R', 'EYE_Joy_L', 'EYE_Joy_R')] + [0]); bl = 0.
    if B.get('fast', 1.) <= 1.3 and .04 < u < .17: bl = 1.                   # a change of feeling comes with a blink, a fright does not
    if u > 1.2 and B.get('fast', 1.) <= 1.3 and (t * .37 + .13) % 1 < .045 and not any(0 < q['at'] - t < .6 for q in plan): bl = 1.
    if shut < .3 and bl: F['EYE_Close'] = 1.; F = {k: (v if not k.startswith('EYE') or k == 'EYE_Close' else 0) for k, v in F.items()}
    sw = lift(max(0, u)); sh = [x * (1 - sw) + y * sw for x, y in zip(A['shoulders'], B['shoulders'])]; hd = m(A['head'], B['head'], g('head')); cs = m(A['chest'], B['chest'], g('chest')); br = math.sin(t * 2 * math.pi / 3.4); shake = B.get('shake', 0) * math.sin(t * 2 * math.pi * 4) * min(1, max(0, u))
    if B.get('life') == 'sob': shake += 1.6 * max(0, math.sin(t * 2 * math.pi * 1.1)) * min(1, max(0, u))
    sh = [q + .9 * br + shake for q in sh]; hd = [hd[0] + .5 * math.sin(t * 1.3 + 1) + shake * .4, hd[1] + .6 * math.sin(t * .9), hd[2] + .7 * math.sin(t * .7 + 2)]; look = m(A.get('look', [0, 0]), B.get('look', [0, 0]), g('EYE')); k = g('arms'); R = {}; FI = {}
    la, lb = LOOK[a.get('look', 'us')], LOOK[b.get('look', 'us')]; hd = [p + q for p, q in zip(hd, m(la[:3], lb[:3], g('head')))]; look = [max(-1., min(1., p + q)) for p, q in zip(look, m(la[3:], lb[3:], g('EYE')))]
    v = ease(1.3, 1.65, u) * (B is not get('neutral')); e = B.get('again', [2, -3, 3]); hd = [p + v * q for p, q in zip(hd, e)]; sh = [q - 2.5 * math.sin(math.pi * v) for q in sh]      # in a long hold the head moves once more
    for s, j in (('left', 0), ('right', 1)):
        p, q = arm(a.get('arms') or A['arms'])[j], arm(b.get('arms') or B['arms'])[j]; w = m(p['wrist'], q['wrist'], k); far = math.dist(p['wrist'], q['wrist']); w[1] += .16 * math.sin(math.pi * k) * min(1, far); turnover = max(0., -float(C.unit(p['fingers']) @ C.unit(q['fingers']))) * math.sin(math.pi * k); w[2] += .012 * br + .004 * shake
        if q.get('wave'): w[0] += .07 * math.sin(t * 2 * math.pi * 1.6) * k
        R[s] = (w, [x + y * turnover for x, y in zip(m(p['fingers'], q['fingers'], k), (.25, .9, 0))], m(p['palm'], q['palm'], k), m(p.get('elbow', [.62, -.12, -.78]), q.get('elbow', [.62, -.12, -.78]), k)); X, Y = FEEL['hands'][p['hand']], FEEL['hands'][q['hand']]; FI[s] = {n: m(X[n], Y[n], k) for n in X}
    c = lambda f: C.rx(cs[0] * f) @ C.ry(cs[1] * f) @ C.rz(cs[2] * f); back = turn * .55; upper = 'upperChest' in ch.b; T = dict(spine=c(.4), chest=c(.6) @ C.rx(-.5 * br) if 'chest' in ch.b else np.eye(3))
    T['neck'] = C.rz((hd[2] + back) * .4 - cs[2] * .6) @ C.ry(hd[1] * .35 - cs[1] * .6) @ C.rx(hd[0] * .35 - cs[0] * .5); T['head'] = C.rz((hd[2] + back) * .6) @ C.ry(hd[1] * .65) @ C.rx(hd[0] * .65 - cs[0] * .3)
    T['leftShoulder'], T['rightShoulder'] = C.rz(sh[2] * .5) @ C.ry(-sh[0] * .9), C.rz(-sh[3] * .5) @ C.ry(sh[1] * .9)
    if 'neck' not in ch.b: T['head'] = T['neck'] @ T['head']
    low = max(0., -look[1]); F['EYE_Surprised'] = F.get('EYE_Surprised', 0) * (1 - .6 * low); wide = 1.2 * low + 1.4 * F['EYE_Surprised']      # small pupils that look down seem to squint: larger, and a little apart
    for q, sd in (('leftEye', 1), ('rightEye', -1)): T[q] = C.rz(look[0] * 9 - (hd[2] - turn * .1) * .10 + sd * wide) @ C.rx(-look[1] * (5 if look[1] < 0 else 7))
    if 'leftEye' not in ch.b: F.update(LOOK_Left=max(0., look[0]), LOOK_Right=max(0., -look[0]), LOOK_Up=max(0., look[1]), LOOK_Down=max(0., -look[1]))      # eyes without bones look with shapes
    ch.solve(T, R, FI); return F, A.get('blush', 0) * (1 - g('skin')) + B.get('blush', 0) * g('skin'), B.get('tear', 0) * ease(.5, 1.8, u), g


# ---------------------------------------------------------------- weather and things in the air
def stamp(a, x, y, rx, ry, ang, col, al, soft=1.):
    R = int(max(rx, ry) + 3); x0, x1, y0, y1 = int(x) - R, int(x) + R + 1, int(y) - R, int(y) + R + 1
    if x1 <= 0 or y1 <= 0 or x0 >= W or y0 >= H: return
    X0, X1, Y0, Y1 = max(0, x0), min(W, x1), max(0, y0), min(H, y1); yy, xx = np.mgrid[Y0:Y1, X0:X1].astype(np.float32); c, s = math.cos(ang), math.sin(ang); u, v = (xx - x) * c + (yy - y) * s, -(xx - x) * s + (yy - y) * c
    d = np.sqrt((u / rx) ** 2 + (v / ry) ** 2); m = np.clip((1 - d) * min(rx, ry) / soft + .5, 0, 1) * al; q = a[Y0:Y1, X0:X1]; na = m + q[..., 3] * (1 - m); q[..., :3] = np.where(na[..., None] > 1e-5, (np.array(col) * m[..., None] + q[..., :3] * (q[..., 3] * (1 - m))[..., None]) / np.maximum(na, 1e-5)[..., None], 0); q[..., 3] = na
AIR = {'none': None, 'rain': (420, [(.78, .84, 1.)]), 'snow': (120, [(1, 1, 1)]), 'petals': (34, [(1., .80, .87), (1., .90, .94), (.98, .70, .80)]), 'leaves': (26, [(.86, .62, .28), (.74, .74, .36), (.80, .44, .24)]), 'dust': (60, [(1., .92, .72)]), 'fireflies': (34, [(1., .94, .62)])}
def air(kind, f, n, face=(0, 0, 1), seed=5):
    """picture f of a loop of n"""
    a = np.zeros((H, W, 4), np.float32); N, cols = AIR[kind]; R = np.random.default_rng(seed); u = f / n
    for i in range(N):
        d, x, y, p, c = R.random(), R.random(), R.random(), R.random(), cols[R.integers(len(cols))]; big = .5 + 1.4 * d ** 3
        if kind == 'rain': v = 4 + int(4 * d); yy = (y + u * v) % 1 * 1.2 - .1; X = x * W * 1.1 - yy * 60; stamp(a, X, yy * H, 20 + 34 * d, .8 + .7 * d, math.radians(93.5), c, (.28 + .34 * d) * (math.hypot(X - face[0], yy * H - face[1]) > face[2]))
        elif kind == 'snow': yy = (y + u) % 1 * 1.1 - .05; stamp(a, x * W + 26 * math.sin(2 * math.pi * (u + p)), yy * H, 3 * big + 1, 3 * big + 1, 0, c, .85, 1.5 + 2 * d)
        elif kind in ('petals', 'leaves'): yy = (y + u) % 1 * 1.2 - .1; stamp(a, ((x + yy * .35 + .02 * math.sin(2 * math.pi * (u + p))) % 1.1 - .05) * W, yy * H, 9 * big, 9 * big * (.25 + .4 * abs(math.sin(2 * math.pi * (u + p)))), 2 * math.pi * (u + p), c, .9, 1 + 5 * d ** 6)
        else: k = .5 + .5 * math.sin(2 * math.pi * (u + p)); r = (2.2 if kind == 'dust' else 3.4) * (.6 + d); X, Y = x * W + 22 * math.sin(2 * math.pi * (u + p)), y * H + 16 * math.cos(2 * math.pi * (u + p)); stamp(a, X, Y, r * 4, r * 4, 0, c, .10 * k, r * 4); stamp(a, X, Y, r, r, 0, c, (.35 if kind == 'dust' else .95) * k, 1.6)
    return a


# ---------------------------------------------------------------- the scene
def sheet(vrm, out, only=None, light='day', turn=12, close=False):
    """every feeling of this character on one page"""
    ch = C.Character(vrm, PLACES['lights'][light]); names = only or list(FEEL['feelings']); w, h = 384, 432; hi = (.42 if close else .92) * ch.tall / 1.38; ch.camera(hi, .5, .5 if close else .36, turn, w * 2, h * 2); cols = 5
    for d, _ in ch.pens: d.radius *= 1.7
    rows = -(-len(names) // cols); page = np.ones((rows * h, cols * w, 3), np.float32) * np.array(C.hexc('#f5ead8'), np.float32); os.makedirs(out, exist_ok=True)
    m = bpy.data.materials.new('label'); m.use_nodes = True; m.node_tree.nodes.clear(); e = m.node_tree.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = (.05, .03, .03, 1); o = m.node_tree.nodes.new('ShaderNodeOutputMaterial'); m.node_tree.links.new(e.outputs[0], o.inputs[0])
    tx = bpy.data.curves.new('label', 'FONT'); tx.materials.append(m); to = bpy.data.objects.new('label', tx); ch.sc.collection.objects.link(to); to.parent = ch.cam; to.lineart.usage = 'EXCLUDE'; tx.size = .055 * hi; to.location = (-hi * w / h * .46, hi * .44, -1)
    for i, n in enumerate(names):
        tx.body = n; plan = [dict(feel=n, at=0.)]; ch.tail = None
        for k in range(8): F, b, t, _ = pose(ch, plan, .9 + k / 8, turn, calm=True); ch.swing(1 / 8, (.2, 0, 0))
        ch.apply(); ch.face(F, b, t); p = f'{out}/_{i}.png'; ch.draw(p); a = load(p); os.remove(p); a[..., :3] *= a[..., 3:]; a = a.reshape(h, 2, w, 2, 4).mean((1, 3)); y, x = i // cols * h, i % cols * w; page[y:y + h, x:x + w] = page[y:y + h, x:x + w] * (1 - a[..., 3:]) + a[..., :3]
    save(out + '/feelings_sheet.png', page); print('DONE', out + '/feelings_sheet.png')


def find(p, base):
    for q in (p, os.path.join(base, p), os.path.join(os.getcwd(), p)):
        if p and os.path.isfile(q): return os.path.abspath(q)
def main():
    T0 = time.time(); av = sys.argv[sys.argv.index('--') + 1:]; sp = os.path.abspath(av[0]); base = os.path.dirname(sp); base = os.path.dirname(base) if os.path.basename(base).lower() == 'scenes' else base
    if sp.lower().endswith('.vrm'): return sheet(sp, os.path.join(base, 'out'), [q for q in av[1:] if q in FEEL['feelings']] or None, close='--close' in av)
    S = json.load(open(sp, encoding='utf8')); still = '--still' in av
    vrm = find(S.get('character', ''), base) or next(iter(sorted((os.path.join(d, f) for d in (base, os.getcwd()) for f in os.listdir(d) if f.lower().endswith('.vrm')), key=lambda p: (os.path.basename(p).lower() == 'example-character.vrm', p))), None)   # the user's own character comes before the example
    if not vrm: raise SystemExit('No character found. Put your .vrm file in the project folder.')
    pn = S.get('place', 'rooftop'); own = find(pn, base) if pn not in PLACES['places'] else None
    if pn not in PLACES['places'] and not own: raise SystemExit(f'No place called "{pn}". There are: ' + ', '.join(PLACES['places']) + '. Or give the path of your own picture.')
    PL = dict(light=S.get('light', 'day'), air='none', file=own) if own else {**PLACES['places'][pn], 'file': f'{HERE}/places/{pn}.jpg'}
    if PL['light'] not in PLACES['lights']: raise SystemExit('No light called "%s". There are: %s' % (PL['light'], ', '.join(PLACES['lights'])))
    L = PLACES['lights'][PL['light']]; aw = S.get('air', PL['air'])
    if aw not in AIR: raise SystemExit(f'No air called "{aw}". There are: ' + ', '.join(AIR))
    if PL.get('indoor') and aw not in ('none', 'dust', 'fireflies'): raise SystemExit(f'"{pn}" is indoors, so {aw} would fall inside the room. Use an outdoor place: ' + ', '.join(q for q, v in PLACES['places'].items() if not v.get('indoor')))
    wet = aw in ('rain', 'snow') and PL['light'] not in ('night', 'lamp') and not own; L = PLACES['lights']['grey'] if wet else L      # rain does not fall from a blue sky
    fr = S.get('framing', 'waist'); side = S.get('side', PL.get('side', 'right'))
    if fr not in FRAMING or side not in ('left', 'right', 'middle'): raise SystemExit('framing is one of ' + ', '.join(FRAMING) + '; side is left, right or middle')
    plan = []; t = 0.
    for q in S['feelings']:
        q = dict(q) if isinstance(q, dict) else dict(feel=q); get(q['feel']); q['at'] = t; q.setdefault('seconds', 1.6)
        if q.get('arms') and q['arms'] not in FEEL['arms']: raise SystemExit(f'No arms called "{q["arms"]}". There are: ' + ', '.join(FEEL['arms']))
        if q.get('look', 'us') not in LOOK: raise SystemExit('look is one of ' + ', '.join(LOOK))
        t += q['seconds']; plan.append(q)
    n = max(1, round(t * FPS / HOLD)); out = os.path.join(base, 'out', S.get('name') or os.path.splitext(os.path.basename(sp))[0]); wk = os.path.join(out, 'drawings'); os.makedirs(wk, exist_ok=True)
    for f in os.listdir(wk):
        if f.endswith('.png') and f[:2] in ('d_', 'a_'): os.remove(os.path.join(wk, f))
    ch = C.Character(vrm, L); hi, ey, zoom, bl = FRAMING[fr]; hi = hi * ch.tall / 1.38 if hi else ch.tall * 1.40; x = dict(right=.66, left=.34, middle=.5)[side]; turn = S.get('turn', 14 if side == 'right' else -14 if side == 'left' else 8); ch.camera(hi, x, ey, turn, W, H); tl = T0L = time.time()
    peak = min(n - 1, int((plan[S.get('still', len(plan) - 1)]['at'] + min(.9, plan[S.get('still', len(plan) - 1)]['seconds'] * .75)) * FPS / HOLD)); wind = np.array(S.get('wind', PL.get('wind', [.25, 0, 0])), float)
    for i in range(-6, n):                                                 # six silent drawings first, so hair and cloth have settled
        F, bs, te, _ = pose(ch, plan, max(0, i) * HOLD / FPS, turn); tt = i * HOLD / FPS; ch.swing(HOLD / FPS, wind * (1 + .7 * math.sin(tt * 1.9) + .3 * math.sin(tt * 4.3)))
        if i < 0 or (still and i != peak): continue
        ch.apply(); ch.face(F, bs, te); ch.draw(f'{wk}/d_{i:04d}.png')
    # shadow on the floor, and the air of the place over the drawing
    airc = np.array(C.hexc(L['air']), np.float32); floor = H * ey + (ch.eye[2] - min(ch.P0[ch.b[k]][2] for k in ch.b if 'Foot' in k or 'Toes' in k)) / hi * H if 'leftFoot' in ch.b else 2 * H; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); g = L['air_k'] * (.5 + .9 * np.clip(yy / H, 0, 1))[..., None]
    sh = np.zeros((H, W), np.float32)
    if floor < H + 20:
        r = .30 / hi * H; X = x * W
        for k, q, z in ((.55, 1., .13), (.35, 1.7, .20)): sh = np.maximum(sh, k * np.exp(-(((xx - X) / (r * q)) ** 2 + ((yy - floor + 8) / (r * z)) ** 2) ** 1.2))
    dark = np.array(C.hexc(L['shade_hair']), np.float32) * .35
    for i in range(n):
        p = f'{wk}/d_{i:04d}.png'
        if not os.path.exists(p): continue
        a = load(p); al = a[..., 3:4]; c = a[..., :3] * (1 - g) + airc * g; o = al + sh[..., None] * (1 - al); rgb = (c * al + dark * (sh[..., None] * (1 - al))) / np.maximum(o, 1e-4); save(p, np.concatenate([rgb, o], -1))
    bg = load(PL['file'])[..., :3]; h, w = bg.shape[:2]; k = min(w / W, h / H); cw, chh = int(W * k), int(H * k); yo = int((h - chh) * .5); xo = (w - cw) // 2; bg = blur(bg[yo:yo + chh, xo:xo + cw], bl * k)
    if wet: y = (bg @ np.array([.3, .59, .11], np.float32))[..., None]; bg = ((bg * .20 + y * .80 - .5) * .72 + .5) * np.array([.66, .71, .78], np.float32)
    save(f'{wk}/a_place.png', bg); loop = 48
    if aw != 'none':
        for f in (range(loop) if not still else [peak * HOLD % loop]): save(f'{wk}/a_air_{f:03d}.png', air(aw, f, loop, (x * W, ey * H, .13 / hi * H)))
    film(out, wk, n, zoom, x, ey, aw, loop, peak, still, S.get('push', .035), L, k)
    if not still:                                                          # sixteen moments on one page, to check the movement at a glance
        N = [min(n - 1, int(i * n / 16)) for i in range(16)]; w, h = W // 4, H // 4; b = load(f'{wk}/a_place.png'); b = b[np.arange(h) * b.shape[0] // h][:, np.arange(w) * b.shape[1] // w]; pg = np.zeros((h * 4, w * 4, 3), np.float32)
        for i, q in enumerate(N): a = load(f'{wk}/d_{q:04d}.png'); a[..., :3] *= a[..., 3:]; a = a.reshape(h, 4, w, 4, 4).mean((1, 3)); pg[i // 4 * h:i // 4 * h + h, i % 4 * w:i % 4 * w + w] = b[..., :3] * (1 - a[..., 3:]) + a[..., :3]
        save(os.path.join(out, 'check.png'), pg)
        if not S.get('keep_drawings'): bpy.context.window.scene = ch.sc; [os.remove(os.path.join(wk, f)) for f in os.listdir(wk) if f[:2] in ('d_', 'a_')]; os.rmdir(wk) if not os.listdir(wk) else None
    print('DONE', os.path.join(out, 'still.png' if still else 'film.mp4'), '| %.1f seconds of film, %d drawings, made in %.0f s' % (n * HOLD / FPS, 1 if still else n, time.time() - T0))


def film(out, wk, n, zoom, x, ey, aw, loop, peak, still, push, L, k):
    """lay the pictures over each other in Blender's own film editor and write the mp4"""
    s = bpy.data.scenes.new('film'); bpy.context.window.scene = s if bpy.context.window else s; R = s.render; R.resolution_x, R.resolution_y, R.resolution_percentage, R.fps = W, H, 100, FPS; s.frame_start, s.frame_end = 1, n * HOLD; s.view_settings.view_transform = 'Standard'; s.sequencer_colorspace_settings.name = 'sRGB'
    ed = s.sequence_editor_create(); st = ed.strips; end = n * HOLD
    def strip(name, files, ch, over):
        q = st.new_image(name, files[0], ch, 1)
        for f in files[1:]: q.elements.append(os.path.basename(f))
        if len(files) == 1: q.frame_final_duration = end
        q.blend_type = 'ALPHA_OVER' if over else 'REPLACE'; q.transform.filter = 'BILINEAR'; return q
    def move(q, z0, z1, cx, cy):                                           # grow around one point of the picture
        for f, z in ((1, z0), (end, z1)):
            q.transform.scale_x = q.transform.scale_y = z; q.transform.offset_x = (z - 1 if q is not B else z * k - 1) * (W / 2 - cx * W); q.transform.offset_y = -(z - 1 if q is not B else z * k - 1) * (H / 2 - cy * H)
            for a in ('scale_x', 'scale_y', 'offset_x', 'offset_y'): q.transform.keyframe_insert(a, frame=f)
    B = strip('place', [f'{wk}/a_place.png'], 1, False); move(B, zoom / k, zoom * (1 + push) / k, x * .5 + .25, .473)
    if still: D = strip('drawing', [f'{wk}/d_{peak:04d}.png'], 2, True)
    else: D = strip('drawing', [f'{wk}/d_{i:04d}.png' for i in range(n) for _ in range(HOLD)], 2, True)
    move(D, 1., 1 + push * 1.5, x, ey)
    if aw != 'none': strip('air', [f'{wk}/a_air_{peak * HOLD % loop:03d}.png'] if still else [f'{wk}/a_air_{f % loop:03d}.png' for f in range(end)], 3, True)
    im = R.image_settings; s.frame_set(min(end, peak * HOLD + 1)); im.file_format = 'PNG'; im.color_mode = 'RGB'; R.filepath = os.path.join(out, 'still.png'); bpy.ops.render.render(write_still=True, scene=s.name)
    if still: return
    if hasattr(im, 'media_type'): im.media_type = 'VIDEO'
    im.file_format = 'FFMPEG'; f = R.ffmpeg; f.format = 'MPEG4'; f.codec = 'H264'; f.constant_rate_factor = 'HIGH'; f.ffmpeg_preset = 'GOOD'; f.audio_codec = 'NONE'; R.use_file_extension = False; R.filepath = os.path.join(out, 'film.mp4'); bpy.ops.render.render(animation=True, scene=s.name)


main()
