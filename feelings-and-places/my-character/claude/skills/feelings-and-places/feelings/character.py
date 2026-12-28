"""Loads any VRM character into Blender, gives it a two-tone anime look with ink lines, and moves it.
No add-on needed: a VRM file is a glTF file, and its own bone list tells us which bone is which."""
import bpy, json, math, os, shutil, struct, tempfile
import numpy as np
from mathutils import Matrix, Vector

lin = lambda c: tuple(((x + .055) / 1.055) ** 2.4 if x > .04045 else x / 12.92 for x in c)
hexc = lambda s: tuple(int(s[i:i + 2], 16) / 255 for i in (1, 3, 5))


# ---------------------------------------------------------------- small maths
def rx(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
def ry(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
def rz(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
def unit(v): v = np.asarray(v, float); return v / max(1e-9, np.linalg.norm(v))
def about(axis, a):
    x, y, z = unit(axis); K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]]); return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
def arc(a, b):
    """the shortest turn from direction a to direction b"""
    a, b = unit(a), unit(b); c = float(a @ b); n = np.cross(a, b)
    if c < -.99999: return about(np.cross(a, [0, 0, 1]) if abs(a[2]) < .9 else np.cross(a, [1, 0, 0]), math.pi)
    return np.eye(3) if np.linalg.norm(n) < 1e-9 else about(n, math.atan2(np.linalg.norm(n), c))
def frame(d, p):
    """axes: along the fingers, out of the palm, and across"""
    d = unit(d); p = unit(np.asarray(p, float) - d * (np.asarray(p, float) @ d)); return np.stack([d, p, np.cross(d, p)], 1)


# ---------------------------------------------------------------- the file
def read_vrm(path):
    raw = open(path, 'rb').read()
    if raw[:4] != b'glTF': raise SystemExit(f'{path} is not a VRM file.')
    J = json.loads(raw[20:20 + struct.unpack('<I', raw[12:16])[0]]); X = J.get('extensions', {}); N = J['nodes']; name = lambda i: N[i].get('name', f'Node_{i}')
    V = dict(bones={}, look={}, chains=[], meta={})
    if 'VRMC_vrm' in X:                                                   # VRM 1.0
        v = X['VRMC_vrm']; V['bones'] = {k: name(h['node']) for k, h in v['humanoid']['humanBones'].items()}; V['meta'] = v.get('meta', {})
        for k, e in v.get('expressions', {}).get('preset', {}).items(): V['look'][k] = [(name(b['node']), b['index'], b.get('weight', 1.)) for b in e.get('morphTargetBinds', [])]
        for s in X.get('VRMC_springBone', {}).get('springs', []):
            j = s['joints']; V['chains'].append(dict(bones=[name(q['node']) for q in j], stiff=j[0].get('stiffness', 1.), drag=j[0].get('dragForce', .5), grav=j[0].get('gravityPower', 0.)))
    elif 'VRM' in X:                                                      # VRM 0.x
        v = X['VRM']; V['bones'] = {h['bone']: name(h['node']) for h in v['humanoid']['humanBones']}; V['meta'] = v.get('meta', {})
        for s in 'left', 'right':                                         # the thumb bones have other names in 0.x
            b = V['bones']
            if s + 'ThumbIntermediate' in b: b[s + 'ThumbMetacarpal'], b[s + 'ThumbProximal'] = b.get(s + 'ThumbProximal'), b[s + 'ThumbIntermediate']
        P = dict(joy='happy', fun='relaxed', sorrow='sad', a='aa', i='ih', u='ou', e='ee', o='oh', blink_l='blinkLeft', blink_r='blinkRight'); owner = {}
        for i, n in enumerate(N):
            if 'mesh' in n: owner.setdefault(n['mesh'], name(i))
        for g in v.get('blendShapeMaster', {}).get('blendShapeGroups', []):
            k = g.get('presetName', '').lower(); V['look'][P.get(k, k)] = [(owner.get(b['mesh']), b['index'], b['weight'] / 100) for b in g.get('binds', [])]
        def line(i):
            c = N[i].get('children', []); return [name(i)] + (line(c[0]) if c else [])
        for g in v.get('secondaryAnimation', {}).get('boneGroups', []):
            for i in g.get('bones', []): V['chains'].append(dict(bones=line(i), stiff=g.get('stiffiness', 1.), drag=g.get('dragForce', .5), grav=g.get('gravityPower', 0.)))
    else: raise SystemExit('This file has no VRM data inside. Export it again from VRoid Studio with "Export as VRM".')
    miss = [b for b in ('hips', 'spine', 'head', 'leftUpperArm', 'leftLowerArm', 'leftHand', 'rightUpperArm', 'rightLowerArm', 'rightHand') if not V['bones'].get(b)]
    if miss: raise SystemExit('The character has no bones for: ' + ', '.join(miss))
    return V


