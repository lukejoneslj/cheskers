import sys, math, time, json
import numpy as np
from manifold3d import Manifold as M, CrossSection as CS, JoinType
import dragon as D
import os
if os.environ.get("BENDS"):
    bl = list(map(float, os.environ["BENDS"].split(",")))
    D.SEGS[:] = [(s[0], s[1], s[2], s[3], bl[i] if i < len(bl) else s[4]) for i, s in enumerate(D.SEGS)]
if os.environ.get("HT"): D.HEAD_TURN = float(os.environ["HT"])

t0 = time.time()
parts, joints = D.make_dragon()
byF = {}; byK = {}
for j in joints:
    byF.setdefault(j.F, []).append(j); byK.setdefault(j.K, []).append(j)

# stage A: raw, wedge-restrict, F cuts
A = {}
for n, p in parts.items():
    s = p.raw()
    for c in getattr(p, 'cuts', []):
        s = s - c
    for a in getattr(p, 'adds', []):
        s = s + a
    for j in byF.get(n, []):
        s = s ^ D.ext(j.maskF()); s = s - j.fcut()
    for j in byK.get(n, []):
        s = s ^ D.ext(j.maskK())
    A[n] = s
# stage B: sweep carve K by F's swept footprint
B = dict(A)
for j in joints:
    fp = A[j.F].project().offset(D.G2, JoinType.Round, 2.0, 32)
    c = j.c
    pieces = []
    for th in np.linspace(-j.sweep, j.sweep, int(2 * j.sweep / 2.5) + 1):
        pieces.append(fp.translate((-c[0], -c[1])).rotate(float(th)).translate((c[0], c[1])))
    sw = CS.batch_boolean(pieces, D.mf.OpType.Add) if hasattr(D, 'mf') else None
    if sw is None:
        from manifold3d import OpType
        sw = CS.batch_boolean(pieces, OpType.Add)
    B[j.K] = B[j.K] - D.ext(sw)
# stage C: caps, rings, keepouts
C = {}
for n, p in parts.items():
    s = B[n]
    for j in byF.get(n, []):
        clip = (p.body ^ M.cylinder(D.BIGZ, j.R + D.G + 3, j.R + D.G + 3, 64).translate((j.c[0], j.c[1], -1))).hull()
        s = s + (j.pin() ^ j.cap_region() ^ clip)
    for j in byK.get(n, []):
        s = s + j.ring()
    for j in byK.get(n, []):
        s = s - j.keepout()
    C[n] = s
print('built in %.1fs' % (time.time() - t0))
import pickle
meshes = {}
for n, s in C.items():
    m = s.to_mesh()
    meshes[n] = (np.array(m.vert_properties)[:, :3].copy(), np.array(m.tri_verts).copy())
pickle.dump({'meshes': meshes, 'joints': [dict(name=j.name, c=list(map(float, j.c)), F=j.F, K=j.K, R=j.R, sweep=j.sweep,
             cone=[j.r, j.f, j.zw]) for j in joints]}, open('dragon.pkl', 'wb'))
# quick report
for n, s in C.items():
    comps = len(s.decompose())
    bb = s.bounding_box()
    print(f'{n:8s} comps={comps} vol={s.volume():8.0f} tris={s.num_tri():6d} zmax={bb[5]:.1f}')
allm = M.batch_boolean(list(C.values()), D.mf.OpType.Add) if False else None
bbs = np.array([C[n].bounding_box() for n in C])
print('bbox', bbs[:, 0].min(), bbs[:, 1].min(), bbs[:, 3].max(), bbs[:, 4].max(), bbs[:, 5].max())
print('size', bbs[:, 3].max() - bbs[:, 0].min(), bbs[:, 4].max() - bbs[:, 1].min())
# plot top view
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
fig, ax = plt.subplots(figsize=(12, 12))
cols = plt.cm.tab20(np.linspace(0, 1, len(C)))
for (n, s), col in zip(C.items(), cols):
    for pl in s.project().to_polygons():
        ax.add_patch(Polygon(np.array(pl), closed=True, fc=col, ec='k', lw=0.3, alpha=0.8))
for j in joints:
    ax.plot(*j.c, 'k.', ms=3)
ax.set_aspect('equal'); ax.autoscale(); ax.grid(True, lw=0.3)
plt.savefig('top.png', dpi=70, bbox_inches='tight')
# best rotation for bed fit
pts = np.vstack([meshes[n][0][:, :2] for n in meshes])
best = None
for a in np.arange(0, 180, 1.0):
    r = np.radians(a); R2 = np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]])
    q = pts @ R2.T; w, h = q.max(0) - q.min(0)
    if best is None or max(w, h) < best[0]:
        best = (max(w, h), a, w, h)
print('best square fit: %.1f at %d deg (%.1f x %.1f)' % best)
import check
gaps = check.pair_gaps(C, joints)
adjg = [g for g in gaps if g[3]]; non = [g for g in gaps if not g[3]]
print('min adjacent gap: %.3f (%s-%s)' % adjg[0][:3])
print('non-adjacent closest:', ['%.2f %s-%s' % g[:3] for g in non[:5]])
