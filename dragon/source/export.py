exec(open('build.py').read())
import struct, json, itertools
OUT = '/home/user/cheskers/dragon/'
ang = math.radians(best[1])
cR, sR = math.cos(ang), math.sin(ang)
def rotxy(P):
    P = P.copy(); x, y = P[:, 0].copy(), P[:, 1].copy()
    P[:, 0] = cR * x - sR * y; P[:, 1] = sR * x + cR * y; return P
allV = np.vstack([rotxy(meshes[n][0]) for n in meshes])
off = (allV[:, :2].max(0) + allV[:, :2].min(0)) / 2
def tf(P):
    P = rotxy(P); P[:, :2] -= off; return P
def tfp(p):
    q = np.array([[p[0], p[1], 0.0]]); return tf(q)[0, :2]
# STL (binary)
tris = []
for n in meshes:
    V, Fc = meshes[n]; V = tf(V); tris.append(V[Fc])
T = np.concatenate(tris).astype(np.float32)
nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
rec = np.zeros(len(T), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
rec['n'] = nrm; rec['v'] = T
with open(OUT + 'crystal-flexi-dragon.stl', 'wb') as f:
    f.write(b'Crystal flexi dragon - print in place, no supports'.ljust(80, b' '))
    f.write(struct.pack('<I', len(T))); f.write(rec.tobytes())
ext_ = np.concatenate([tf(meshes[n][0]) for n in meshes])
print('STL tris', len(T), 'extent', ext_.max(0) - ext_.min(0))
# viewer data
names = list(meshes)
spine = ['head'] + [s[0] for s in D.SEGS]
ci = spine.index('chest')
order = spine + ['wingL', 'wingR']
parent = {'chest': None}; pivot = {}; jname = {}
for j in joints:
    if j.name.startswith('W'):
        child, par = j.F, j.K
    else:
        i = spine.index(j.F)
        child, par = (j.F, j.K) if i < ci else (j.K, j.F)
    parent[child] = par; pivot[child] = tfp(j.c); jname[child] = j.name
blob = bytearray(); meta = []
for n in order:
    V, Fc = meshes[n]; V = tf(V).astype(np.float32); I = Fc.astype(np.uint32).ravel()
    meta.append(dict(name=n, vo=len(blob), vc=len(V)))
    blob += V.tobytes()
    meta[-1].update(io=len(blob), ic=len(I)); blob += I.tobytes()
    meta[-1].update(parent=parent.get(n), pivot=[float(x) for x in pivot.get(n, (0, 0))])
open(OUT + 'parts.bin', 'wb').write(blob)
# ---- animation definition (mirrored exactly in the page) ----
def amp(n):
    if n.startswith('wing'): return float(os.environ.get('WA', 12))
    if n == 'head': return float(os.environ.get('HA', 6))
    if n.startswith('neck'): return float(os.environ.get('NA', 3))
    if n.startswith('belly') or n == 'hips': return float(os.environ.get('BA', 3))
    if n.startswith('tail'): return float(os.environ.get('TA', 4)) + 0.3 * int(n[4:] or 10) if n != 'tailtip' else float(os.environ.get('TT', 6))
    return 0
def phase(n):
    if n.startswith('wing'): return float(os.environ.get('WP', 0))
    return abs(spine.index(n) - ci) * 0.55
anim = {n: dict(a=amp(n), p=phase(n), m=(-1 if n == 'wingR' else 1), o=(1 if n.startswith('wing') else 0)) for n in order if n != 'chest'}
json.dump(dict(parts=meta, anim=anim, size=[float(x) for x in (ext_.max(0) - ext_.min(0))]), open(OUT + 'parts.json', 'w'))
# ---- verify animation frames are collision-free ----
Cw = {n: C[n] for n in order}
def world(t):
    tr = {}
    def get(n):
        if n in tr: return tr[n]
        if parent.get(n) is None:
            tr[n] = np.eye(3); return tr[n]
        P = get(parent[n])
        sv = math.sin(2 * math.pi * t - anim[n]['p'])
        if anim[n]['o']: sv = -(1 + sv) / 2
        a = math.radians(anim[n]['a'] * anim[n]['m'] * sv)
        # pivot in original (pre-export) coords
        j = [jj for jj in joints if jj.name == jname[n]][0]; c = j.c
        Rm = np.array([[math.cos(a), -math.sin(a), c[0] - math.cos(a) * c[0] + math.sin(a) * c[1]],
                       [math.sin(a), math.cos(a), c[1] - math.sin(a) * c[0] - math.cos(a) * c[1]], [0, 0, 1]])
        tr[n] = P @ Rm; return tr[n]
    for n in order: get(n)
    return tr
worst = (9, None)
for t in np.linspace(0, 1, 24, endpoint=False):
    tr = world(t)
    W = {}
    for n in order:
        m = tr[n]
        W[n] = Cw[n].transform([[m[0, 0], m[0, 1], 0, m[0, 2]], [m[1, 0], m[1, 1], 0, m[1, 2]], [0, 0, 1, 0]])
    for a, b in itertools.combinations(order, 2):
        g = W[a].min_gap(W[b], 0.5)
        if g < worst[0]: worst = (g, (round(t, 3), a, b))
print('animation min gap over 24 frames:', worst)
