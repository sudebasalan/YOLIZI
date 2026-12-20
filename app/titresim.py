"""Çukur kaydının titreşim dalgası: kameranın gördüğü anın 1 sn öncesi ile 2,5 sn sonrası.

Telefon gerçek ölçümünü yollar. Simülasyonda yalnız tepe değeri vardır; dalga ondan üretilir ve "temsilî" diye işaretlenir."""
import json
import random

from . import config as C

STEP, BEFORE, AFTER = 0.05, 1.0, 2.5
AT, SIZE = round(BEFORE / STEP), round((BEFORE + AFTER) / STEP)


def window(samples, seen_at):
    """(zaman, g) ölçümlerinden sabit aralıklı pencere; her aralıkta en sert değer kalır. Hiç ölçüm yoksa None."""
    out, any_ = [0.0] * SIZE, False
    for t, g in samples:
        n = int((t - seen_at + BEFORE) // STEP)
        if 0 <= n < SIZE:
            any_ = True
            if abs(g) > abs(out[n]):
                out[n] = round(g, 2)
    return out if any_ else None


def peak(trace):
    """Kamera gördükten sonraki en sert sarsıntı."""
    return max(abs(g) for g in trace[AT:])


def example(seed, top):
    """Yol pürüzü, üstüne ön ve arka tekerleğin sönümlenen darbesi."""
    rng = random.Random(seed)
    hit = top >= C.VIBRATION_G
    out = [rng.gauss(0, 0.05 if hit else 0.4) for _ in range(SIZE)]
    if hit:
        front = AT + rng.randint(8, 16)
        for start, force in ((front, 1.0), (front + 13, 0.6)):
            for k in range(12):
                if start + k < SIZE:
                    out[start + k] += force * (-0.68) ** k
    limit = top / max(abs(g) for g in out)
    return [round(g * limit, 2) for g in out]


def describe(observations):
    """En son sarsıntılı geçişin dalgası; yoksa en son ölçümünki. Gerçek ölçüm varsa temsilî olan gösterilmez."""
    real = [o for o in observations if o["trace"]]
    pool = real or [o for o in observations if o["vibration"] is not None and o["source"] == "simulasyon"]
    if not pool:
        return None
    strong = [o for o in pool if (o["vibration"] or 0) >= C.VIBRATION_G]
    o = (strong or pool)[-1]
    trace = json.loads(o["trace"]) if real else example(o["id"], o["vibration"])
    return {"dalga": trace, "adim": STEP, "an": AT, "tepe": round(peak(trace), 2), "esik": C.VIBRATION_G,
            "temsili": not real, "olculen": len(pool), "sarsilan": len(strong)}
