# -*- coding: utf-8 -*-
from datetime import date, datetime
import engine


def charger_et_mettre_a_jour_journal(finis=None, ev_espn=None):
    rows = engine.lire_journal()
    index = {x["id"]: x for x in (finis or []) if isinstance(x, dict) and "id" in x}
    rows = engine.maj_journal(rows, index, date.today(), ev_espn=ev_espn or [])
    engine.ecrire_journal_atomique(rows)
    return rows


def enregistrer_analyse_journal(res):
    if not isinstance(res, dict) or not res.get("ok"):
        return
    rows = engine.lire_journal()
    cotes = res.get("cotes") or {}
    val_details = res.get("value_details") or {}
    cand = [
        (item.get("value_pct"), k)
        for k, item in val_details.items()
        if item.get("statut") == "VALUE_CALCULEE" and item.get("value_pct") is not None
    ]
    sel_j = cote_j = plancher_j = val_j = ""
    if cand:
        v_max, sel_j = max(cand)
        cote_j = round(cotes.get(sel_j), 3) if cotes.get(sel_j) else ""
        cp = (val_details.get(sel_j) or {}).get("cote_plancher")
        plancher_j = round(cp, 3) if cp else ""
        val_j = round(v_max, 2)

    bd, be, btot = res.get("buts_attendus", (0.0, 0.0, 0.0))
    stats_sec = res.get("stats_secondaires") or {}
    c_d, c_e, c_tot = stats_sec.get("corners", (0, 0, 0))
    f_d, f_e, f_tot = stats_sec.get("fautes", (0, 0, 0))
    j_d, j_e, j_tot = stats_sec.get("jaunes", (0, 0, 0))
    r_d, r_e, r_tot = stats_sec.get("rouges", (0, 0, 0))
    pm = res.get("probas_modele") or {}
    pf = res.get("probas_retenues") or {}

    rows.append({
        "horodatage": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "code": res.get("code", ""),
        "match_id": res.get("match_id", ""),
        "date_match": res.get("date_match", ""),
        "domicile": res.get("domicile", ""),
        "exterieur": res.get("exterieur", ""),
        "absents_domicile": res.get("absents_dom_txt", ""),
        "absents_exterieur": res.get("absents_ext_txt", ""),
        "buts_att_dom": round(bd, 2),
        "buts_att_ext": round(be, 2),
        "buts_att_total": round(btot, 2),
        "corners_att_dom": c_d,
        "corners_att_ext": c_e,
        "corners_att_total": c_tot,
        "fautes_att_dom": f_d,
        "fautes_att_ext": f_e,
        "fautes_att_total": f_tot,
        "jaunes_att_dom": j_d,
        "jaunes_att_ext": j_e,
        "jaunes_att_total": j_tot,
        "rouges_att_dom": r_d,
        "rouges_att_ext": r_e,
        "rouges_att_total": r_tot,
        "p1": round(pf.get("1", 0.0), 4),
        "pN": round(pf.get("N", 0.0), 4),
        "p2": round(pf.get("2", 0.0), 4),
        "pm1": round(pm.get("1", 0.0), 4),
        "pmN": round(pm.get("N", 0.0), 4),
        "pm2": round(pm.get("2", 0.0), 4),
        "cote1": cotes.get("1") or "",
        "coteN": cotes.get("N") or "",
        "cote2": cotes.get("2") or "",
        "selection": sel_j,
        "cote_selection": cote_j,
        "cote_plancher": plancher_j,
        "value_pct": val_j,
        "decision": res.get("decision", ""),
        "confiance": res.get("confiance", 0),
        "resultat": "",
    })
    engine.ecrire_journal_atomique(rows)
