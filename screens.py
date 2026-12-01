# -*- coding: utf-8 -*-
"""Ecrans de FOOT V6.0 : accueil, console du moteur, journal, rapports, parametres."""
from datetime import datetime
import os
import queue
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import StringProperty
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen

import engine
import journal

KV = """
#:set BG (0.10, 0.14, 0.21, 1)
#:set VERT (0.2, 0.75, 0.65, 1)

<Tuile@Button>:
    background_normal: ''
    background_color: BG
    bold: True
    font_size: '14sp'
    text_size: self.width - dp(12), None
    halign: 'center'
    valign: 'middle'

<Nav@BoxLayout>:
    size_hint_y: None
    height: '52dp'
    spacing: '4dp'
    padding: '4dp'
    Button:
        text: 'ACCUEIL'
        font_size: '12sp'
        on_release: app.aller('accueil')
    Button:
        text: 'MATCHS'
        font_size: '12sp'
        on_release: app.lancer('1')
    Button:
        text: 'DIRECT'
        font_size: '12sp'
        on_release: app.lancer('0')
    Button:
        text: 'JOURNAL'
        font_size: '12sp'
        on_release: app.aller('journal')

<Accueil>:
    BoxLayout:
        orientation: 'vertical'
        padding: '12dp'
        spacing: '8dp'
        Label:
            text: 'FOOT  V6.0'
            font_size: '28sp'
            bold: True
            color: VERT
            size_hint_y: None
            height: '52dp'
        Label:
            text: 'Un moteur rigoureux. Des données contrôlées.\\nAucune recommandation sans validation.'
            halign: 'center'
            valign: 'middle'
            font_size: '13sp'
            color: 0.72, 0.78, 0.88, 1
            size_hint_y: None
            height: '46dp'
        GridLayout:
            cols: 2
            spacing: '10dp'
            Tuile:
                text: 'MATCHS DU JOUR'
                on_release: app.lancer('1')
            Tuile:
                text: 'MODE DIRECT'
                on_release: app.lancer('0')
            Tuile:
                text: 'ANALYSE'
                on_release: app.lancer('1')
            Tuile:
                text: 'RAPPORTS'
                on_release: app.aller('rapports')
            Tuile:
                text: 'JOURNAL'
                on_release: app.aller('journal')
            Tuile:
                text: 'PARAMÈTRES'
                on_release: app.aller('params')
        Label:
            text: app.etat
            halign: 'center'
            valign: 'middle'
            font_size: '13sp'
            color: 1, 0.7, 0.2, 1
            size_hint_y: None
            height: '36dp'
        Nav:

<Console>:
    BoxLayout:
        orientation: 'vertical'
        padding: '6dp'
        spacing: '6dp'
        ScrollView:
            id: sv
            do_scroll_x: False
            bar_width: dp(6)
            BoxLayout:
                id: liste
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: '4dp'
        BoxLayout:
            size_hint_y: None
            height: '46dp'
            spacing: '6dp'
            TextInput:
                id: saisie
                multiline: False
                font_size: '14sp'
                hint_text: 'Ta réponse puis Envoyer'
                on_text_validate: root.envoyer()
            Button:
                text: 'Envoyer'
                font_size: '13sp'
                size_hint_x: None
                width: '86dp'
                on_release: root.envoyer()
        Nav:

<Journal>:
    BoxLayout:
        orientation: 'vertical'
        padding: '6dp'
        spacing: '6dp'
        ScrollView:
            id: sv_journal
            do_scroll_x: False
            bar_width: dp(6)
            BoxLayout:
                id: liste_journal
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: '6dp'
        Nav:

<Rapports>:
    BoxLayout:
        orientation: 'vertical'
        padding: '6dp'
        spacing: '6dp'
        ScrollView:
            id: sv_fichiers
            do_scroll_x: False
            size_hint_y: 0.30
            bar_width: dp(6)
            BoxLayout:
                id: fichiers
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: '4dp'
        ScrollView:
            id: sv_contenu
            do_scroll_x: False
            size_hint_y: 0.70
            bar_width: dp(6)
            BoxLayout:
                id: contenu
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: '4dp'
        Nav:

<Params>:
    BoxLayout:
        orientation: 'vertical'
        padding: '12dp'
        spacing: '10dp'
        ScrollView:
            do_scroll_x: False
            bar_width: dp(6)
            BoxLayout:
                id: box_params
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                Label:
                    id: lbl_params
                    text: root.texte
                    font_size: '14sp'
                    size_hint_y: None
                    height: self.texture_size[1] + dp(12)
                    text_size: self.width, None
                    halign: 'left'
                    valign: 'top'
                    color: 1, 1, 1, 1
        Button:
            text: 'EFFACER MES CLES (à ressaisir au prochain lancement)'
            font_size: '13sp'
            size_hint_y: None
            height: '52dp'
            on_release: root.effacer()
        Nav:
"""


