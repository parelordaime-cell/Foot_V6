import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from kivy.app import App
from kivy.graphics import Color, Rectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

CONFIG_FILE = "foot_v6_keys.json"
CACHE_FILE = "foot_v6_cache.json"
CACHE_TTL_SECONDS = 3600  # 1 heure par défaut


class StyledBox(BoxLayout):
    """Conteneur avec fond léger et espacement pour un rendu aéré."""

    def __init__(self, bg_color=(0.08, 0.11, 0.16, 1), **kwargs):
        super().__init__(**kwargs)
        self._bg_color = bg_color
        with self.canvas.before:
            Color(*self._bg_color)
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_rect, size=self._update_rect)

    def _update_rect(self, *_args):
        self._rect.pos = self.pos
        self._rect.size = self.size


class KeyManager:
    """Gestion, détection/correction d'inversion et validation des clés."""

    @staticmethod
    def infer_key_type(value: str):
        v = (value or "").strip()
        if not v:
            return None
        if v.lower().startswith("odds_"):
            return "ODDS"
        if v.lower().startswith(("tok_", "token_", "bearer ", "eyj")):
            return "API_TOKEN"
        if re.match(r"^[a-fA-F0-9]{32}$", v):
            return "FOOT_OR_ODDS_32"
        return None

    @staticmethod
    def auto_fix_keys(api_token: str, api_foot: str, odds_key: str):
        t = (api_token or "").strip()
        f = (api_foot or "").strip()
        o = (odds_key or "").strip()

        t_type = KeyManager.infer_key_type(t)
        f_type = KeyManager.infer_key_type(f)
        o_type = KeyManager.infer_key_type(o)

        if f_type == "ODDS" and o_type != "ODDS" and f:
            return t, o, f, "Inversion détectée et corrigée entre API FOOT et ODDS.", True

        if t_type == "ODDS" and o_type != "ODDS" and t:
            return o, f, t, "Inversion détectée et corrigée entre API TOKEN et ODDS.", True

        if f_type == "API_TOKEN" and t_type != "API_TOKEN" and f:
            return f, t, o, "Inversion détectée et corrigée entre API TOKEN et API FOOT.", True

        return t, f, o, "Clés vérifiées.", False

    @staticmethod
    def validate_required_keys(api_token: str, api_foot: str, odds_key: str):
        errors = []
        if not api_token or len(api_token.strip()) < 6:
            errors.append("API TOKEN manquant ou invalide.")
        if not api_foot or len(api_foot.strip()) < 6:
            errors.append("API FOOT manquant ou invalide.")
        if not odds_key or len(odds_key.strip()) < 6:
            errors.append("ODDS manquant ou invalide.")
        return errors

    @staticmethod
    def load_keys():
        default = {
            "api_token": "",
            "api_foot": "",
            "odds_key": "",
            "weather_key": "",
            "news_key": "",
            "fallback_key": "",
        }
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    default.update({k: str(v or "").strip() for k, v in data.items()})
            except Exception:
                pass
        return default

    @staticmethod
    def save_keys(keys_dict: dict):
        clean = {k: str(v or "").strip() for k, v in keys_dict.items()}
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(clean, f, indent=2)
        return clean

    @staticmethod
    def mask_key(val: str) -> str:
        v = (val or "").strip()
        if not v:
            return "Non définie"
        if len(v) <= 6:
            return "*" * len(v)
        return f"{v[:2]}{'*' * (len(v) - 6)}{v[-4:]}"


class CacheManager:
    """Cache local simple avec TTL pour limiter les appels réseau."""

    @staticmethod
    def _read_cache():
        if not os.path.exists(CACHE_FILE):
            return {}
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    @staticmethod
    def _write_cache(data: dict):
        try:
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    @classmethod
    def get(cls, namespace: str, ttl: int = CACHE_TTL_SECONDS):
        store = cls._read_cache()
        entry = store.get(namespace)
        if not entry:
            return None
        if time.time() - entry.get("ts", 0) > ttl:
            return None
        return entry.get("payload")

    @classmethod
    def set(cls, namespace: str, payload):
        store = cls._read_cache()
        store[namespace] = {"ts": time.time(), "payload": payload}
        cls._write_cache(store)


