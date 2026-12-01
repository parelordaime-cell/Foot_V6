# -*- coding: utf-8 -*-
import json
import os
import traceback

from kivy.app import App
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import ScreenManager

import engine
from screens import JournalScreen, SemaineScreen


class FootV6ScreenManager(ScreenManager):
    def __init__(self, cfg=None, **kwargs):
        super().__init__(**kwargs)
        self.cfg = cfg or {}


class FootV6App(App):
    def build(self):
        try:
            Window.clearcolor = (0.063, 0.086, 0.125, 1)

            dossier = self.user_data_dir or getattr(engine, "DOSSIER", os.getcwd())
            os.environ["FOOT_DATA_DIR"] = dossier
            engine.DOSSIER = dossier
            engine.FICHIER_CONFIG = os.path.join(dossier, "foot_config.json")
            engine.FICHIER_JOURNAL = os.path.join(dossier, "foot_journal.csv")
            engine.FICHIER_CACHE_BT = os.path.join(dossier, "cache_backtest.json")
            os.makedirs(dossier, exist_ok=True)

            cfg = {}
            try:
                if os.path.exists(engine.FICHIER_CONFIG):
                    with open(engine.FICHIER_CONFIG, encoding="utf-8") as f:
                        cfg = json.load(f)
            except Exception:
                cfg = {}

            if isinstance(cfg, dict) and cfg.get("football_data"):
                engine.CLE_FD = cfg["football_data"]

            sm = FootV6ScreenManager(cfg=cfg if isinstance(cfg, dict) else {})
            sm.add_widget(SemaineScreen())
            sm.add_widget(JournalScreen())
            sm.current = "semaine"
            return sm
        except Exception as exc:
            err_txt = traceback.format_exc()
            try:
                log_p = os.path.join(getattr(engine, "DOSSIER", os.getcwd()), "crash.log")
                with open(log_p, "a", encoding="utf-8") as f:
                    f.write(err_txt + "\n")
            except Exception:
                pass
            box = BoxLayout(padding=16)
            box.add_widget(Label(text=f"Erreur demarrage : {exc}"))
            return box


if __name__ == "__main__":
    FootV6App().run()
