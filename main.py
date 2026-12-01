# -*- coding: utf-8 -*-
"""Demarrage de FOOT V6.0 : ne contient ni moteur ni ecrans."""
import http.client
import os
import ssl

from kivy.app import App
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.screenmanager import ScreenManager


class FootApp(App):
    etat = StringProperty("État du moteur : prêt")

    def build(self):
        os.environ["FOOT_DATA_DIR"] = self.user_data_dir

        base_dir = os.path.dirname(os.path.abspath(__file__))
        pem = os.path.join(base_dir, "cacert.pem")
        if not os.path.exists(pem):
            try:
                import certifi
                pem = certifi.where()
            except ImportError:
                pem = None

        if pem and os.path.exists(pem):
            for var in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
                os.environ[var] = pem

            def _contexte(*a, **k):
                return ssl.create_default_context(cafile=pem)

            ssl._create_default_https_context = _contexte
            http.client._create_default_https_context = _contexte

        import screens  # importe apres FOOT_DATA_DIR

        Window.clearcolor = (0.04, 0.06, 0.09, 1)
        Window.softinput_mode = "below_target"
        Builder.load_string(screens.KV)

        self.sm = ScreenManager()
        for nom, cls in (
            ("accueil", screens.Accueil),
            ("console", screens.Console),
            ("journal", screens.Journal),
            ("rapports", screens.Rapports),
            ("params", screens.Params),
        ):
            self.sm.add_widget(cls(name=nom))
        return self.sm

    def aller(self, nom):
        self.sm.current = nom

    def lancer(self, mode):
        self.sm.current = "console"
        self.sm.get_screen("console").demarrer(mode)


if __name__ == "__main__":
    FootApp().run()