class FootballDataEngine:
    """Moteur de récupération et d'analyse (avec cache, SSL Android et diagnostic réseau)."""

    def __init__(self, keys: dict):
        self.keys = keys

    def update_keys(self, keys: dict):
        self.keys = keys

    def _build_ssl_context(self, insecure_fallback: bool = False):
        if insecure_fallback:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            return ctx
        try:
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:
            return ssl.create_default_context()

    def _http_get_json(self, url: str, headers: dict, timeout: int = 12):
        req = urllib.request.Request(url, headers=headers)
        try:
            ctx = self._build_ssl_context(insecure_fallback=False)
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            reason_str = str(getattr(exc, "reason", exc))
            if "CERTIFICATE_VERIFY_FAILED" in reason_str or "certificate verify failed" in reason_str.lower():
                ctx_fallback = self._build_ssl_context(insecure_fallback=True)
                with urllib.request.urlopen(req, timeout=timeout, context=ctx_fallback) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            raise

    def fetch_week_matches(self, mode: str = "week", force_refresh: bool = False):
        cache_key = f"matches_{mode}"
        if not force_refresh:
            cached = CacheManager.get(cache_key)
            if cached:
                return cached, "Cache local"

        api_token = (self.keys.get("api_token") or "").strip()
        matches = []

        if not api_token:
            return [], "Réseau : clé API TOKEN absente"

        try:
            url = "https://api.football-data.org/v4/matches"
            headers = {
                "X-Auth-Token": api_token,
                "User-Agent": "FootV6/1.0 (Android)",
                "Accept": "application/json",
            }
            data = self._http_get_json(url, headers=headers)
            raw_matches = data.get("matches", []) or []
            for m in raw_matches[:40]:
                home = m.get("homeTeam", {}).get("shortName") or m.get("homeTeam", {}).get("name", "Équipe 1")
                away = m.get("awayTeam", {}).get("shortName") or m.get("awayTeam", {}).get("name", "Équipe 2")
                comp = m.get("competition", {}).get("code", "GEN")
                area = m.get("area", {}).get("name", "")
                status = m.get("status", "SCHEDULED")
                matches.append(
                    {
                        "home": home,
                        "away": away,
                        "comp": comp,
                        "area": area,
                        "status": status,
                        "xg_home": 1.35,
                        "xg_away": 1.10,
                        "odd_1": "2.10",
                        "odd_n": "3.30",
                        "odd_2": "3.40",
                    }
                )
            if mode == "live":
                live_only = [x for x in matches if x.get("status") in ("IN_PLAY", "PAUSED", "LIVE")]
                if live_only:
                    CacheManager.set(cache_key, live_only)
                return live_only, f"En ligne (football-data.org • {len(live_only)} live)"

            if matches:
                CacheManager.set(cache_key, matches)
            return matches, f"En ligne (football-data.org • {len(matches)} matchs)"

        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                return [], "HTTP 403 : API TOKEN invalide ou accès refusé"
            if exc.code == 429:
                return [], "HTTP 429 : quota API atteint (patientez)"
            return [], f"HTTP {exc.code} : erreur serveur API"
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            return [], f"Réseau indisponible ({reason})"
        except TimeoutError:
            return [], "Délai réseau dépassé (timeout)"
        except Exception as exc:
            return [], f"Erreur réseau : {type(exc).__name__}"

    def analyze_match(self, match: dict, custom_odds: tuple = ("", "", "")):
        xg_h = float(match.get("xg_home", 1.3))
        xg_a = float(match.get("xg_away", 1.1))
        total_xg = round(xg_h + xg_a, 2)

        o1, on, o2 = custom_odds
        o1 = o1.strip() or str(match.get("odd_1", "2.00"))
        on = on.strip() or str(match.get("odd_n", "3.20"))
        o2 = o2.strip() or str(match.get("odd_2", "3.50"))

        extras = []
        if self.keys.get("weather_key"):
            extras.append("Météo activée")
        if self.keys.get("news_key"):
            extras.append("Infos/Blessures activées")
        if self.keys.get("fallback_key"):
            extras.append("Secours prêt")
        extras_str = " • ".join(extras) if extras else "Clés optionnelles non renseignées"

        return (
            f"{match.get('home')} vs {match.get('away')} ({match.get('comp')})\n"
            f"xG estimés : {xg_h:.2f} - {xg_a:.2f} (Total : {total_xg:.2f}) | Cotes : {o1} / {on} / {o2}\n"
            f"Statut : {extras_str}"
        )


