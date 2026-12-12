"""Algoritma mini project dalam Python, mengikuti lib/ekg.dart:
filter Zaskia, deteksi artefak, tingkat artefak, Pan-Tompkins, buang detak sisipan, metrik heart rate."""
import math
import numpy as np


# ------------------------------------------------------------ filter (biquad RBJ, maju-mundur)
def _biquad(jenis, f0, fs, q=0.7071):
    w = 2 * math.pi * f0 / fs; c = math.cos(w); al = math.sin(w) / (2 * q)
    b = {"hp": [(1 + c) / 2, -(1 + c), (1 + c) / 2], "lp": [(1 - c) / 2, 1 - c, (1 - c) / 2]}.get(jenis, [1, -2 * c, 1])
    a0 = 1 + al
    return [v / a0 for v in b], [1.0, -2 * c / a0, (1 - al) / a0]


def _lewat(x, ba):
    b, a = ba; g = sum(b) / sum(a); y = np.empty(len(x))
    x1 = x2 = x[0]; y1 = y2 = x[0] * g
    for i, v in enumerate(x):
        o = b[0] * v + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
        x2, x1, y2, y1 = x1, v, y1, o; y[i] = o
    return y


def _mm(x, ba):
    return _lewat(_lewat(x, ba)[::-1], ba)[::-1]


