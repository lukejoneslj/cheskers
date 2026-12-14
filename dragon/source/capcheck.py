exec(open('build.py').read())
import trimesh
for j in joints:
    V, Fc = meshes[j.F]; tm = trimesh.Trimesh(V, Fc)
    worst = 99
    for rho in (j.r + 0.6, (j.r + j.R) / 2, j.R - 0.3):
        for a in np.linspace(0, 2*np.pi, 36, endpoint=False):
            p = j.c + rho * np.array([np.cos(a), np.sin(a)])
            locs, _, _ = tm.ray.intersects_location([[p[0], p[1], 100]], [[0, 0, -1]])
            zs = sorted(locs[:, 2], reverse=True)
            if len(zs) >= 2:
                worst = min(worst, zs[0] - zs[1])
    print(f'{j.name:4s} {j.F:7s} min cap thickness {worst:.2f} mm')
