# -*- coding: utf-8 -*-
import os
import threading
import traceback

from kivy.clock import Clock
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

import engine
import journal as journal_mod
import providers
import validation

PALETTE = {
    "bg": (0.063, 0.086, 0.125, 1),
    "surface": (0.106, 0.145, 0.208, 1),
    "surface_2": (0.141, 0.192, 0.271, 1),
    "accent": (0.063, 0.725, 0.506, 1),
    "accent_2": (0.231, 0.510, 0.965, 1),
    "warn": (0.961, 0.620, 0.043, 1),
    "danger": (0.937, 0.267, 0.267, 1),
    "text": (0.945, 0.961, 0.976, 1),
    "muted": (0.580, 0.639, 0.722, 1),
    "border": (0.204, 0.267, 0.365, 1),
}


def _log_crash(exc):
    try:
        log_path = os.path.join(getattr(engine, "DOSSIER", os.getcwd()), "crash.log")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("=== CRASH ===\n")
            f.write(traceback.format_exc() + "\n")
    except Exception:
        pass


def _appliquer_fond(widget, couleur, rayon=12, bordure=None):
    with widget.canvas.before:
        Color(*couleur)
        rect = RoundedRectangle(pos=widget.pos, size=widget.size, radius=[rayon])
        line = None
        if bordure is not None:
            Color(*bordure)
            line = Line(rounded_rectangle=(widget.x, widget.y, widget.width, widget.height, rayon), width=1.1)

    def _maj_canvas(*_):
        rect.pos = widget.pos
        rect.size = widget.size
        if line is not None:
            line.rounded_rectangle = (widget.x, widget.y, widget.width, widget.height, rayon)

    widget.bind(pos=_maj_canvas, size=_maj_canvas)


class CarteMatch(BoxLayout):
    """Carte visuelle pour chaque match de la semaine ou du direct."""

    def __init__(self, match_item, on_select, **kwargs):
        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=64,
            padding=[10, 8],
            spacing=8,
            **kwargs,
        )
        _appliquer_fond(self, PALETTE["surface"], rayon=12, bordure=PALETTE["border"])

        code = (str(match_item.get("code") or "FOOT")).upper()[:5]
        badge_col = PALETTE["accent_2"] if match_item.get("status") in ("IN_PLAY", "PAUSED") else PALETTE["surface_2"]

        badge = Label(
            text=code,
            bold=True,
            font_size="12sp",
            color=PALETTE["text"],
            size_hint=(None, None),
            size=(54, 32),
            pos_hint={"center_y": 0.5},
        )
        _appliquer_fond(badge, badge_col, rayon=8)
        self.add_widget(badge)

        infos = BoxLayout(orientation="vertical", spacing=2)
        lbl_match = Label(
            text=f"{match_item.get('home', '?')} vs {match_item.get('away', '?')}",
            bold=True,
            font_size="13sp",
            color=PALETTE["text"],
            halign="left",
            valign="middle",
        )
        lbl_match.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))

        statut_txt = match_item.get("status") or "SCHEDULED"
        if statut_txt in ("IN_PLAY", "PAUSED"):
            meta_txt = f"EN DIRECT ({match_item.get('score', 'vs')}) • {match_item.get('horaire_utc', '')}"
            meta_col = PALETTE["accent"]
        else:
            meta_txt = f"{match_item.get('horaire_utc', '')} • {match_item.get('competition', '')}"
            meta_col = PALETTE["muted"]

        lbl_meta = Label(
            text=meta_txt,
            font_size="11sp",
            color=meta_col,
            halign="left",
            valign="middle",
        )
        lbl_meta.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))

        infos.add_widget(lbl_match)
        infos.add_widget(lbl_meta)
        self.add_widget(infos)

        btn = Button(
            text="Analyser",
            bold=True,
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["accent"],
            color=(0.04, 0.06, 0.09, 1),
            size_hint=(None, None),
            size=(78, 36),
            pos_hint={"center_y": 0.5},
        )
        btn.bind(on_press=lambda *_: on_select(match_item))
        self.add_widget(btn)


class SemaineScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(name="semaine", **kwargs)
        self.all_items = []
        self.active_mode_label = "Semaine (7j)"

        root = BoxLayout(orientation="vertical", padding=10, spacing=8)
        _appliquer_fond(root, PALETTE["bg"], rayon=0)

        header = BoxLayout(size_hint_y=None, height=48, spacing=8)
        titre_box = BoxLayout(orientation="vertical")
        lbl_titre = Label(
            text="FOOT V6 • MATCHS DE LA SEMAINE",
            bold=True,
            font_size="15sp",
            color=PALETTE["text"],
            halign="left",
            valign="middle",
        )
        lbl_titre.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))
        lbl_sous = Label(
            text="Tous championnats confondus • Aucun filtre requis",
            font_size="11sp",
            color=PALETTE["muted"],
            halign="left",
            valign="middle",
        )
        lbl_sous.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))
        titre_box.add_widget(lbl_titre)
        titre_box.add_widget(lbl_sous)
        header.add_widget(titre_box)

        self.btn_journal = Button(
            text="Journal",
            bold=True,
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["surface_2"],
            color=PALETTE["text"],
            size_hint=(None, None),
            size=(82, 36),
            pos_hint={"center_y": 0.5},
        )
        self.btn_journal.bind(on_press=self._aller_journal)
        header.add_widget(self.btn_journal)
        root.add_widget(header)

        tabs = BoxLayout(size_hint_y=None, height=38, spacing=8)
        self.btn_semaine = Button(
            text="Semaine (7j - Tout)",
            bold=True,
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["accent"],
            color=(0.04, 0.06, 0.09, 1),
        )
        self.btn_semaine.bind(on_press=lambda *_: self.charger_semaine_async())

        self.btn_direct = Button(
            text="Direct & < 1h",
            bold=True,
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["surface"],
            color=PALETTE["text"],
        )
        self.btn_direct.bind(on_press=lambda *_: self.charger_direct_async())
        tabs.add_widget(self.btn_semaine)
        tabs.add_widget(self.btn_direct)
        root.add_widget(tabs)

        filtres_box = BoxLayout(orientation="vertical", size_hint_y=None, height=82, spacing=6)
        _appliquer_fond(filtres_box, PALETTE["surface"], rayon=12, bordure=PALETTE["border"])
        filtres_box.padding = [8, 8]

        self.inp_recherche = TextInput(
            hint_text="Filtrer (equipe, pays, code : Arsenal, PL, FL1)...",
            multiline=False,
            size_hint_y=None,
            height=32,
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["surface_2"],
            foreground_color=PALETTE["text"],
            hint_text_color=PALETTE["muted"],
            padding=[8, 6],
        )
        self.inp_recherche.bind(text=self._sur_recherche)

        cotes_bar = BoxLayout(size_hint_y=None, height=32, spacing=6)
        self.inp_1 = TextInput(
            hint_text="Cote 1",
            multiline=False,
            input_filter="float",
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["surface_2"],
            foreground_color=PALETTE["text"],
            hint_text_color=PALETTE["muted"],
            padding=[8, 6],
        )
        self.inp_N = TextInput(
            hint_text="Cote N",
            multiline=False,
            input_filter="float",
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["surface_2"],
            foreground_color=PALETTE["text"],
            hint_text_color=PALETTE["muted"],
            padding=[8, 6],
        )
        self.inp_2 = TextInput(
            hint_text="Cote 2",
            multiline=False,
            input_filter="float",
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["surface_2"],
            foreground_color=PALETTE["text"],
            hint_text_color=PALETTE["muted"],
            padding=[8, 6],
        )
        cotes_bar.add_widget(self.inp_1)
        cotes_bar.add_widget(self.inp_N)
        cotes_bar.add_widget(self.inp_2)

        filtres_box.add_widget(self.inp_recherche)
        filtres_box.add_widget(cotes_bar)
        root.add_widget(filtres_box)

        self.lbl_etat = Label(
            text="Pret",
            font_size="12sp",
            color=PALETTE["muted"],
            size_hint_y=None,
            height=24,
            halign="left",
            valign="middle",
        )
        self.lbl_etat.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))
        root.add_widget(self.lbl_etat)

        self.scroll = ScrollView(size_hint=(1, 0.46))
        self.box_liste = BoxLayout(orientation="vertical", size_hint_y=None, spacing=8, padding=[2, 2])
        self.box_liste.bind(minimum_height=self.box_liste.setter("height"))
        self.scroll.add_widget(self.box_liste)
        root.add_widget(self.scroll)

        carte_res = BoxLayout(orientation="vertical", size_hint=(1, 0.38), padding=8, spacing=4)
        _appliquer_fond(carte_res, PALETTE["surface"], rayon=12, bordure=PALETTE["border"])

        self.lbl_decision = Label(
            text="Aucune analyse lancee",
            bold=True,
            font_size="12sp",
            color=PALETTE["accent"],
            size_hint_y=None,
            height=22,
            halign="left",
            valign="middle",
        )
        self.lbl_decision.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))

        self.lbl_analyse = Label(
            text="Touchez 'Analyser' sur un match de la semaine pour afficher les buts attendus, probabilites et value.",
            font_size="12sp",
            color=PALETTE["text"],
            halign="left",
            valign="top",
        )
        self.lbl_analyse.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))

        scroll_res = ScrollView()
        scroll_res.add_widget(self.lbl_analyse)

        carte_res.add_widget(self.lbl_decision)
        carte_res.add_widget(scroll_res)
        root.add_widget(carte_res)

        self.add_widget(root)
        Clock.schedule_once(lambda dt: self.charger_semaine_async(), 0.4)

    def _aller_journal(self, *_):
        if self.manager and self.manager.has_screen("journal"):
            self.manager.get_screen("journal").rafraichir_async()
            self.manager.current = "journal"

    def _marquer_onglet(self, est_semaine):
        if est_semaine:
            self.btn_semaine.background_color = PALETTE["accent"]
            self.btn_semaine.color = (0.04, 0.06, 0.09, 1)
            self.btn_direct.background_color = PALETTE["surface"]
            self.btn_direct.color = PALETTE["text"]
        else:
            self.btn_direct.background_color = PALETTE["accent_2"]
            self.btn_direct.color = PALETTE["text"]
            self.btn_semaine.background_color = PALETTE["surface"]
            self.btn_semaine.color = PALETTE["text"]

    def _set_busy(self, msg):
        self.lbl_etat.text = msg
        self.btn_semaine.disabled = True
        self.btn_direct.disabled = True

    def _set_idle(self, msg=None):
        if msg:
            self.lbl_etat.text = msg
        self.btn_semaine.disabled = False
        self.btn_direct.disabled = False

    def charger_semaine_async(self):
        self.active_mode_label = "Semaine (7j)"
        self._marquer_onglet(True)
        self._set_busy("Chargement des matchs de la semaine (tous championnats)...")
        threading.Thread(target=self._worker_semaine, daemon=True).start()

    def _worker_semaine(self):
        try:
            items = providers.charger_matchs_semaine_data(jours=7)
            Clock.schedule_once(lambda dt: self._recevoir_items(items, "Semaine (7j)"), 0)
        except Exception as exc:
            _log_crash(exc)
            Clock.schedule_once(lambda dt, m=str(exc): self._set_idle(f"Erreur : {m}"), 0)

    def charger_direct_async(self):
        self.active_mode_label = "Direct & < 1h"
        self._marquer_onglet(False)
        self._set_busy("Chargement matchs en direct et < 1h...")
        threading.Thread(target=self._worker_direct, daemon=True).start()

    def _worker_direct(self):
        try:
            items = providers.charger_matchs_direct_et_imminents_data(heures=1.0)
            Clock.schedule_once(lambda dt: self._recevoir_items(items, "Direct & < 1h"), 0)
        except Exception as exc:
            _log_crash(exc)
            Clock.schedule_once(lambda dt, m=str(exc): self._set_idle(f"Erreur : {m}"), 0)

    def _recevoir_items(self, items, titre):
        self.all_items = items or []
        self.active_mode_label = titre
        self._afficher_liste(providers.filtrer_matchs_texte(self.all_items, self.inp_recherche.text))

    def _sur_recherche(self, _instance, valeur):
        self._afficher_liste(providers.filtrer_matchs_texte(self.all_items, valeur))

    def _afficher_liste(self, items):
        self.box_liste.clear_widgets()
        for it in items:
            self.box_liste.add_widget(CarteMatch(it, on_select=self._lancer_analyse_async))
        total_base = len(self.all_items)
        if len(items) != total_base:
            etat_txt = f"{self.active_mode_label} : {len(items)} / {total_base} match(s)"
        else:
            etat_txt = f"{self.active_mode_label} : {len(items)} match(s)"
        self._set_idle(etat_txt)

    def _lancer_analyse_async(self, match_item):
        cotes_brutes = {"1": self.inp_1.text, "N": self.inp_N.text, "2": self.inp_2.text}
        cotes_clean, alertes = validation.valider_cotes_saisies(cotes_brutes)
        cfg = getattr(self.manager, "cfg", {}) if self.manager else {}
        self._set_busy(f"Analyse : {match_item['home']} vs {match_item['away']}...")
        threading.Thread(
            target=self._worker_analyse,
            args=(cfg, match_item["raw"], cotes_clean, alertes),
            daemon=True,
        ).start()

    def _worker_analyse(self, cfg, match_raw, cotes_clean, alertes):
        try:
            res = engine.analyser_match_kivy(
                cfg,
                match_raw,
                cotes=cotes_clean,
                enregistrer_journal=True,
            )
            Clock.schedule_once(lambda dt: self._afficher_resultat(res, alertes), 0)
        except Exception as exc:
            _log_crash(exc)
            Clock.schedule_once(lambda dt, m=str(exc): self._set_idle(f"Erreur analyse : {m}"), 0)

    def _afficher_resultat(self, res, alertes):
        self._set_idle("Analyse terminee")
        if not res.get("ok"):
            self.lbl_decision.color = PALETTE["warn"]
            self.lbl_decision.text = "OBSERVATION"
            self.lbl_analyse.text = f"{res.get('domicile')} vs {res.get('exterieur')}\n{res.get('decision')}"
            return

        decision = res.get("decision") or ""
        if "VALUE CALCULEE" in decision.upper():
            self.lbl_decision.color = PALETTE["accent"]
        elif "ABSTENTION" in decision.upper() or "SUSPECT" in decision.upper():
            self.lbl_decision.color = PALETTE["warn"]
        else:
            self.lbl_decision.color = PALETTE["accent_2"]

        self.lbl_decision.text = decision
        bd, be, btot = res["buts_attendus"]
        pm = res["probas_modele"]
        pf = res["probas_retenues"]
        stats_sec = res.get("stats_secondaires") or {}
        c_tot = (stats_sec.get("corners") or (0, 0, 0))[2]
        j_tot = (stats_sec.get("jaunes") or (0, 0, 0))[2]

        lignes = [
            f"{res['domicile']} vs {res['exterieur']} [{res['date_match']} • {res['code']}]",
            f"Buts attendus : {bd:.2f} - {be:.2f} (Total : {btot:.2f}) | Corners : ~{c_tot:.1f} | Jaunes : ~{j_tot:.1f}",
            f"Modele : 1={pm['1']*100:.1f}% | N={pm['N']*100:.1f}% | 2={pm['2']*100:.1f}%",
            f"Retenu : 1={pf['1']*100:.1f}% | N={pf['N']*100:.1f}% | 2={pf['2']*100:.1f}%",
            f"Fiabilite donnees : {res['confiance']}/10 ({res['niveau']})",
        ]
        if alertes:
            lignes.append("Alerte cotes : " + " ; ".join(alertes))
        self.lbl_analyse.text = "\n".join(lignes)


class JournalScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(name="journal", **kwargs)
        root = BoxLayout(orientation="vertical", padding=10, spacing=8)
        _appliquer_fond(root, PALETTE["bg"], rayon=0)

        haut = BoxLayout(size_hint_y=None, height=44, spacing=8)
        lbl_t = Label(
            text="JOURNAL DES ANALYSES",
            bold=True,
            font_size="15sp",
            color=PALETTE["text"],
            halign="left",
            valign="middle",
        )
        lbl_t.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))
        haut.add_widget(lbl_t)

        self.btn_maj = Button(
            text="MAJ Resultats",
            bold=True,
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["accent"],
            color=(0.04, 0.06, 0.09, 1),
            size_hint=(None, None),
            size=(112, 36),
            pos_hint={"center_y": 0.5},
        )
        self.btn_maj.bind(on_press=lambda *_: self.rafraichir_async())

        self.btn_retour = Button(
            text="Semaine",
            bold=True,
            font_size="12sp",
            background_normal="",
            background_color=PALETTE["surface_2"],
            color=PALETTE["text"],
            size_hint=(None, None),
            size=(86, 36),
            pos_hint={"center_y": 0.5},
        )
        self.btn_retour.bind(on_press=self._retour_semaine)
        haut.add_widget(self.btn_maj)
        haut.add_widget(self.btn_retour)
        root.add_widget(haut)

        carte_j = BoxLayout(orientation="vertical", padding=8)
        _appliquer_fond(carte_j, PALETTE["surface"], rayon=12, bordure=PALETTE["border"])
        self.lbl_journal = Label(
            text="Chargement du journal...",
            font_size="12sp",
            color=PALETTE["text"],
            halign="left",
            valign="top",
        )
        self.lbl_journal.bind(size=lambda w, s: setattr(w, "text_size", (max(10, w.width), None)))
        scroll_j = ScrollView()
        scroll_j.add_widget(self.lbl_journal)
        carte_j.add_widget(scroll_j)
        root.add_widget(carte_j)
        self.add_widget(root)

    def _retour_semaine(self, *_):
        if self.manager:
            self.manager.current = "semaine"

    def rafraichir_async(self):
        self.btn_maj.disabled = True
        threading.Thread(target=self._worker_maj, daemon=True).start()

    def _worker_maj(self):
        try:
            rows = journal_mod.charger_et_mettre_a_jour_journal()
            Clock.schedule_once(lambda dt: self._afficher_journal(rows), 0)
        except Exception as exc:
            _log_crash(exc)
            Clock.schedule_once(lambda dt, m=str(exc): self._erreur_journal(m), 0)

    def _afficher_journal(self, rows):
        self.btn_maj.disabled = False
        if not rows:
            self.lbl_journal.text = "Aucune analyse enregistree dans le journal."
            return
        lignes = []
        for r in rows[-25:][::-1]:
            res_val = r.get("resultat") or "EN ATTENTE"
            sel_val = r.get("selection") or "-"
            val_pct = r.get("value_pct")
            val_txt = f" ({val_pct}%)" if val_pct not in ("", None) else ""
            lignes.append(
                f"[{r.get('date_match')}] {r.get('domicile')} vs {r.get('exterieur')} • "
                f"Sel: {sel_val}{val_txt} • Res: {res_val}"
            )
        self.lbl_journal.text = "\n".join(lignes)

    def _erreur_journal(self, msg):
        self.btn_maj.disabled = False
        self.lbl_journal.text = f"Erreur journal : {msg}"