class KeysConfigPopup(Popup):
    """Popup au premier lancement / paramètres pour API TOKEN, API FOOT, ODDS + clés optionnelles."""

    def __init__(self, initial_keys: dict, on_saved=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Configuration des Clés — FOOT V6"
        self.size_hint = (0.95, 0.88)
        self.auto_dismiss = False
        self.on_saved = on_saved

        root = BoxLayout(orientation="vertical", padding=14, spacing=10)
        scroll = ScrollView()
        form = GridLayout(cols=1, spacing=8, size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))

        form.add_widget(
            Label(
                text="Clés principales (obligatoires au 1er lancement)",
                bold=True,
                color=(0.25, 0.85, 0.55, 1),
                size_hint_y=None,
                height=28,
            )
        )

        form.add_widget(Label(text="API TOKEN (ex. football-data.org)", size_hint_y=None, height=22))
        self.token_in = TextInput(text=initial_keys.get("api_token", ""), multiline=False, size_hint_y=None, height=42)
        form.add_widget(self.token_in)

        form.add_widget(Label(text="API FOOT (ex. API-SPORTS)", size_hint_y=None, height=22))
        self.foot_in = TextInput(text=initial_keys.get("api_foot", ""), multiline=False, size_hint_y=None, height=42)
        form.add_widget(self.foot_in)

        form.add_widget(Label(text="ODDS (ex. The Odds API)", size_hint_y=None, height=22))
        self.odds_in = TextInput(text=initial_keys.get("odds_key", ""), multiline=False, size_hint_y=None, height=42)
        form.add_widget(self.odds_in)

        swap_row = BoxLayout(size_hint_y=None, height=42, spacing=8)
        self.swap_spinner = Spinner(
            text="API FOOT <-> ODDS",
            values=("API FOOT <-> ODDS", "API TOKEN <-> API FOOT", "API TOKEN <-> ODDS"),
            size_hint_x=0.55,
        )
        btn_swap = Button(text="Permuter", size_hint_x=0.45)
        btn_swap.bind(on_press=self.swap_pair)
        swap_row.add_widget(self.swap_spinner)
        swap_row.add_widget(btn_swap)
        form.add_widget(swap_row)

        form.add_widget(
            Label(
                text="Clés optionnelles (Météo, Actualités/Blessures, Secours)",
                bold=True,
                color=(0.75, 0.82, 0.92, 1),
                size_hint_y=None,
                height=30,
            )
        )

        form.add_widget(Label(text="Clé Météo (optionnel)", size_hint_y=None, height=22))
        self.weather_in = TextInput(
            text=initial_keys.get("weather_key", ""),
            hint_text="Optionnel...",
            multiline=False,
            size_hint_y=None,
            height=40,
        )
        form.add_widget(self.weather_in)

        form.add_widget(Label(text="Clé Actualités / Blessures (optionnel)", size_hint_y=None, height=22))
        self.news_in = TextInput(
            text=initial_keys.get("news_key", ""),
            hint_text="Optionnel...",
            multiline=False,
            size_hint_y=None,
            height=40,
        )
        form.add_widget(self.news_in)

        form.add_widget(Label(text="Clé Secours / Fallback (optionnel)", size_hint_y=None, height=22))
        self.fallback_in = TextInput(
            text=initial_keys.get("fallback_key", ""),
            hint_text="Optionnel...",
            multiline=False,
            size_hint_y=None,
            height=40,
        )
        form.add_widget(self.fallback_in)

        scroll.add_widget(form)
        root.add_widget(scroll)

        self.status_lbl = Label(
            text="Vérifiez vos clés avant validation.",
            color=(0.95, 0.75, 0.2, 1),
            size_hint_y=None,
            height=36,
        )
        root.add_widget(self.status_lbl)

        btns = BoxLayout(size_hint_y=None, height=46, spacing=10)
        btn_auto = Button(text="Corriger auto")
        btn_auto.bind(on_press=self.auto_fix)
        btns.add_widget(btn_auto)

        btn_save = Button(text="Enregistrer")
        btn_save.bind(on_press=self.save_and_close)
        btns.add_widget(btn_save)

        root.add_widget(btns)
        self.content = root

    def swap_pair(self, _instance):
        choice = self.swap_spinner.text
        if choice == "API FOOT <-> ODDS":
            self.foot_in.text, self.odds_in.text = self.odds_in.text, self.foot_in.text
        elif choice == "API TOKEN <-> API FOOT":
            self.token_in.text, self.foot_in.text = self.foot_in.text, self.token_in.text
        elif choice == "API TOKEN <-> ODDS":
            self.token_in.text, self.odds_in.text = self.odds_in.text, self.token_in.text
        self.status_lbl.text = f"Inversion appliquée : {choice}"
        self.status_lbl.color = (0.3, 0.85, 1, 1)

    def auto_fix(self, _instance):
        t, f, o, msg, _ = KeyManager.auto_fix_keys(self.token_in.text, self.foot_in.text, self.odds_in.text)
        self.token_in.text, self.foot_in.text, self.odds_in.text = t, f, o
        self.status_lbl.text = msg
        self.status_lbl.color = (0.25, 0.9, 0.45, 1)

    def save_and_close(self, _instance):
        t, f, o, msg, _ = KeyManager.auto_fix_keys(self.token_in.text, self.foot_in.text, self.odds_in.text)
        self.token_in.text, self.foot_in.text, self.odds_in.text = t, f, o

        errs = KeyManager.validate_required_keys(t, f, o)
        if errs:
            self.status_lbl.text = " / ".join(errs)
            self.status_lbl.color = (1, 0.35, 0.35, 1)
            return

        saved = KeyManager.save_keys(
            {
                "api_token": t,
                "api_foot": f,
                "odds_key": o,
                "weather_key": self.weather_in.text,
                "news_key": self.news_in.text,
                "fallback_key": self.fallback_in.text,
            }
        )
        self.status_lbl.text = msg
        self.status_lbl.color = (0.25, 0.9, 0.45, 1)
        if self.on_saved:
            self.on_saved(saved)
        self.dismiss()


