# -*- coding: utf-8 -*-
import engine

_CACHE_SAISONS = {}


def charger_matchs_semaine_data(jours=7):
    """Retourne la liste des matchs formates pour la semaine (tous championnats confondus)."""
    bruts = engine.charger_matchs_semaine(jours=jours)
    return [engine.formater_match_ui(m) for m in bruts]


def charger_matchs_direct_et_imminents_data(heures=1.0):
    """Retourne les matchs en direct et ceux debutant dans moins d'une heure."""
    live = engine.charger_matchs_en_direct()
    imm = [m for _, _, m in engine.charger_matchs_imminents(heures=heures)]
    vus = set()
    combines = []
    for m in live + imm:
        mid = m.get("id")
        if mid and mid not in vus:
            vus.add(mid)
            combines.append(engine.formater_match_ui(m))
    combines.sort(key=lambda x: (x.get("utc_date", ""), x.get("code", ""), x.get("home", "")))
    return combines


def filtrer_matchs_texte(items, requete):
    q = (requete or "").strip().lower()
    if not q:
        return list(items or [])
    out = []
    for it in (items or []):
        hay = " ".join([
            str(it.get("code") or ""),
            str(it.get("competition") or ""),
            str(it.get("home") or ""),
            str(it.get("away") or ""),
            str(it.get("horaire_utc") or ""),
        ]).lower()
        if q in hay:
            out.append(it)
    return out


def charger_championnats_data():
    return engine.charger_championnats()


def charger_saison_cache(code):
    if code not in _CACHE_SAISONS:
        _CACHE_SAISONS[code] = engine.charger_matchs_avec_cache(code)
    return _CACHE_SAISONS[code]