def dossier_rapports():
    d = os.path.join(engine.DOSSIER, "rapports")
    os.makedirs(d, exist_ok=True)
    return d


def _ajuster_bloc(label, width):
    if width and width > dp(20):
        label.text_size = (width - dp(8), None)


def _ajuster_hauteur(label, tex_size):
    label.height = max(tex_size[1] + dp(6), dp(24))


def nouveau_bloc(parent):
    """Un bloc de texte court (une grande texture unique fait planter l'affichage)."""
    b = Label(
        text="",
        size_hint_y=None,
        height=dp(24),
        font_size="13sp",
        halign="left",
        valign="top",
        color=(1, 1, 1, 1),
    )
    b.bind(width=_ajuster_bloc)
    b.bind(texture_size=_ajuster_hauteur)
    parent.add_widget(b)
    return b


class Accueil(Screen):
    pass


class Journal(Screen):
    def on_pre_enter(self):
        self.ids.liste_journal.clear_widgets()
        journal.importer_csv()
        perf = journal.performance()
        if perf["n"]:
            tete = (
                "Performance réelle : %d analyses | réussite %.1f %% | ROI %.1f %%\n"
                % (perf["n"], perf["reussite_pct"], perf["roi_pct"])
            )
        else:
            tete = "Performance réelle : pas encore de résultat connu.\n"

        lignes = [tete]
        for r in journal.dernieres(30):
            lignes.append(
                "%s | %s - %s\n  %s | confiance %s | résultat : %s\n"
                % (
                    r["date_match"],
                    r["domicile"],
                    r["exterieur"],
                    r["decision"],
                    r["confiance"],
                    r["resultat"] or "en attente",
                )
            )
        texte_complet = "\n".join(lignes) if len(lignes) > 1 or perf["n"] else "Journal vide."
        morceaux = texte_complet.split("\n")
        for i in range(0, len(morceaux), 30):
            nouveau_bloc(self.ids.liste_journal).text = "\n".join(morceaux[i : i + 30])
        self.ids.sv_journal.scroll_y = 1


class Rapports(Screen):
    def on_pre_enter(self):
        self.ids.fichiers.clear_widgets()
        self.ids.contenu.clear_widgets()
        noms = sorted(os.listdir(dossier_rapports()), reverse=True)[:20]
        if not noms:
            l = nouveau_bloc(self.ids.fichiers)
            l.text = "Aucun rapport : une analyse complète en crée un."
            return
        for nom in noms:
            try:
                d = datetime.strptime(nom[8:-4], "%Y%m%d_%H%M%S").strftime("%d/%m/%Y %H:%M")
            except ValueError:
                d = nom
            b = Button(text=d, font_size="13sp", size_hint_y=None, height=dp(42))
            b.bind(on_release=lambda w, n=nom: self.ouvrir(n))
            self.ids.fichiers.add_widget(b)

    def ouvrir(self, nom):
        self.ids.contenu.clear_widgets()
        try:
            with open(os.path.join(dossier_rapports(), nom), encoding="utf-8") as f:
                lignes = f.read().split("\n")
        except Exception as e:
            nouveau_bloc(self.ids.contenu).text = "Lecture impossible : %s" % e
            return
        for i in range(0, len(lignes), 30):
            nouveau_bloc(self.ids.contenu).text = "\n".join(lignes[i : i + 30])
        self.ids.sv_contenu.scroll_y = 1


