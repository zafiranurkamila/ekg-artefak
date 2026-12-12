"""Pengaruh level noise terhadap akurasi heart rate (permintaan Bapak).

Rekaman INCART (lead II, 257 Hz, 60 detik pertama) ditempel noise NSTDB (bw, ma, em) di 3 jendela
@ 6 detik (30% rekaman) pada SNR 10, 5, 0, -5, -10 dB (SNR dihitung di jendela noise).
Acuan: metrik dari detak anotasi dokter. Dibandingkan: tanpa pembersihan (artefak ikut) dan
alur mini project (segmen artefak dibuang). Hasil: assets/uji_level_noise.json

Jalankan: python tools/uji_level_noise.py   (data diambil langsung dari PhysioNet)
"""
import json, os, sys
import numpy as np
import wfdb
from scipy.signal import resample_poly

sys.path.insert(0, os.path.dirname(__file__))
from algoritma_ekg import deteksi_detak, metrik_hr

FS, DUR = 257, 60
REKAMAN = ["I01", "I05", "I10", "I20", "I30"]
JENDELA = [(10, 16), (30, 36), (45, 51)]
LEVEL = [10, 5, 0, -5, -10]
BEAT = set("NLRejAaJSVEFP/fQ")
METRIK = ["hr_rata", "hr_max", "hr_min", "takikardia_persen", "bradikardia_persen", "rr_max_ms", "total_beat"]


def main():
    noise = {}
    for j in ("bw", "ma", "em"):
        v = wfdb.rdrecord(j, pn_dir="nstdb", sampfrom=360 * 60, sampto=360 * 60 + 360 * 60, channels=[0]).p_signal[:, 0]
        v = resample_poly(v, FS, 360); noise[j] = v - v.mean()
    hasil = {j: {str(L): {"tanpa": [], "dengan": []} for L in LEVEL} for j in noise}
    acuan_semua = []
    for rec in REKAMAN:
        x = wfdb.rdrecord(rec, pn_dir="incartdb", sampto=FS * DUR, channel_names=["II"]).p_signal[:, 0].astype(float)
        ann = wfdb.rdann(rec, "atr", pn_dir="incartdb", sampto=FS * DUR)
        r_ref = [s for s, y in zip(ann.sample, ann.symbol) if y in BEAT]
        acuan = metrik_hr(r_ref, FS); acuan_semua.append(acuan)
        for j, nz in noise.items():
            for L in LEVEL:
                xn = x.copy(); pos = 0
                for a, b in JENDELA:
                    ia, ib = a * FS, b * FS; p = nz[pos:pos + ib - ia]; pos += ib - ia
                    xn[ia:ib] += p * np.sqrt(np.mean(x[ia:ib] ** 2) / (np.mean(p ** 2) * 10 ** (L / 10)))
                for mode, bersih in (("tanpa", False), ("dengan", True)):
                    r, buang = deteksi_detak(xn, FS, bersih)
                    m = metrik_hr(r, FS, buang)
                    hasil[j][str(L)][mode].append({k: m[k] - acuan[k] for k in METRIK} if m else None)
        print(rec, "selesai, HR acuan %.1f bpm" % acuan["hr_rata"])
    ringkas = {j: {L: {mode: {k: float(np.mean([abs(e[k]) for e in v if e])) for k in METRIK}
                          for mode, v in d.items()} for L, d in dj.items()} for j, dj in hasil.items()}
    keluar = {"rekaman": REKAMAN, "durasi_detik": DUR, "jendela_noise": JENDELA, "level_db": LEVEL,
              "hr_acuan_rata": float(np.mean([a["hr_rata"] for a in acuan_semua])),
              "galat_rata_abs": ringkas}
    os.makedirs("assets", exist_ok=True)
    json.dump(keluar, open("assets/uji_level_noise.json", "w"), indent=1)
    print("\nGalat rata-rata |HR rata-rata| (bpm): tanpa pembersihan -> dengan pembersihan")
    for j in ringkas:
        print(j.upper(), "  ".join(f"{L:+d} dB: {ringkas[j][str(L)]['tanpa']['hr_rata']:.1f} -> {ringkas[j][str(L)]['dengan']['hr_rata']:.1f}" for L in LEVEL))


if __name__ == "__main__":
    main()