def filter_zaskia(x, fs):
    x = np.asarray(x, float); n = len(x); p = min(n - 1, round(2 * fs))
    v = np.r_[2 * x[0] - x[p:0:-1], x, 2 * x[-1] - x[n - 2:n - 2 - p:-1]]
    tahap = [_biquad("hp", 0.5, fs)]
    if 40 < 0.45 * fs: tahap.append(_biquad("lp", 40, fs))
    if 50 < 0.45 * fs: tahap.append(_biquad("notch", 50, fs, 30))
    for ba in tahap: v = _mm(v, ba)
    y = v[p:p + n]
    return y - np.sort(y)[n // 2]


# ------------------------------------------------------------ deteksi artefak
def _pers(v, p):
    u = np.sort(v); return u[int(round(p * (len(u) - 1)))]


def deteksi_artefak(x, fs):
    n = len(x); m1 = round(fs); pref = np.r_[0, np.cumsum(x)]
    i = np.arange(n); a = np.maximum(0, i - m1 // 2); z = np.minimum(n, i + m1 // 2 + 1)
    y = x - (pref[z] - pref[a]) / (z - a)
    tinggi = _pers(np.abs(y), .99); dy = np.diff(y); ambang = max(3 * _pers(np.abs(dy), .5), .02 * tinggi)
    med = lambda a_, z_: _pers(x[max(0, a_):min(n, z_)], .5)
    w = round(.25 * fs); hop = round(.1 * fs); t = np.zeros(n, bool); r15 = round(.15 * fs)
    for a_ in range(0, n - w + 1, hop):
        d = dy[a_:a_ + w - 1]; d = d[np.abs(d) >= ambang]; s = np.sign(d)
        balik = int(np.sum(s[1:] != s[:-1]))
        p = a_ + w // 2
        simpang = abs(med(p - r15, p + r15) - med(p - m1, p + m1)) / (tinggi + 1e-9)
        if balik >= 6 or simpang > .25: t[a_:a_ + w] = True
    seg = []; mu = None
    for k in range(n + 1):
        on = k < n and t[k]
        if on and mu is None: mu = k
        if not on and mu is not None: seg.append([mu / fs, k / fs]); mu = None
    g = []
    for s in seg:
        if g and s[0] - g[-1][1] < .4: g[-1][1] = s[1]
        else: g.append(s)
    dur = n / fs
    return [(max(0, a_ - .15), min(dur, b + .15)) for a_, b in g if b - a_ >= .3]


def tingkat_artefak(y, fs, art):
    if not art: return []
    sisa = deteksi_artefak(y, fs)
    bersih = np.ones(len(y), bool)
    for a, b in art: bersih[int(round(a * fs)):int(round(b * fs))] = False
    acuan = _pers(np.abs(y[bersih]), .99) if bersih.sum() > fs else _pers(np.abs(y), .99)
    out = []
    for a, b in art:
        s = y[int(round(a * fs)):max(int(round(a * fs)) + 1, int(round(b * fs)))]
        r = _pers(np.abs(s), .99) / (acuan + 1e-9)
        masih = any(t0 < b and t1 > a for t0, t1 in sisa)
        out.append("lurus" if r < 1.0 and not masih else ("ringan" if r < 1.4 else "parah"))
    return out


# ------------------------------------------------------------ Pan-Tompkins
def pan_tompkins(y, fs):
    n = len(y)
    if n < fs: return []
    bp = _mm(_mm(y, _biquad("hp", 5, fs)), _biquad("lp", 15, fs))
    d = np.zeros(n); d[2:-2] = (-bp[:-4] - 2 * bp[1:-3] + 2 * bp[3:-1] + bp[4:]) * fs / 8
    h = round(.15 * fs) // 2; pref = np.r_[0, np.cumsum(d * d)]
    i = np.arange(n); a = np.maximum(0, i - h); z = np.minimum(n, i + h + 1); mwi = (pref[z] - pref[a]) / (z - a)
    amb = .3 * np.sort(mwi)[min(n - 1, int(n * .98))]
    w = round(.075 * fs); h1 = round(fs / 2)
    pk, mir, tin = [], [], []
    for k in range(1, n - 1):
        if not (mwi[k] > mwi[k - 1] and mwi[k] >= mwi[k + 1]) or mwi[k] < amb: continue
        a_ = max(0, k - w); z_ = min(n, k + w + 1)
        dasar = np.sort(y[max(0, k - h1):min(n, k + h1)])[len(y[max(0, k - h1):min(n, k + h1)]) // 2]
        r = a_ + int(np.argmax(np.abs(y[a_:z_] - dasar))); m = float(np.max(np.abs(d[a_:z_]))); t = abs(y[r] - dasar)
        if pk and r - pk[-1] < round(.25 * fs):
            if m > mir[-1]: pk[-1], mir[-1], tin[-1] = r, m, t
            continue
        if pk:
            aT = np.sort(tin[-8:])[len(tin[-8:]) // 2]; aM = np.sort(mir[-8:])[len(mir[-8:]) // 2]
            if r - pk[-1] < round(.4 * fs) and (m < .7 * mir[-1] or t < .7 * aT): continue
            if t < .4 * aT and m < .5 * aM: continue
        pk.append(r); mir.append(m); tin.append(t)
    return pk


def buang_sisipan(r, fs):
    r = list(r)
    while len(r) >= 4:
        med = np.sort(np.diff(r) / fs)[(len(r) - 1) // 2]; buang = None
        for k in range(1, len(r) - 1):
            a = (r[k] - r[k - 1]) / fs; b = (r[k + 1] - r[k]) / fs
            if max(a, b) < .6 * med and .8 * med <= a + b <= 1.25 * med: buang = k; break
        if buang is None: break
        r.pop(buang)
    return r


# ------------------------------------------------------------ alur mini project
def deteksi_detak(x, fs, bersihkan=True):
    """bersihkan=False: artefak ikut dihitung. True: alur mini project (segmen artefak dibuang).
    Mengembalikan (indeks R, segmen yang dibuang)."""
    y = filter_zaskia(x, fs)
    if not bersihkan:
        return pan_tompkins(y, fs), []
    art = deteksi_artefak(x, fs); tk = tingkat_artefak(y, fs, art)
    buang = [s for s, t in zip(art, tk) if t != "lurus"]
    r, awal = [], 0.0
    for a, b in buang + [(len(x) / fs, len(x) / fs)]:
        m, z = round(awal * fs), round(a * fs)
        if z - m >= 1.5 * fs:
            r += [m + i for i in pan_tompkins(y[m:z], fs) if (m + i) / fs > awal + .2 or awal == 0]
        awal = b
    return buang_sisipan(r, fs), buang


def metrik_hr(r, fs, buang=()):
    """Metrik seperti statistik Heart Rate CardioSense, dari interval R-R yang tidak melewati bagian dibuang."""
    rr = [(b - a) / fs for a, b in zip(r, r[1:]) if not any(a / fs < s2 and b / fs > s1 for s1, s2 in buang)]
    if not rr: return None
    hr = 60 / np.array(rr)
    return {"total_beat": len(r), "hr_rata": float(hr.mean()), "hr_max": float(hr.max()), "hr_min": float(hr.min()),
            "takikardia_persen": float((hr > 100).mean() * 100), "bradikardia_persen": float((hr < 60).mean() * 100),
            "rr_max_ms": float(max(rr) * 1000), "jeda_2000ms": int(sum(v > 2 for v in rr))}