def kind(n):
    n = n.upper(); has = lambda *w: any(q in n for q in w)
    if has('_FLAT', '_EYE', 'EYEIRIS', 'EYEWHITE', 'EYEHIGH', 'EYELINE', 'EYELASH', 'BROW', 'FACEMOUTH', 'IRIS', 'LASH', 'PUPIL', 'TEETH', 'TONGUE'): return 'FLAT'
    if 'HAIR' in n and 'SKIN' not in n: return 'HAIR'
    if has('FACE', 'HEAD'): return 'FACE'
    if has('SKIN', 'BODY_00'): return 'SKIN'
    return 'CLOTH'


# ---------------------------------------------------------------- the character
class Character:
    def __init__(s, path, light, still=False):
        s.V = read_vrm(path); s.light = light; bpy.ops.wm.read_factory_settings(use_empty=True)
        tmp = tempfile.mkdtemp(); g = os.path.join(tmp, 'c.glb'); shutil.copyfile(path, g); bpy.ops.import_scene.gltf(filepath=g); shutil.rmtree(tmp, ignore_errors=True)
        sc = s.sc = bpy.context.scene; hips = s.V['bones']['hips']
        s.arm = next(o for o in sc.objects if o.type == 'ARMATURE' and hips in o.data.bones)
        for o in list(sc.objects):
            if o.type == 'MESH' and (o.name.startswith('Icosphere') or not o.data.materials): bpy.data.objects.remove(o)
        for b in s.arm.pose.bones: b.rotation_mode = 'QUATERNION'; b.custom_shape = None
        s._rest(); s._parts(); s._look(); s._ink(); s._springs()

    # ---- bones: every pose is a set of turns away from the T-pose, in the character's own axes (x = its left, -y = forward, z = up)
    def _rest(s):
        bpy.context.view_layer.update(); W = np.array(s.arm.matrix_world); B = s.arm.data.bones; q = lambda b: (W @ np.array(s.arm.pose.bones[b.name].matrix))      # the T-pose of the file; the skin may have been drawn in another pose
        s.names = [b.name for b in s.arm.data.bones]; order = []
        def walk(b): order.append(b.name); [walk(c) for c in b.children]
        [walk(b) for b in B if not b.parent]; s.order = order; s.par = {b.name: b.parent.name if b.parent else None for b in B}
        L = q(B[s.V['bones']['leftUpperArm']])[:3, 3]; R = q(B[s.V['bones']['rightUpperArm']])[:3, 3]
        s.C = np.eye(3) if L[0] > R[0] else rz(180)                       # some files look the other way
        s.M0 = {n: q(B[n]) for n in order}; s.R0 = {n: s.C @ (m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)) for n, m in s.M0.items()}; s.P0 = {n: s.C @ m[:3, 3] for n, m in s.M0.items()}; s.B0 = {n: s.C @ (lambda m: m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0))(W @ np.array(B[n].matrix_local)) for n in order}
        s.b = {k: v for k, v in s.V['bones'].items() if v in s.par}; P = lambda k: s.P0[s.b[k]]
        s.tall = P('head')[2] - min(P(k)[2] for k in s.b if 'Foot' in k or 'Toes' in k) if 'leftFoot' in s.b else 1.4
        s.eye = (P('leftEye') + P('rightEye')) / 2 if 'leftEye' in s.b and 'rightEye' in s.b else P('head') + np.array([0, -.08, .07 * s.tall / 1.4]); s.gap = abs(P('leftEye')[0] - P('rightEye')[0]) if 'leftEye' in s.b and 'rightEye' in s.b else .07

    def solve(s, turn, arms=None, fingers=None):
        """turn: {bone: 3x3 turn added on top of its parent}. arms: {'left'|'right': (wrist, fingers, palm, elbow)} in arm lengths from the shoulder: out, forward, up"""
        D = {}; P = {}; own = {s.b[k]: v for k, v in turn.items() if k in s.b}; want = {}
        for n in s.order:
            p = s.par[n]
            P[n] = s.P0[n] if p is None else P[p] + D[p] @ (s.P0[n] - s.P0[p]); base = np.eye(3) if p is None else D[p]
            D[n] = want.pop(n) if n in want else base @ own.get(n, np.eye(3))
            for side in arms or {}:
                if n == s.b[side + 'UpperArm']:
                    w, fd, pd, el = arms[side]; g = 1 if side == 'left' else -1; m = lambda v: np.array([g * v[0], -v[1], v[2]], float)
                    a, b, c = (s.P0[s.b[side + k]] for k in ('UpperArm', 'LowerArm', 'Hand')); A, B = np.linalg.norm(b - a), np.linalg.norm(c - b); t = m(w) * (A + B); d = np.linalg.norm(t); far = (A + B) * .995
                    if d > far: t *= far / d; d = far
                    k = t / d; h = m(el); h = unit(h - k * (h @ k)); x = (A * A - B * B + d * d) / (2 * d); E = k * x + h * math.sqrt(max(0, A * A - x * x)); u, f = unit(E), unit(t - E)
                    r = unit(b - a); f0 = unit(c - b); Du = arc(r, u); Df = arc(Du @ f0, f) @ Du; Dh = frame(m(fd), m(pd)) @ frame(np.array([g, 0, 0.]), np.array([0, 0, -1.])).T
                    q = Dh @ Df.T; tw = 2 * math.atan2(.5 * (np.array([q[2, 1] - q[1, 2], q[0, 2] - q[2, 0], q[1, 0] - q[0, 1]]) @ f), 1 + np.trace(q)) if np.trace(q) > -.99 else 0.      # the turn of the wrist, shared with the forearm
                    D[n] = about(u, tw * .15) @ Du; want[s.b[side + 'LowerArm']] = about(f, tw * .55) @ Df; want[s.b[side + 'Hand']] = Dh
        s.D, s.P = D, P
        for side, F in (fingers or {}).items():                           # curl: degrees for the three joints of each finger, plus spread
            g = 1 if side == 'left' else -1
            for name, q in F.items():
                J = ('Metacarpal', 'Proximal', 'Distal') if name == 'Thumb' else ('Proximal', 'Intermediate', 'Distal')
                for j, a in zip(J, q):
                    n = s.b.get(side + name + j)
                    if n:
                        D[n] = D[s.par[n]] @ (rz(g * a * .8) @ rx(a * .8) if name == 'Thumb' else ry(g * a))
        return D, P

    def follow(s):
        """bones below a moved bone go with it"""
        for n in s.order:
            p = s.par[n]
            if p and n in s.loose: s.P[n] = s.P[p] + s.D[p] @ (s.P0[n] - s.P0[p])

    # ---- loose hair and cloth
    def _springs(s):
        s.ch = []
        for c in s.V['chains']:
            b = [n for n in c['bones'] if n in s.par]
            for a, d in zip(b, b[1:]): s.ch.append((a, d, c['stiff'], c['drag'], c['grav']))
        s.loose = {a for a, *_ in s.ch} | {d for _, d, *_ in s.ch}; s.tail = None

    def swing(s, dt, wind=(0, 0, 0), sub=4):
        if s.tail is None: s.tail = {a: [s.P[a] + s.D[s.par[a]] @ (s.P0[d] - s.P0[a])] * 2 for a, d, *_ in s.ch}
        w = np.array(wind, float); h = dt / sub
        for _ in range(sub):
            for a, d, k, dr, gr in s.ch:
                p = s.par[a]; s.P[a] = s.P[p] + s.D[p] @ (s.P0[a] - s.P0[p]); rest = s.D[p] @ (s.P0[d] - s.P0[a]); L = np.linalg.norm(rest)
                if L < 1e-6: continue
                was, now = s.tail[a]; new = now + (now - was) * (1 - max(dr, .25)) + rest / L * max(k, .4) * 1.6 * h + (w + np.array([0, 0, -gr])) * h * .5; t = s.P[a] + unit(new - s.P[a]) * L; s.tail[a] = [now, t]; s.D[a] = arc(rest, t - s.P[a]) @ s.D[p]; s.P[d] = t
                s.D[d] = s.D[a]

    def apply(s, root=(0, 0, 0)):
        h = s.C.T @ (s.P[s.b['head']] + s.D[s.b['head']] @ (s.eye + np.array([0, .075, -.005]) - s.P0[s.b['head']]))
        for v in s.ball:
            for i in range(3): v.inputs[i].default_value = h[i]
        q = s.key.rotation_euler.to_matrix() @ Vector((0, 0, 1))
        for v in s.sunv:
            for i, z in enumerate(((q[0], q[1], q[2] * .35))): v.inputs[i].default_value = z
        Ci = s.C.T
        for n in s.order:
            p = s.par[n]; R = s.B0[n].T @ (s.B0[p] @ (s.D[p] @ s.R0[p]).T if p else np.eye(3)) @ s.D[n] @ s.R0[n]; b = s.arm.pose.bones[n]; b.rotation_quaternion = Matrix(R.tolist()).to_quaternion()
        n = s.b['hips']; sc = np.linalg.norm(s.M0[n][:3, 0]); s.arm.pose.bones[n].location = Vector((s.B0[n].T @ np.array(root, float) / sc).tolist())

    # ---- meshes: eyes, brows and mouth are flat cards and must not be inked
    def _parts(s):
        s.mesh = []; s.brow = []
        P = []                                                            # where the eyes really are: the middle of each iris
        for o in [o for o in s.sc.objects if o.type == 'MESH' and o.data.shape_keys]:
            ir = [i for i, m in enumerate(o.data.materials) if m and ('IRIS' in m.name.upper() or 'PUPIL' in m.name.upper())]; W = np.array(o.matrix_world)
            for f in o.data.polygons:
                if f.material_index in ir: P.append(s.C @ (W[:3, :3] @ np.array(f.center) + W[:3, 3]))
        P = np.array(P).reshape(-1, 3); l, r = P[P[:, 0] > 0], P[P[:, 0] < 0]
        if len(l) and len(r): l, r = l.mean(0), r.mean(0); s.eye = np.array([(l[0] + r[0]) / 2, min(s.eye[1], l[1] + .02), (l[2] + r[2]) / 2]); s.gap = abs(l[0] - r[0])
        s.nose = None                                                     # the tip of the nose: the point furthest forward, a little under the eyes
        for o in [o for o in s.sc.objects if o.type == 'MESH']:
            W = np.array(o.matrix_world); fm = {i for i, m in enumerate(o.data.materials) if m and kind(m.name) == 'FACE'}; V = sorted({v for p in o.data.polygons if p.material_index in fm for v in p.vertices})
            if not V: continue
            q = np.array([W[:3, :3] @ np.array(o.data.vertices[i].co) + W[:3, 3] for i in V]) @ s.C.T; q = q[(np.abs(q[:, 0] - s.eye[0]) < s.gap * .15) & (q[:, 2] < s.eye[2] - s.gap * .15) & (q[:, 2] > s.eye[2] - s.gap * .85)]
            if len(q) and (s.nose is None or q[:, 1].min() < s.nose[1]): s.nose = q[q[:, 1].argmin()]
        import bmesh
        for o in [o for o in s.sc.objects if o.type == 'MESH' and not o.data.shape_keys]:      # the file splits the skin along its texture seams; closed again, no line is drawn there
            b = bmesh.new(); b.from_mesh(o.data); bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5); s._trim(b, o.data.materials); b.to_mesh(o.data); b.free()
        for o in [o for o in s.sc.objects if o.type == 'MESH']:
            K = [kind(m.name) if m else 'CLOTH' for m in o.data.materials]; at = o.data.attributes.new('rest_co', 'FLOAT_VECTOR', 'POINT'); co = np.zeros(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', co)
            co = co.reshape(-1, 3); W = np.array(o.matrix_world); co = (co @ W[:3, :3].T + W[:3, 3]) @ s.C.T; at.data.foreach_set('vector', co.ravel())
            K = ['BROW' if m and 'BROW' in m.name.upper() else k for m, k in zip(o.data.materials, K)]
            for want in ('FLAT', 'HAIR', 'BROW'):
                if want in K and len(set(K)) > 1:
                    bpy.context.view_layer.objects.active = o
                    for q in s.sc.objects: q.select_set(q is o)
                    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='DESELECT')
                    for i, k in enumerate(K):
                        if k == want: o.active_material_index = i; bpy.ops.object.material_slot_select()
                    try: bpy.ops.mesh.separate(type='SELECTED')
                    except RuntimeError: pass
                    bpy.ops.object.mode_set(mode='OBJECT')
        for o in [o for o in s.sc.objects if o.type == 'MESH']:
            I = np.zeros(len(o.data.polygons), int); o.data.polygons.foreach_get('material_index', I); used = [kind(o.data.materials[i].name) for i in np.unique(I) if i < len(o.data.materials) and o.data.materials[i]]
            if used and any('BROW' in o.data.materials[i].name.upper() for i in np.unique(I) if i < len(o.data.materials) and o.data.materials[i]) and len(used) == 1: s.brow.append(o)
            k = used[0] if len(set(used)) == 1 else 'BODY'; s.mesh.append((o, k)); o.lineart.use_crease_override = True
            if k == 'FLAT': o.lineart.usage = 'OCCLUSION_ONLY'
            elif k == 'HAIR': o.lineart.crease_threshold = math.radians(60); o.lineart.usage = 'NO_INTERSECTION'
            else: o.lineart.crease_threshold = math.radians(100)

        # every character's own brow shapes are different, some even push the brows into the eyes: these four are ours. Numbers: inner end and outer end, up, in eye distances
        for o in s.brow:
            I = sorted({v for p in o.data.polygons for v in p.vertices}); W = np.array(o.matrix_world); Wi = np.linalg.inv(W[:3, :3]); B = np.array([(W[:3, :3] @ np.array(o.data.shape_keys.key_blocks[0].data[i].co) + W[:3, 3]) for i in I]) @ s.C.T; x = np.abs(B[:, 0]); u = (x - x.min()) / max(1e-6, x.max() - x.min())
            for n, a, b in (('Sorrow', .055, -.085), ('Angry', -.12, .03), ('Surprised', .125, .095), ('Fun', .045, .025), ('Joy', .085, .055)):
                k = o.shape_key_add(name='Own_BRW_' + n, from_mix=False)
                for i, q in zip(I, u): k.data[i].co = np.array(o.data.shape_keys.key_blocks[0].data[i].co) + Wi @ (s.C.T @ np.array([0, 0, (a * (1 - q) + b * q + (.02 * np.sin(np.pi * q) if n != 'Angry' else 0)) * s.gap]))

    def _trim(s, b, mats):
        """cloth is often cut out by its picture: the see-through part is really cut away here, or the ink would follow an edge nobody sees"""
        import bmesh
        uv = b.loops.layers.uv.active; A = {}
        for i, m in enumerate(mats):
            if not m or not m.use_nodes or kind(m.name) == 'FLAT': continue
            for l in m.node_tree.links:                                    # only a picture that is really used for see-through
                if l.to_socket.name == 'Alpha' and l.to_node.type == 'BSDF_PRINCIPLED' or l.to_node.type == 'MIX_SHADER' and l.from_node.type in ('MATH', 'TEX_IMAGE'):
                    T = [n.image for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and n.outputs['Alpha'].is_linked]
                    if T:
                        g = T[0]; q = np.empty(g.size[0] * g.size[1] * g.channels, np.float32); g.pixels.foreach_get(q); q = q.reshape(g.size[1], g.size[0], g.channels)
                        if g.channels == 4 and q[..., 3].min() < .5: A[i] = q[..., 3]
        if not A or uv is None: return
        def al(i, u): a = A[i]; return a[int(u[1] % 1 * a.shape[0]) % a.shape[0], int(u[0] % 1 * a.shape[1]) % a.shape[1]]
        spots = [(x / 6, y / 6) for x in range(7) for y in range(7 - x)]
        def part(f):
            p = [np.array(l[uv].uv) for l in f.loops]; v = [al(f.material_index, p[0] * (1 - x - y) + p[1] * x + p[2] * y) > .5 for x, y in spots]; return 0 if not any(v) else 2 if all(v) else 1
        F = [f for f in b.faces if f.material_index in A and len(f.verts) == 3]; bmesh.ops.delete(b, geom=[f for f in F if part(f) == 0], context='FACES')
        for _ in range(3):
            E = {e for f in b.faces if f.material_index in A and len(f.verts) == 3 and part(f) == 1 for e in f.edges if e.calc_length() > .006}
            if not E: break
            bmesh.ops.subdivide_edges(b, edges=list(E), cuts=1, use_grid_fill=False); bmesh.ops.triangulate(b, faces=[f for f in b.faces if len(f.verts) > 3])
        F = [f for f in b.faces if f.material_index in A and part(f) == 1]; new = set()
        for e in {e for f in F for e in f.edges}:                          # cut exactly along the edge in the picture
            l = e.link_loops[0]; i = l.face.material_index
            if i not in A: continue
            p, q = np.array(l[uv].uv), np.array(l.link_loop_next[uv].uv); v0 = l.vert; a, c = al(i, p) > .5, al(i, q) > .5
            if a == c: continue
            lo, hi = 0., 1.
            for _ in range(8):
                m = (lo + hi) / 2; lo, hi = (m, hi) if (al(i, p + (q - p) * m) > .5) == a else (lo, m)
            _, v = bmesh.utils.edge_split(e, v0, min(.98, max(.02, lo))); new.add(v)
        for f in list(b.faces):
            q = [v for v in f.verts if v in new]
            if len(q) == 2:
                try: bmesh.utils.face_split(f, *q)
                except ValueError: pass
        bmesh.ops.triangulate(b, faces=[f for f in b.faces if len(f.verts) > 3]); bmesh.ops.delete(b, geom=[f for f in b.faces if f.material_index in A and al(f.material_index, np.mean([np.array(l[uv].uv) for l in f.loops], 0)) <= .5], context='FACES')

    def _look(s):
        L = s.light; N0 = bpy.data.node_groups; s.blush = []; s.tear = []; s.ball = []; s.sunv = []
        LIT = {k: lin(hexc(L['lit'])) for k in ('FACE', 'SKIN', 'HAIR', 'CLOTH')}; SH = dict(SKIN=lin(hexc(L['shade_skin'])), FACE=lin(hexc(L['shade_skin'])), CLOTH=lin(hexc(L['shade'])), HAIR=lin(hexc(L['shade_hair']))); RIM = lin(hexc(L['rim'])); SHINE = lin(hexc(L['shine']))
        for m in bpy.data.materials:
            if not m.use_nodes: continue
            nt = m.node_tree; T = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image]; bs = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None); flat = (1, 1, 1, 1)
            if bs: flat = tuple(bs.inputs['Base Color'].default_value)
            img = None
            if T:                                                          # the colour picture is the one that feeds the base colour
                img = T[0].image
                for l in nt.links:
                    if l.to_socket.name in ('Base Color', 'Color', 'Emission Color') and l.from_node.type == 'TEX_IMAGE': img = l.from_node.image; break
            thru = any(l.to_socket.name == 'Alpha' or l.to_node.type == 'MIX_SHADER' for l in nt.links)
            k = kind(m.name); blend = m.blend_method == 'BLEND'; nt.nodes.clear(); N, K = nt.nodes, nt.links
            def node(t, **q):
                n = N.new('ShaderNode' + t)
                for a, v in q.items(): setattr(n, a, v)
                return n
            def math_(op, a, b=0., c=None):
                n = node('Math', operation=op)
                for i, v in enumerate((a, b) if c is None else (a, b, c)):
                    if isinstance(v, (int, float)): n.inputs[i].default_value = v
                    else: K.new(v, n.inputs[i])
                return n.outputs[0]
            def mix(f, a, b, mode='MIX'):
                n = node('Mix', data_type='RGBA', blend_type=mode)
                for q, v in (('Factor', f), ('A', a), ('B', b)):
                    i = n.inputs[q] if q == 'Factor' else next(x for x in n.inputs if x.name == q and x.type == 'RGBA')
                    if isinstance(v, (int, float, tuple)): i.default_value = v if not isinstance(v, tuple) or len(v) == 4 else (*v, 1)
                    else: K.new(v, i)
                return next(x for x in n.outputs if x.type == 'RGBA')
            out = node('OutputMaterial')
            if img: t = node('TexImage', image=img, interpolation='Linear'); col, al = t.outputs['Color'], t.outputs['Alpha'] if thru else None
            else: t = node('RGB'); t.outputs[0].default_value = flat; col, al = t.outputs[0], None
            if k == 'FLAT': fin = mix(1., col, tuple(lin(hexc(L['eyes']))), 'MULTIPLY')
            else:
                dif = node('BsdfDiffuse'); dif.inputs['Color'].default_value = (1, 1, 1, 1); s2 = node('ShaderToRGB'); K.new(dif.outputs[0], s2.inputs[0]); bw = node('RGBToBW'); K.new(s2.outputs['Color'], bw.inputs[0])
                step = math_('GREATER_THAN', bw.outputs[0], dict(FACE=.06, SKIN=.20, HAIR=.30, CLOTH=.16)[k]); geo = node('NewGeometry')
                if k == 'FACE':                                            # a face is lit like a ball: one clean edge, no shadow of the nose
                    v = node('CombineXYZ'); s.ball.append(v); d = node('VectorMath', operation='SUBTRACT'); K.new(geo.outputs['Position'], d.inputs[0]); K.new(v.outputs[0], d.inputs[1]); u = node('VectorMath', operation='NORMALIZE'); K.new(d.outputs[0], u.inputs[0]); dd = node('VectorMath', operation='DOT_PRODUCT'); K.new(u.outputs[0], dd.inputs[0]); sun = node('CombineXYZ'); s.sunv.append(sun); K.new(sun.outputs[0], dd.inputs[1]); step = math_('GREATER_THAN', dd.outputs['Value'], -.02)
                fin = mix(step, mix(1., col, SH[k], 'MULTIPLY'), mix(1., col, LIT[k], 'MULTIPLY'))
                if k == 'HAIR':                                            # one broken band of shine
                    v = node('CombineXYZ'); s.ball.append(v); d = node('VectorMath', operation='SUBTRACT'); K.new(geo.outputs['Position'], d.inputs[0]); K.new(v.outputs[0], d.inputs[1]); u = node('VectorMath', operation='NORMALIZE'); K.new(d.outputs[0], u.inputs[0]); q = node('SeparateXYZ'); K.new(u.outputs[0], q.inputs[0]); r = node('VectorMath', operation='LENGTH'); K.new(d.outputs[0], r.inputs[0])
                    turn = math_('MULTIPLY', math_('ARCTAN2', q.outputs['X'], q.outputs['Y']), 1.); saw = lambda n, o: math_('PINGPONG', math_('ADD', math_('MULTIPLY', turn, n), o), 1.)
                    top = math_('MULTIPLY_ADD', saw(9., .3), .045, .70); low = math_('MULTIPLY_ADD', saw(14., .8), -.085, .655); gaps = math_('GREATER_THAN', math_('ADD', saw(4.3, .1), math_('MULTIPLY', saw(11., .5), .35)), .28)
                    b = math_('MULTIPLY', math_('MULTIPLY', math_('LESS_THAN', q.outputs['Z'], top), math_('GREATER_THAN', q.outputs['Z'], low)), math_('MULTIPLY', gaps, math_('LESS_THAN', r.outputs['Value'], s.gap * 2.6))); fin = mix(math_('MULTIPLY', b, math_('MULTIPLY_ADD', step, .55, .45)), fin, SHINE, 'SCREEN')
                if k == 'FACE':
                    at = node('Attribute', attribute_name='rest_co'); e = s.eye; q = node('SeparateXYZ'); K.new(at.outputs['Vector'], q.inputs[0]); X, Y, Z = q.outputs; ax = math_('ABSOLUTE', math_('SUBTRACT', X, float(e[0]))); G = s.gap; front = math_('LESS_THAN', Y, float(e[1]) + .035)
                    d = math_('SQRT', math_('ADD', math_('POWER', math_('DIVIDE', math_('SUBTRACT', ax, G * .60), G * .34), 2.), math_('POWER', math_('DIVIDE', math_('SUBTRACT', Z, float(e[2]) - G * .40), G * .13), 2.))); soft = node('MapRange', interpolation_type='SMOOTHSTEP'); K.new(d, soft.inputs[0]); soft.inputs[1].default_value = 1.25; soft.inputs[2].default_value = .35; soft.inputs[3].default_value = 0; soft.inputs[4].default_value = 1
                    v = node('Value'); v.outputs[0].default_value = 0; s.blush.append(v.outputs[0]); fin = mix(math_('MULTIPLY', math_('MULTIPLY', soft.outputs[0], front), math_('MULTIPLY', v.outputs[0], .62)), fin, lin((.93, .45, .45)))
                    if s.nose is not None:                                 # the nose, as anime draws it: a short line on its dark side that ends in a small hook
                        sd = 1. if L['sun'][0] < 0 else -1.; u = math_('MULTIPLY', math_('SUBTRACT', X, float(s.nose[0])), sd / G); w = math_('DIVIDE', math_('SUBTRACT', Z, float(s.nose[2])), G)
                        up = node('MapRange'); K.new(w, up.inputs[0]); up.inputs[1].default_value = -.05; up.inputs[2].default_value = .20; up.inputs[3].default_value = 1; up.inputs[4].default_value = 0; h = up.outputs[0]
                        line = math_('LESS_THAN', math_('ABSOLUTE', math_('SUBTRACT', u, math_('MULTIPLY_ADD', math_('POWER', h, 2.), .050, .012))), math_("MULTIPLY", h, .026)); line = math_('MULTIPLY', line, math_('MULTIPLY', math_('GREATER_THAN', w, -.045), math_('LESS_THAN', w, .20)))
                        hook = math_('LESS_THAN', math_('ADD', math_('POWER', math_('DIVIDE', math_('SUBTRACT', u, .020), .052), 2.), math_('POWER', math_('DIVIDE', math_('ADD', w, .050), .017), 2.)), 1.)
                        fin = mix(math_('MULTIPLY', math_('MULTIPLY', math_('MAXIMUM', line, hook), front), .92), fin, mix(1., SH['FACE'], lin((.74, .50, .48)), 'MULTIPLY'))
                    # a tear: a thin track from under the eye with a drop at its end
                    v = node('Value'); v.outputs[0].default_value = 0; s.tear.append(v.outputs[0]); z0 = float(e[2]) - G * .24; low = math_('SUBTRACT', z0, math_('MULTIPLY', v.outputs[0], G * .62)); tx = math_('SUBTRACT', ax, G * .50)
                    run = math_('MULTIPLY', math_('LESS_THAN', math_('ABSOLUTE', tx), G * .020), math_('MULTIPLY', math_('LESS_THAN', Z, z0), math_('GREATER_THAN', Z, low))); drop = math_('LESS_THAN', math_('ADD', math_('POWER', math_('DIVIDE', tx, G * .048), 2.), math_('POWER', math_('DIVIDE', math_('SUBTRACT', Z, low), G * .075), 2.)), 1.)
                    fin = mix(math_('MULTIPLY', math_('MULTIPLY', math_('MAXIMUM', run, drop), math_('GREATER_THAN', v.outputs[0], .02)), math_('MULTIPLY', front, .92)), fin, lin((.70, .85, 1.)))
                lw = node('LayerWeight'); lw.inputs['Blend'].default_value = .5; dt = node('VectorMath', operation='DOT_PRODUCT'); K.new(geo.outputs['Normal'], dt.inputs[0]); a = math.radians(L['rim_from']); dt.inputs[1].default_value = (math.sin(a) * .85, .5, .3)
                rim = math_('MULTIPLY', math_('GREATER_THAN', lw.outputs['Facing'], .66), math_('GREATER_THAN', dt.outputs['Value'], .30)); fin = mix(math_('MULTIPLY', rim, L['rim_k'] * (.45 if k == 'HAIR' else 1)), fin, RIM, 'SCREEN')
            em = node('Emission'); K.new(fin, em.inputs['Color'])
            if al is not None:
                tr = node('BsdfTransparent'); mx = node('MixShader'); K.new(al if blend else math_('GREATER_THAN', al, .5), mx.inputs[0]); K.new(tr.outputs[0], mx.inputs[1]); K.new(em.outputs[0], mx.inputs[2]); K.new(mx.outputs[0], out.inputs['Surface'])
            else: K.new(em.outputs[0], out.inputs['Surface'])
            m.surface_render_method = 'BLENDED' if blend else 'DITHERED'; m.use_transparent_shadow = True; m.use_backface_culling = False
        key = bpy.data.lights.new('key', 'SUN'); key.energy = 3.; key.angle = 0.; s.key = bpy.data.objects.new('key', key); s.sc.collection.objects.link(s.key); key.shadow_filter_radius = 0.; key.use_shadow_jitter = False; key.shadow_maximum_resolution = .0004; s.key.rotation_euler = (math.radians(90 - L['sun'][1]), 0, math.radians(L['sun'][0]))

    def _ink(s):
        g = bpy.data.grease_pencils.new('ink'); o = bpy.data.objects.new('ink', g); s.sc.collection.objects.link(o); m = bpy.data.materials.new('ink'); bpy.data.materials.create_gpencil_data(m); m.grease_pencil.color = (*lin(hexc(s.light['line'])), 1); g.materials.append(m); s.pens = []
        for n, con, r in (('outer', True, .0020), ('inner', False, .0009)):
            g.layers.new(n); d = o.modifiers.new(n, 'LINEART'); d.source_type = 'SCENE'; d.target_layer = n; d.target_material = m; d.use_contour = con; d.use_loose = False; d.use_edge_mark = False; d.use_crease = d.use_material = d.use_intersection = not con
            d.crease_threshold = math.radians(100); d.chaining_image_threshold = .03; d.smooth_tolerance = .15; d.radius = r; d.use_back_face_culling = True; d.stroke_depth_offset = .02; s.pens.append((d, r))

    # ---- the face
    def face(s, F, blush=0., tear=0.):
        """F: VRoid shape names without 'Fcl_', 0..1. A character from another program gets the nearest standard VRM expression"""
        K = [o.data.shape_keys.key_blocks for o, _ in s.mesh if o.data.shape_keys]; vroid = any(k.name.startswith('Fcl_') for kb in K for k in kb)
        for kb in K:
            for k in list(kb)[1:]: k.value = 0.
        own = any(k.name.startswith('Own_') for kb in K for k in kb)
        if vroid:
            for kb in K:
                for n, v in F.items():
                    if n[:3] == 'BRW' and own:
                        if 'Own_' + n in kb: kb['Own_' + n].slider_max = 2.; kb['Own_' + n].value = v
                        continue
                    if 'Fcl_' + n in kb: q = kb['Fcl_' + n]; q.slider_max = 2.; q.value = max(0., min(1.8 if n[:3] == 'BRW' else 1.2, v))
        else:
            G = lambda *q: max([F.get(n, 0.) for n in q] + [0.]); E = dict(happy=G('EYE_Joy', 'MTH_Joy'), angry=G('BRW_Angry', 'MTH_Angry'), sad=G('BRW_Sorrow', 'MTH_Sorrow') * .9, surprised=G('EYE_Surprised'), relaxed=G('BRW_Fun', 'MTH_Fun') * .8, blink=G('EYE_Close'), blinkLeft=G('EYE_Close_L', 'EYE_Joy_L'), blinkRight=G('EYE_Close_R', 'EYE_Joy_R'), aa=G('MTH_A'), oh=G('MTH_O'))
            top = max(E, key=E.get)
            for e, v in E.items():                                         # whole-face expressions do not add up well: only the strongest one, with blinks and mouth
                if v <= 0 or e not in s.V['look'] or (e in ('happy', 'angry', 'sad', 'surprised', 'relaxed') and e != top): continue
                for nm, i, w in s.V['look'][e]:
                    for kb in K:
                        if i + 1 < len(kb): kb[i + 1].value = min(1., kb[i + 1].value + v * w)
        for q in s.blush: q.default_value = blush
        for q in s.tear: q.default_value = tear

    # ---- the camera: high = metres seen from top to bottom, x and y = where the face stands in the picture (0..1)
    def camera(s, high, x, y, turn, w=1920, h=1080):
        c = bpy.data.cameras.new('cam'); o = s.cam = bpy.data.objects.new('cam', c); s.sc.collection.objects.link(o); s.sc.camera = o; c.type = 'ORTHO'; c.ortho_scale = high * max(w, h) / h; a = math.radians(turn); r = np.array([math.cos(a), math.sin(a), 0]); e = s.eye.copy(); e[1] = 0
        p = e - r * (x - .5) * high * w / h + np.array([0, 0, (y - .5) * high]); f = np.array([math.sin(a), -math.cos(a), 0]); W = s.C.T; o.location = Vector((W @ (p + f * 5)).tolist()); o.rotation_euler = (math.radians(90), 0, a + (0 if s.C[0, 0] > 0 else math.pi)); s.key.rotation_euler[2] += a + (0 if s.C[0, 0] > 0 else math.pi)
        for o in s.brow:                                                   # eyebrows are drawn over the fringe, as in anime: moved towards the camera, which nobody can see
            for ax, v in (('X', (W @ f)[0]), ('Y', (W @ f)[1])): d = o.modifiers.new('front' + ax, 'DISPLACE'); d.direction = ax; d.space = 'GLOBAL'; d.mid_level = 0.; d.strength = float(v) * .09
        for d, q in s.pens: d.radius = q * high / 1.15 * .9
        R = s.sc.render; R.engine = 'BLENDER_EEVEE'; R.resolution_x, R.resolution_y = w, h; R.film_transparent = True; s.sc.eevee.taa_render_samples = 16; s.sc.view_settings.view_transform = 'Standard'; s.sc.world = bpy.data.worlds.new('w'); s.sc.world.color = (.5, .5, .5); R.image_settings.file_format = 'PNG'; R.image_settings.color_mode = 'RGBA'; R.image_settings.compression = 15; R.use_persistent_data = True

    def draw(s, path): bpy.context.view_layer.update(); s.sc.render.filepath = path; bpy.ops.render.render(write_still=True)
