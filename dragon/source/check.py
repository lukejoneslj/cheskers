import numpy as np, itertools
def pair_gaps(C, joints, search=3.0):
    names = list(C)
    adj = {frozenset((j.F, j.K)) for j in joints}
    bb = {n: np.array(C[n].bounding_box()) for n in names}
    res = []
    for a, b in itertools.combinations(names, 2):
        A, B = bb[a], bb[b]
        if np.any(A[:3] - search > B[3:]) or np.any(B[:3] - search > A[3:]):
            continue
        g = C[a].min_gap(C[b], search)
        res.append((g, a, b, frozenset((a, b)) in adj))
    return sorted(res)
