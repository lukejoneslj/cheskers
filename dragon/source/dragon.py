#!/usr/bin/env python3
"""Articulated print-in-place crystal dragon generator.

All units mm. Z up, bed at z=0. Every part is a separate closed solid;
joints are captured "diabolo" pins (vertical axis) printed in place.
"""
import math, json, sys
import numpy as np
from manifold3d import Manifold as M, CrossSection as CS, JoinType

Q = 128            # circle segments for joints
G = 0.45           # joint clearance (perpendicular)
G2 = 0.6           # body-to-body clearance (horizontal)
KS = math.tan(math.radians(50))   # cone slope: 50 deg from horizontal
TOP = 60.0
BIGZ = 80.0
ALPHA = 65.0       # wedge half-angle around each joint


def unit(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)


def perp(u):
    return np.array([-u[1], u[0]])


def rot(v, deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([c * v[0] - s * v[1], s * v[0] + c * v[1]])


def poly(pts):
    pts = [tuple(map(float, p)) for p in pts]
    a = 0
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1
    if a < 0:
        pts = pts[::-1]
    return CS([pts])


def circ(c, r, q=Q):
    return CS.circle(r, q).translate((float(c[0]), float(c[1])))


def ext(cs, h=BIGZ, z0=-1.0):
    return cs.extrude(h - z0).translate((0, 0, z0))


def wedge(c, d, alpha):
    a0 = math.atan2(d[1], d[0]); a = math.radians(alpha)
    pts = [tuple(c)] + [(c[0] + 600 * math.cos(a0 + t), c[1] + 600 * math.sin(a0 + t))
                        for t in np.linspace(-a, a, 17)]
    return poly(pts)


def hull(pts3):
    return M.hull_points(np.asarray(pts3, float))


class Frame:
    """2D local frame: origin o, forward axis f (unit), left axis l."""
    def __init__(self, o, f):
        self.o = np.asarray(o, float); self.f = unit(f); self.l = perp(self.f)

    def p(self, x, y):
        return self.o + x * self.f + y * self.l

    def p3(self, x, y, z):
        q = self.p(x, y); return (q[0], q[1], z)


def bar(fr, a, b, wa, wb, ha, hb, tip=0.0, shoulder=0.6):
    """Faceted crystal bar from a to b (local coords), base on the bed."""
    a = np.asarray(a, float); b = np.asarray(b, float)
    u = unit(b - a); n = perp(u)
    pts = []
    for c, w, h in ((a, wa, ha), (b, wb, hb)):
        for s in (-1, 1):
            q = c + s * w * n; pts.append(fr.p3(q[0], q[1], 0))
            q = c + s * w * shoulder * n; pts.append(fr.p3(q[0], q[1], h * 0.72))
        pts.append(fr.p3(c[0], c[1], h))
    a2 = a - u * wa * 0.5; pts.append(fr.p3(a2[0], a2[1], 0))
    b2 = b + u * max(tip, wb * 0.5); pts.append(fr.p3(b2[0], b2[1], 0))
    return hull(pts)


# --------------------------------------------------------------------------
class Joint:
    def __init__(self, name, c, F, K, dirF, dirK, r, f, wl, wall,
                 sweep=30.0, alphaF=ALPHA, alphaK=ALPHA):
        self.name, self.c, self.F, self.K = name, np.asarray(c, float), F, K
        self.dirF, self.dirK = unit(dirF), unit(dirK)
        self.r, self.f, self.wl, self.wall = r, f, wl, wall
        self.z0 = 0.4
        self.zf = self.z0 + f * KS
        self.zw = self.zf + wl
        self.R = r + f + G + wall
        self.Rw = self.R + G + 3.0
        self.sweep, self.alphaF, self.alphaK = sweep, alphaF, alphaK

    def cone(self, rho):
        return self.zw + (rho - self.r) * KS

    def _profile_pts(self):
        r, f = self.r, self.f
        return [(0, 0), (r + f - 0.3, 0), (r + f, 0.3), (r + f, self.z0), (r, self.zf),
                (r, self.zw), (r + (TOP - self.zw) / KS, TOP), (0, TOP)]

    def T(self, m):
        return m.translate((float(self.c[0]), float(self.c[1]), 0))

    def pin(self):
        return self.T(poly(self._profile_pts()).revolve(Q))

    def keepout(self):
        prof = poly(self._profile_pts()) ^ CS.square((self.R, TOP + 5))
        prof = prof.offset(G, JoinType.Round, 2.0, 64)
        rb = self.r + self.f + G
        prof = prof + poly([(0, -1), (rb + 1.35, -1), (rb, 0.35), (0, 0.35)])
        return self.T(prof.revolve(Q))

    def ring(self):
        R = self.R
        return self.T(poly([(0, 0), (R - 0.3, 0), (R, 0.3), (R, TOP), (0, TOP)]).revolve(Q))

    def fcut(self):
        a = M.cylinder(BIGZ + 2, self.R + G, self.R + G, Q).translate((0, 0, -1))
        b = M.cylinder(1.35, self.R + G + 1.35, self.R + G, Q).translate((0, 0, -1))
        return self.T(a + b)

    def cap_region(self):
        a = M.cylinder(BIGZ, self.R, self.R, Q)
        w = ext(wedge((0, 0), self.dirF, self.alphaF) ^ CS.circle(self.R + G + 1.2, Q))
        return self.T(a + w)

    def maskF(self):   # where F's own body may be near this joint
        return wedge(self.c, self.dirF, self.alphaF) + (CS.square((2000, 2000), True) - circ(self.c, self.Rw))

    def maskK(self):
        return wedge(self.c, self.dirK, self.alphaK) + (CS.square((2000, 2000), True) - circ(self.c, self.Rw))


class Part:
    def __init__(self, name, body, extras=None, kind='spine'):
        self.name, self.body = name, body
        self.extras = extras or []
        self.kind = kind
        self.cuts = []

    def raw(self):
        s = self.body
        for e in self.extras:
            s = s + e
        return s


def jsize(t):
    """Interpolate joint size: t=0 big, t=1 small."""
    big = (2.6, 1.5, 1.6, 1.8); small = (1.8, 1.0, 1.4, 1.6)
    return tuple(b + (s - b) * t for b, s in zip(big, small))


MED = (2.3, 1.3, 1.5, 1.7)
BIG = jsize(0)


# --------------------------------------------------------------------------
def roof_trim(m, a, b, Hr, w, s1=0.30, s2=0.95, k=0.62):
    """Gable roof along line a->b: two facets per side."""
    u = unit(np.asarray(b) - np.asarray(a)); n = perp(u)
    d0 = k * w
    Hr2 = Hr - s1 * d0 + s2 * d0
    for s, H in ((s1, Hr), (s2, Hr2)):
        for sg in (1, -1):
            nv = np.array([-sg * s * n[0], -sg * s * n[1], -1.0])
            off = -H - sg * s * float(n @ np.asarray(a))
            L = np.linalg.norm(nv)
            m = m.trim_by_plane(tuple(nv / L), off / L)
    return m


def spine_body(cf, cb, w, Hr, Rb, Rf, front_extra=0.0):
    """Segment between front joint cf and back joint cb (cb may be None for tip)."""
    cf = np.asarray(cf, float); cb = np.asarray(cb, float)
    u = unit(cf - cb); n = perp(u); L = np.linalg.norm(cf - cb)
    pts = []
    for t, ww in ((0.35, w), (0.62, w * 0.92)):
        c = cb + u * L * t
        pts += [c + n * ww, c - n * ww]
    cs = poly(pts) + circ(cb, Rb + G + 1.6, 64) + circ(cf, Rf * 0.7, 64)
    cs = cs.hull()
    m = ext(cs, BIGZ, 0.0)
    m = roof_trim(m, cb, cf, Hr, w)
    return m


def spike(cb, cf, t, Hr, h=4.5, lw=1.6, ll=2.8, lean=1.6):
    cb = np.asarray(cb, float); cf = np.asarray(cf, float)
    u = unit(cf - cb); n = perp(u)
    c = cb + (cf - cb) * t
    z = Hr - 1.6
    pts = []
    for q in (c + u * ll, c - u * ll, c + n * lw, c - n * lw):
        pts.append((q[0], q[1], z))
    a = c - u * lean
    pts.append((a[0], a[1], Hr + h))
    return hull(pts)


# ==========================================================================
# Layout
# ==========================================================================
SEGS = [  # name, length, half-width, ridge height, bend at back joint (deg)
    ('neck1', 15.5, 8.0, 13.0, 9),
    ('neck2', 15.5, 8.5, 13.5, 7),
    ('neck3', 16.0, 9.0, 14.0, -6),
    ('chest', 32.0, 21.0, 16.5, 0),
    ('belly1', 18.0, 14.5, 15.5, -7),
    ('belly2', 18.0, 14.0, 15.0, -9),
    ('hips', 24.0, 16.0, 15.0, -11),
]
NTAIL = 9
for i in range(NTAIL):
    t = i / (NTAIL - 1)
    SEGS.append((f'tail{i+1}', 16.2 - 3.0 * t, 11.0 - 4.5 * t, 14.0 - 3.0 * t, -14))
SEGS.append(('tailtip', 0, 0, 11.0, 0))

HEAD_TURN = 0.0
WING_SWEEP = 25.0


def build_layout():
    joints = []
    pos = np.array([0.0, 0.0])
    heading = np.array([-1.0, 0.0])      # direction from head toward tail
    names = ['head'] + [s[0] for s in SEGS]
    jcs = [pos.copy()]
    seglen = []
    # joint sizes: J0..J3 medium, J4..J7 big, tail joints shrink
    nj = len(SEGS)  # joints J0..J(n-1): Ji between names[i] and names[i+1]
    sizes = []
    for i in range(nj):
        if i <= 3:
            sizes.append(MED)
        elif i <= 7:
            sizes.append(BIG)
        else:
            sizes.append(jsize((i - 7) / (nj - 8)))
    Rs = [s[0] + s[1] + G + s[3] for s in sizes]
    for k, (name, L, w, Hr, bend) in enumerate(SEGS[:-1]):
        Rf, Rb = Rs[k], Rs[k + 1]
        L = max(L, Rf + Rb + 2 * G + 2.6)
        seglen.append(L)
        pos = pos + heading * L
        jcs.append(pos.copy())
        heading = rot(heading, bend)
    tip_dir = heading
    return names, jcs, sizes, Rs, tip_dir


def make_dragon():
    names, jcs, sizes, Rs, tip_dir = build_layout()
    parts = {}
    joints = []
    nj = len(jcs)
    # ---- spine joints
    for i in range(nj):
        F, K = names[i], names[i + 1]
        c = jcs[i]
        if i == 0:
            dirF = np.array([1.0, 0.0])
        else:
            dirF = jcs[i - 1] - c
        dirK = (jcs[i + 1] - c) if i + 1 < nj else tip_dir
        sw = 20.0 if i == 0 else 30.0
        joints.append(Joint(f'J{i}', c, F, K, dirF, dirK, *sizes[i], sweep=sw))
    J = {j.name: j for j in joints}

    # ---- spine parts
    for k, (name, L, w, Hr, bend) in enumerate(SEGS):
        cf = jcs[k]
        if name == 'tailtip':
            u = unit(tip_dir); fr = Frame(cf, -u)  # forward = toward body
            Rf = Rs[k]
            stem = poly([fr.p(0, 4.3), fr.p(0, -4.3), fr.p(-12, -4.6), fr.p(-12, 4.6)]) + circ(cf, Rf * 0.75, 64)
            stem = stem.hull()
            spade = poly([fr.p(-8, 0), fr.p(-15, 12.5), fr.p(-21, 9.5), fr.p(-30, 0), fr.p(-21, -9.5), fr.p(-15, -12.5)]).hull()
            m = ext(stem, BIGZ, 0) + ext(spade, BIGZ, 0)
            m = roof_trim(m, fr.p(-30, 0), cf, Hr, 9.0)
            parts[name] = Part(name, m, [spike(fr.p(-30, 0), cf, 0.62, Hr - 1.5, h=3.0)])
            continue
        cb = jcs[k + 1]
        m = spine_body(cf, cb, w, Hr, Rs[k + 1], Rs[k])
        ex = []
        if name not in ('chest',):
            ex.append(spike(cb, cf, 0.5, Hr, h=4.0 if 'tail' in name else 4.8))
        else:
            ex.append(spike(cb, cf, 0.3, Hr, h=5.5))
            ex.append(spike(cb, cf, 0.72, Hr, h=5.0))
        parts[name] = Part(name, m, ex)

    # ---- chest extras: front legs + wing joints
    ci = names.index('chest')
    cfj, cbj = jcs[ci - 1], jcs[ci]
    cc = (cfj + cbj) / 2; cu = unit(cfj - cbj)
    chf = Frame(cc, cu)
    for side in (1, -1):
        legs = [
            bar(chf, (10, 11 * side), (17, 25 * side), 4.0, 3.2, 9.0, 7.5),
            bar(chf, (17, 25 * side), (25, 29 * side), 3.2, 2.6, 7.5, 6.0),
        ]
        foot = np.array([25, 29 * side])
        for d in ((7.5, -1.5), (6.5, 4.0), (2.5, 7.5)):
            legs.append(bar(chf, foot, foot + np.array([d[0], d[1] * side]), 1.7, 0.45, 5.0, 2.2, tip=1.2))
        parts['chest'].extras += legs
    # hips legs
    hi = names.index('hips')
    hf_, hb_ = jcs[hi - 1], jcs[hi]
    hfr = Frame((hf_ + hb_) / 2, unit(hf_ - hb_))
    for side in (1, -1):
        legs = [
            bar(hfr, (1, 11 * side), (9, 25 * side), 5.0, 3.6, 10.0, 8.0),
            bar(hfr, (9, 25 * side), (-3, 30 * side), 3.6, 2.8, 8.0, 6.0),
        ]
        foot = np.array([-3, 30 * side])
        for d in ((8.5, 2.0), (6.0, 7.0), (1.5, 9.0)):
            legs.append(bar(hfr, foot, foot + np.array([d[0], d[1] * side]), 1.7, 0.45, 5.0, 2.2, tip=1.2))
        parts['hips'].extras += legs

    # ---- head
    hj = J['J0']
    fr = Frame(hj.c, rot(hj.dirF, HEAD_TURN))
    def sym(pts):
        out = []
        for x, y, z in pts:
            out.append(fr.p3(x, y, z))
            if y != 0:
                out.append(fr.p3(x, -y, z))
        return out
    skull = hull(sym([(-7.6, 5.2, 0), (-4, 10.0, 0), (4, 13, 0), (14, 12, 0), (21, 9, 0),
                      (-6.8, 4.4, 9), (-3, 8.6, 9), (4, 11.5, 9), (14, 10.5, 9), (21, 7.5, 9),
                      (-5, 3, 15), (3, 6.5, 15.5), (12, 5, 15),
                      (-3, 0, 16.8), (8, 0, 17.4)]))
    snout = hull(sym([(16, 9, 0), (34, 6.8, 0), (44, 4.2, 0), (47.5, 1.6, 0),
                      (17, 7.5, 6.5), (34, 5.2, 6.5), (44, 3.0, 6),
                      (18, 4.6, 10), (36, 2.6, 9.4), (43, 1.2, 7.8),
                      (20, 0, 11.6), (35, 0, 10.6)]))
    head_body = skull + snout
    ex = []
    for s in (1, -1):
        ex.append(bar(fr, (-1, 9.0 * s), (-17, 23 * s), 3.6, 0.6, 14.5, 3.0, tip=2.0))
        ex.append(bar(fr, (9, 10.5 * s), (-4, 19.5 * s), 2.4, 0.5, 8.0, 2.0, tip=1.5))
        ex.append(bar(fr, (26, 6.5 * s), (20, 12.5 * s), 1.6, 0.4, 5.0, 1.8, tip=1.0))
    head = Part('head', head_body, ex, kind='head')
    for s in (1, -1):
        e = fr.p(10.5, 9.0 * s)
        head.cuts.append(M.cylinder(12, 0.9, 3.4, 48).translate((e[0], e[1], 8.2)))
        n_ = fr.p(41.5, 2.2 * s)
        head.cuts.append(M.cylinder(8, 0.35, 1.6, 32).translate((n_[0], n_[1], 6.6)))
    head.adds = []
    for s in (1, -1):
        e = fr.p(10.5, 9.0 * s)
        head.adds.append(M.cylinder(2.6, 1.15, 0.15, 24).translate((e[0], e[1], 8.2)))
    parts['head'] = head

    # ---- wings
    for s, wname in ((1, 'wingL'), (-1, 'wingR')):
        wj_c = chf.p(-5, 18.5 * s)
        out = chf.l * s
        wfr = Frame(wj_c, cu)
        def P(x, y):
            return np.array([x, y * s])
        dirF = rot(out, 6 * s)
        joints.append(Joint(f'W{wname[-1]}', wj_c, wname, 'chest', dirF, cc - wj_c, *BIG,
                            sweep=WING_SWEEP))
        jR = joints[-1].R
        hubpts = []
        for a in np.linspace(0, 2 * math.pi, 24, endpoint=False):
            hubpts.append(wfr.p3((jR + G + 2.6) * math.cos(a), (jR + G + 2.6) * math.sin(a), 0))
        for a in np.linspace(0, 2 * math.pi, 8, endpoint=False) + math.pi / 8:
            hubpts.append(wfr.p3((jR + G + 1.4) * math.cos(a), (jR + G + 1.4) * math.sin(a), 10.5))
        hubpts.append(wfr.p3(0, 0, 15.0))
        hub = hull(hubpts)
        W = P(5, 52)
        T = [P(-2, 77), P(-27, 71), P(-46, 54), P(-54, 33)]
        E = P(-31, 13)
        bones = [bar(wfr, P(0, 5), W, 3.8, 2.7, 12.0, 6.8)]
        for tp, (wa, ha) in zip(T, ((2.3, 6.2), (2.1, 5.8), (2.0, 5.4), (1.9, 5.0))):
            bones.append(bar(wfr, W, tp, wa, 0.8, ha, 3.0, tip=1.4))
        bones.append(bar(wfr, W, P(17, 58), 2.2, 0.5, 6.2, 2.4, tip=2.2))
        # membrane outline
        outline = [P(0, 0), P(4, 6), W, T[0]]
        chain = T + [E]
        for a_, b_ in zip(chain[:-1], chain[1:]):
            mid = (a_ + b_) / 2
            inward = unit(W - mid)
            dep = 0.17 * np.linalg.norm(b_ - a_)
            for t in np.linspace(0.1, 0.9, 9):
                outline.append(a_ + (b_ - a_) * t + inward * dep * math.sin(math.pi * t))
            outline.append(b_)
        outline.append(P(-9, 3))
        mem_cs = CS([[tuple(wfr.p(*q)) for q in outline]])
        if mem_cs.area() < 1:
            mem_cs = CS([[tuple(wfr.p(*q)) for q in outline[::-1]]])
        membrane = mem_cs.extrude(2.0)
        # faceted vein ridges on membrane
        veins = []
        for tp in T[1:]:
            mid = W + (tp - W) * 0.0
        parts[wname] = Part(wname, hub, bones + [membrane], kind='wing')

    return parts, joints