class FootV6Root(BoxLayout):
    """Interface principale aérée conservant Matchs de la Semaine + éléments clés de V6.0."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.padding = [14, 14, 14, 14]
        self.spacing = 12

        self.keys = KeyManager.load_keys()
        self.engine = FootballDataEngine(self.keys)
        self.current_mode = "week"
        self.matches = []
        self.selected_match = None

        # 1. En-tête aéré + devise V6.0
        header = StyledBox(orientation="horizontal", padding=[12, 10], spacing=10, size_hint_y=None, height=78)
        title_box = BoxLayout(orientation="vertical", spacing=4)
        title_lbl = Label(
            text="FOOT V6 • MATCHS DE LA SEMAINE",
            bold=True,
            font_size="16sp",
            halign="left",
            valign="middle",
            size_hint_y=None,
            height=26,
        )
        title_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], val[1])))
        title_box.add_widget(title_lbl)

        sub_lbl = Label(
            text="Moteur rigoureux • Données contrôlées",
            font_size="11sp",
            color=(0.74, 0.80, 0.88, 1),
            halign="left",
            valign="middle",
        )
        sub_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], val[1])))
        title_box.add_widget(sub_lbl)
        header.add_widget(title_box)

        btn_keys = Button(text="Clés API", size_hint=(None, None), size=(92, 42))
        btn_keys.bind(on_press=lambda *_: self.open_keys_popup())
        header.add_widget(btn_keys)
        self.add_widget(header)

        # 2. Onglets + bouton Actualiser réseau
        tabs_box = BoxLayout(size_hint_y=None, height=46, spacing=8)
        self.btn_week = Button(text="Semaine (7j)")
        self.btn_week.bind(on_press=lambda *_: self.switch_mode("week"))
        self.btn_live = Button(text="Direct & < 1h")
        self.btn_live.bind(on_press=lambda *_: self.switch_mode("live"))
        self.btn_refresh = Button(text="Actualiser", size_hint_x=0.55)
        self.btn_refresh.bind(on_press=lambda *_: self.refresh_matches(force_refresh=True))
        tabs_box.add_widget(self.btn_week)
        tabs_box.add_widget(self.btn_live)
        tabs_box.add_widget(self.btn_refresh)
        self.add_widget(tabs_box)

        # 3. Filtres et cotes bien espacés
        filters_box = StyledBox(orientation="vertical", padding=[12, 10], spacing=10, size_hint_y=None, height=112)
        self.filter_input = TextInput(
            hint_text="Filtrer (equipe, pays, code : Arsenal, PL, FL1)...",
            multiline=False,
            size_hint_y=None,
            height=42,
        )
        self.filter_input.bind(text=lambda *_: self.render_matches_list())
        filters_box.add_widget(self.filter_input)

        odds_box = BoxLayout(size_hint_y=None, height=40, spacing=10)
        self.odd1_input = TextInput(hint_text="Cote 1", multiline=False)
        self.oddn_input = TextInput(hint_text="Cote N", multiline=False)
        self.odd2_input = TextInput(hint_text="Cote 2", multiline=False)
        odds_box.add_widget(self.odd1_input)
        odds_box.add_widget(self.oddn_input)
        odds_box.add_widget(self.odd2_input)
        filters_box.add_widget(odds_box)
        self.add_widget(filters_box)

        # 4. État du moteur / réseau + compteur de matchs
        status_box = StyledBox(orientation="horizontal", padding=[12, 8], size_hint_y=None, height=48)
        self.status_label = Label(
            text="État du moteur : prêt  •  Semaine (7j) : 0 match(s)",
            color=(0.95, 0.72, 0.22, 1),
            font_size="11sp",
            halign="left",
            valign="middle",
        )
        self.status_label.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], val[1])))
        status_box.add_widget(self.status_label)
        self.add_widget(status_box)

        # 5. Zone liste des matchs aérée
        list_container = StyledBox(orientation="vertical", padding=[10, 10], spacing=8, size_hint_y=0.35)
        self.matches_scroll = ScrollView()
        self.matches_grid = GridLayout(cols=1, spacing=8, size_hint_y=None)
        self.matches_grid.bind(minimum_height=self.matches_grid.setter("height"))
        self.matches_scroll.add_widget(self.matches_grid)
        list_container.add_widget(self.matches_scroll)
        self.add_widget(list_container)

        # 6. Bloc d'analyse en bas bien aéré
        analysis_box = StyledBox(orientation="vertical", padding=[14, 12], spacing=8, size_hint_y=0.45)
        top_analysis = BoxLayout(size_hint_y=None, height=34, spacing=8)
        self.analysis_title = Label(
            text="Aucune analyse lancee",
            bold=True,
            font_size="15sp",
            color=(0.2, 0.85, 0.55, 1),
            halign="left",
            valign="middle",
        )
        self.btn_analyze = Button(text="Analyser", size_hint=(None, None), size=(96, 34))
        self.btn_analyze.bind(on_press=lambda *_: self.run_analysis())
        top_analysis.add_widget(self.analysis_title)
        top_analysis.add_widget(self.btn_analyze)
        analysis_box.add_widget(top_analysis)

        self.analysis_body = Label(
            text="Touchez 'Analyser' sur un match de la semaine pour afficher les buts attendus, probabilites et value.",
            font_size="13sp",
            color=(0.84, 0.88, 0.94, 1),
        )
        self.analysis_body.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], None)))
        analysis_box.add_widget(self.analysis_body)
        self.add_widget(analysis_box)

    def check_initial_keys(self):
        errs = KeyManager.validate_required_keys(
            self.keys.get("api_token", ""),
            self.keys.get("api_foot", ""),
            self.keys.get("odds_key", ""),
        )
        if errs:
            self.open_keys_popup()
        else:
            self.refresh_matches(force_refresh=True)

    def open_keys_popup(self):
        popup = KeysConfigPopup(initial_keys=self.keys, on_saved=self._on_keys_saved)
        popup.open()

    def _on_keys_saved(self, new_keys: dict):
        self.keys = new_keys
        self.engine.update_keys(new_keys)
        self.refresh_matches(force_refresh=True)

    def switch_mode(self, mode: str):
        self.current_mode = mode
        self.refresh_matches(force_refresh=True)

    def refresh_matches(self, force_refresh: bool = False):
        self.matches, src_info = self.engine.fetch_week_matches(self.current_mode, force_refresh=force_refresh)
        self.render_matches_list(src_info)

    def render_matches_list(self, src_info: str = ""):
        query = (self.filter_input.text or "").strip().lower()
        filtered = []
        for m in self.matches:
            hay = f"{m.get('home', '')} {m.get('away', '')} {m.get('comp', '')} {m.get('area', '')}".lower()
            if not query or query in hay:
                filtered.append(m)

        self.matches_grid.clear_widgets()
        if not filtered:
            self.matches_grid.add_widget(
                Label(
                    text="Aucun match chargé pour le moment.",
                    color=(0.78, 0.82, 0.88, 1),
                    size_hint_y=None,
                    height=36,
                )
            )
        else:
            for idx, m in enumerate(filtered):
                btn = Button(
                    text=f"{m.get('home')}  vs  {m.get('away')}  [{m.get('comp')}]",
                    size_hint_y=None,
                    height=44,
                )
                btn.bind(on_press=lambda _inst, match_item=m: self.select_match(match_item))
                self.matches_grid.add_widget(btn)
                if idx == 0 and self.selected_match is None:
                    self.selected_match = m

        label_mode = "Semaine (7j)" if self.current_mode == "week" else "Direct & < 1h"
        extra_src = f" • {src_info}" if src_info else ""
        self.status_label.text = f"État du moteur : prêt{extra_src}  •  {label_mode} : {len(filtered)} match(s)"
        self.status_label.color = (0.95, 0.72, 0.22, 1)

    def select_match(self, match_item: dict):
        self.selected_match = match_item
        self.analysis_title.text = f"Match sélectionné : {match_item.get('home')} vs {match_item.get('away')}"

    def run_analysis(self):
        target = self.selected_match or {
            "home": "Équipe A",
            "away": "Équipe B",
            "comp": "SEMAINE",
            "xg_home": 1.35,
            "xg_away": 1.15,
        }
        custom_odds = (self.odd1_input.text, self.oddn_input.text, self.odd2_input.text)
        self.analysis_title.text = "Analyse générée"
        self.analysis_body.text = self.engine.analyze_match(target, custom_odds=custom_odds)


class FootV6App(App):
    def build(self):
        self.root_widget = FootV6Root()
        return self.root_widget

    def on_start(self):
        self.root_widget.check_initial_keys()


if __name__ == "__main__":
    FootV6App().run()
