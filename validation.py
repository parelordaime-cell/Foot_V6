# -*- coding: utf-8 -*-
import engine


def valider_cotes_saisies(cotes, marche=None):
    clean = {"1": None, "N": None, "2": None}
    if isinstance(cotes, dict):
        for k in "1N2":
            val = engine.nombre(str(cotes.get(k))) if isinstance(cotes.get(k), str) else cotes.get(k)
            if isinstance(val, (int, float)) and val > 1.0:
                clean[k] = float(val)
    alertes = engine.controle_cotes(clean, marche)
    return clean, alertes


def est_analyse_fiable(res):
    if not isinstance(res, dict) or not res.get("ok"):
        return False
    bt = res.get("backtest") or {}
    return res.get("niveau") == engine.OK and bool(bt.get("valide"))