class Params(Screen):
    texte = StringProperty("")

    def on_pre_enter(self):
        self.texte = (
            "Configuration : %s\n\n"
            "Les clés API sont demandées par le moteur au premier lancement (écran Analyse). "
            "Elles sont stockées dans ce fichier ; ne le partage pas.\n\n"
            "Absences : 3 états (confirmées par une source / vérifiées à la main / "
            "NON VÉRIFIÉES). L'indisponibilité n'est jamais une validation.\n\n"
            "Backtest : réglages choisis sur 60 %% des matchs, validés sur les 40 %% "
            "les plus récents." % engine.FICHIER_CONFIG
        )

    def effacer(self):
        try:
            os.remove(engine.FICHIER_CONFIG)
            self.texte = "Clés effacées. Au prochain lancement, le moteur te les redemandera."
        except FileNotFoundError:
            self.texte = "Aucune clé enregistrée."
        except Exception as e:
            self.texte = "Impossible d'effacer : %s" % e


class Console(Screen):
    """Fait tourner le moteur dans un thread ; print -> écran, input -> champ de saisie."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.entrees = queue.Queue()
        self.attente = False
        self.thread = None
        self.preset = None
        self.cur = None
        self.fichier = ""
        self._scroll_prevu = False

    def _bloc(self):
        return nouveau_bloc(self.ids.liste)

    def _fichier_rapport(self, txt):
        """Garde tout le texte de la session dans un fichier (rapport)."""
        if not self.fichier:
            return
        try:
            with open(self.fichier, "a", encoding="utf-8") as fh:
                fh.write(txt)
        except Exception:
            pass

    def _finir_rapport(self):
        """Supprime le rapport s'il n'y a pas eu de decision ; garde les 30 derniers."""
        if not self.fichier:
            return
        try:
            if os.path.exists(self.fichier):
                with open(self.fichier, encoding="utf-8") as fh:
                    contenu = fh.read()
                if "=== DECISION" not in contenu:
                    os.remove(self.fichier)
            noms = sorted(os.listdir(dossier_rapports()))
            for ancien in noms[:-30]:
                os.remove(os.path.join(dossier_rapports(), ancien))
        except Exception:
            pass

    def _maj_etat(self, txt):
        def _f(dt):
            app = App.get_running_app()
            if app:
                app.etat = txt
        Clock.schedule_once(_f)

    def _forcer_bas(self, dt):
        self._scroll_prevu = False
        self.ids.sv.scroll_y = 0

    def ecrire(self, txt):
        self._fichier_rapport(txt)

        def f(dt):
            if self.cur is None:
                self.cur = self._bloc()
            self.cur.text += txt
            if self.cur.text.count("\n") >= 30 and self.cur.text.endswith("\n"):
                self.cur = None
            if not self._scroll_prevu:
                self._scroll_prevu = True
                Clock.schedule_once(self._forcer_bas, 0.05)

        Clock.schedule_once(f)

    def demarrer(self, premier):
        if self.thread and self.thread.is_alive():
            self.ecrire("\n[Une analyse est déjà en cours...]\n")
            return

        self.ids.liste.clear_widgets()
        self.cur = None
        self.fichier = os.path.join(
            dossier_rapports(), datetime.now().strftime("rapport_%Y%m%d_%H%M%S.txt")
        )
        self.entrees = queue.Queue()
        self.preset = premier
        self._maj_etat("État du moteur : en cours...")

        def mon_print(*a, **k):
            self.ecrire(
                k.get("sep", " ").join(str(x) for x in a) + k.get("end", "\n")
            )

        def mon_input(invite=""):
            self.ecrire(str(invite))
            if self.preset is not None and "Ton choix" in str(invite):
                rep, self.preset = self.preset, None
            else:
                self.attente = True
                rep = self.entrees.get()
            self.attente = False
            self.ecrire(rep + "\n")
            return rep

        engine.print = mon_print
        engine.input = mon_input

        def run():
            try:
                engine.principal()
                self._maj_etat("État du moteur : prêt")
            except SystemExit as e:
                mon_print(e)
                self._maj_etat("État du moteur : arrêté")
            except Exception as e:
                mon_print("Erreur :", e)
                self._maj_etat("État du moteur : erreur")
            mon_print("\n[Terminé]")
            self._finir_rapport()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def envoyer(self):
        t = self.ids.saisie.text
        self.ids.saisie.text = ""
        self.entrees.put(t)
