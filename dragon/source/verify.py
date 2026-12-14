exec(open('build.py').read())
import trimesh
from manifold3d import Manifold as M
print('\n=== articulation range (F rotated about pin vs K only) ===')
def free(j, sgn):
    K = C[j.K]; F = C[j.F]; c = j.c
    last = 0
    for th in range(2, 62, 2):
        Fr = F.translate((-c[0], -c[1], 0)).rotate((0, 0, sgn * th)).translate((c[0], c[1], 0))
        if Fr.min_gap(K, 0.5) < 0.05:
            return last
        last = th
    return last
ranges = {}
for j in joints:
    ranges[j.name] = (free(j, -1), free(j, 1))
    print(f'{j.name:4s} {j.F:7s}->{j.K:7s}  -{ranges[j.name][0]:2d} / +{ranges[j.name][1]:2d} deg')
print('\n=== capture test (pin cannot pull out) ===')
bad = []
for j in joints:
    F, K = C[j.F], C[j.K]
    d = np.append(j.dirF, 0)
    tests = {'up': (0, 0, 1.2), 'down': (0, 0, -1.2), 'out': tuple(d * 1.5), 'side': tuple(np.append(D.perp(j.dirF), 0) * 1.5)}
    hit = {k: F.translate(v).min_gap(K, 0.5) < 1e-6 for k, v in tests.items()}
    if not all(hit.values()): bad.append((j.name, hit))
print('all captured' if not bad else bad)
print('\n=== printability ===')
tot_over = 0
for n, (V, Fc) in meshes.items():
    tm = trimesh.Trimesh(V, Fc, process=True)
    assert tm.is_watertight and tm.is_volume, n
    nz = tm.face_normals[:, 2]
    zmin = V[Fc].min(axis=1)[:, 2]
    over = (nz < -0.72) & (zmin > 0.05)
    a = tm.area_faces[over].sum()
    bottom = tm.area_faces[(nz < -0.999) & (zmin < 0.01)].sum()
    tot_over += a
    if a > 0.01: print(f'  {n}: overhang area {a:.2f} mm2')
    if bottom < 20: print(f'  {n}: small bed contact {bottom:.1f}')
print('total unsupported-overhang area (>44deg): %.3f mm2' % tot_over)
print('all parts watertight + positive volume: yes')
lo = min(V[:, 2].min() for V, _ in (meshes[n] for n in meshes))
print('lowest z', lo)
