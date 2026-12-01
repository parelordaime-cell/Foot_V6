# -*- coding: utf-8 -*-
import json
import os
from kivy.app import App
from kivy.core.window import Window
from kivy.uix.screenmanager import ScreenManager

import engine
from screens import JournalScreen, SemaineScreen


class FootV6ScreenManager(ScreenManager):
    def __init__(self, cfg=None, **kwargs):
        super().__init__(**kwargs)
        self.cfg = cfg or {}


class FootV6App(App):
    def build(self):
        Window.clearcolor = (0.063, 0.086, 0.125, 1)

        if self.user_data_dir:
            os.environ["FOOT_DATA_DIR"] = self.user_data_dir
            engine.DOSSIER = self.user_data_dir
            engine.FICHIER_CONFIG = os.path.join(self.user_data_dir, "foot_config.json")
            engine.FICHIER_JOURNAL = os.path.join(self.user_data_dir, "foot_journal.csv")
            engine.FICHIER_CACHE_BT = os.path.join(self.user_data_dir, "cache_backtest.json")
            os.makedirs(self.user_data_dir, exist_ok=True)

        cfg = {}
        try:
            if os.path.exists(engine.FICHIER_CONFIG):
                with open(engine.FICHIER_CONFIG, encoding="utf-8") as f:
                    cfg = json.load(f)
        except Exception:
            cfg = {}

        if cfg.get("football_data"):
            engine.CLE_FD = cfg["football_data"]

        sm = FootV6ScreenManager(cfg=cfg)
        sm.add_widget(SemaineScreen())
        sm.add_widget(JournalScreen())
        sm.current = "semaine"
        return sm


if __name__ == "__main__":
    FootV6App().run()
