exec(open('build.py').read())
from manifold3d import JoinType
zmax = max(C[n].bounding_box()[5] for n in C)
worst = []
pairs = [(j.F, j.K) for j in joints]
for a, b in pairs:
    mn = 9
    for z in np.arange(0.1, zmax, 0.2):
        sa = C[a].slice(float(z)); sb = C[b].slice(float(z))
        if sa.is_empty() or sb.is_empty(): continue
        # find largest d such that offsets don't overlap: test thresholds
        for d in (0.20, 0.18, 0.15, 0.1, 0.0):
            if (sa.offset(d, JoinType.Round, 2.0, 32) ^ sb.offset(d, JoinType.Round, 2.0, 32)).area() < 1e-6:
                mn = min(mn, 2 * d); break
        else:
            mn = -1
    worst.append((mn, a, b))
worst.sort()
print('per-layer minimum horizontal gap between jointed parts (0.2mm layers):')
for w in worst[:6]: print('  %.2f mm  %s / %s' % w)
print('all pairs >= 0.4mm on every layer:', all(w[0] >= 0.4 for w in worst))
