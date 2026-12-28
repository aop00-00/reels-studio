"""Pega las palabras transcritas a la voz que se oye.

Junto a una pausa larga el transcriptor se equivoca de dos formas: deja silencio dentro de la primera palabra,
o la pone antes de la pausa («En … cuatro años»). Al acortar la pausa, el montaje cortaría esa palabra."""

PASO = 50          # mediciones de volumen por segundo
PAUSA = 0.6        # desde aquí una pausa puede haber separado una palabra de su frase
COLCHON = 0.06     # las consonantes suaves suenan antes de lo que mide el volumen


def volumen(audio, sr=16000):
    import numpy as np
    h = sr // PASO
    n = len(audio) // h
    return 20 * np.log10(np.sqrt((audio[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-6)


def con_voz(e, pals):
    """Qué mediciones son voz. Devuelve None si el ruido de la toma no deja distinguirla."""
    import numpy as np
    dichas = np.concatenate([e[int(w["i"] * PASO):int(w["f"] * PASO) + 1] for w in pals])
    if not len(dichas):
        return None
    tope = float(np.percentile(dichas, 90))
    piso = max(float(np.percentile(e, 10)), tope - 60)
    if tope - piso < 15:
        return None
    # el ruido cambia a lo largo de una toma: cuenta el de los 3 segundos de alrededor
    v, m = np.zeros(len(e), bool), PASO // 2
    for a in range(0, len(e), m):
        ventana = e[max(0, a - PASO - m):a + PASO + 2 * m]
        ventana = ventana[ventana > -90]  # el silencio digital no dice cuánto ruido hay
        cerca = float(np.percentile(ventana, 10)) if len(ventana) else tope
        v[a:a + m] = e[a:a + m] > max(min(cerca + 8, tope - 10), tope - 22)
    # un chasquido no es voz, y la pausa de una «p» o una «t» no la interrumpe
    for valor, corto in ((False, 0.12), (True, 0.06)):
        cambios = np.flatnonzero(np.diff(v.astype(int))) + 1
        for a, b in zip([0, *cambios], [*cambios, len(v)]):
            if v[a] == valor and 0 < a and b < len(v) and b - a < corto * PASO:
                v[a:b] = not valor
    return v


def ajustar(pals, audio, sr=16000):
    """Corrige los tiempos en el sitio; las palabras y su orden no cambian."""
    if not pals:
        return pals
    v = con_voz(volumen(audio, sr), pals)
    if v is None:
        return pals
    fin = len(v)

    def cuadro(s):
        return min(fin - 1, max(0, round(s * PASO)))

    def atras(s, limite):
        """Desde s hacia atrás, dónde empieza la voz que llega hasta ahí."""
        k = cuadro(s)
        while k > cuadro(limite) and v[k - 1]:
            k -= 1
        return k / PASO

    def adelante(s, limite):
        k = cuadro(s)
        while k < cuadro(limite) and v[k]:
            k += 1
        return k / PASO

    def repartir(grupo, a, b):
        total, t = sum(len(w["t"]) for w in grupo), a
        for w in grupo:
            w["i"], t = t, t + (b - a) * len(w["t"]) / total
            w["f"] = t

    def ajena(grupo, de_antes):
        """El sitio donde quedó el grupo no tiene voz propia: está en silencio, o es la cola de la palabra de al lado."""
        a, b = cuadro(grupo[0]["i"]), min(fin, cuadro(grupo[-1]["f"]) + 1)
        dentro = v[a:b].tolist()
        if not de_antes:
            a, dentro = b - 1, dentro[::-1]
        if not any(dentro):
            return True
        pegada = a > 0 and v[a - 1] if de_antes else a + 1 < fin and v[a + 1]
        cambios = sum(x != y for x, y in zip(dentro, dentro[1:]))
        return bool(dentro[0] and pegada and cambios <= 1)

    for k in range(1, len(pals)):  # pausa entre k-1 y k
        x, y = pals[k - 1], pals[k]
        if y["i"] - x["f"] < PAUSA:
            continue
        for m in (1, 2, 3):  # las primeras palabras de la frase quedaron antes de la pausa
            g, previa = pals[max(0, k - m):k], pals[k - m - 1] if k > m else None
            if len(g) < m or previa and previa["t"][-1] not in ".?!…":
                continue
            a = atras(y["i"], x["f"])
            if y["i"] - a >= 0.08 * m and ajena(g, True):
                repartir(g, a, y["i"])
            break
        else:
            for m in (1, 2, 3):  # las últimas quedaron después
                g = pals[k:k + m]
                if len(g) < m or g[-1]["t"][-1] not in ".?!…":
                    continue
                b = adelante(x["f"], y["i"])
                if b - x["f"] >= 0.1 * m and ajena(g, False):
                    repartir(g, x["f"], b)
                break
    for k, w in enumerate(pals):
        antes, sigue = pals[k - 1]["f"] if k else 0, pals[k + 1]["i"] if k + 1 < len(pals) else fin / PASO
        a, b = cuadro(w["i"]), cuadro(w["f"])
        if not v[a:b].any():
            continue
        while not v[a]:
            a += 1
        while not v[b - 1]:
            b -= 1
        if a / PASO - w["i"] > COLCHON:
            w["i"] = a / PASO - COLCHON
        elif w["i"] - antes > 0.1:
            limite = max(antes, w["i"] - 0.3)
            x = atras(w["i"], limite)
            w["i"] = x if x > limite + 0.03 else w["i"]  # si no se apaga cerca, es ruido y no voz
        if w["f"] - b / PASO > 0.12:
            w["f"] = b / PASO + COLCHON
        elif sigue - w["f"] > 0.1:
            limite = min(sigue, w["f"] + 0.4)
            x = adelante(w["f"], limite)
            w["f"] = x if x < limite - 0.03 else w["f"]
    for w in pals:
        w["i"], w["f"] = round(w["i"], 3), round(max(w["f"], w["i"] + 0.02), 3)
    return pals
