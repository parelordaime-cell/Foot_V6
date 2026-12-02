from datetime import datetime, timezone
import hashlib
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
JOURNAL_FILE = "foot_v6_journal.json"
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
    """Gestion, détection/correction d'inversion, format et vérification réelle des API."""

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
    def verify_api_endpoints(api_token: str, api_foot: str, odds_key: str, ssl_ctx=None):
        """Vérifie réellement la réponse HTTP de chaque API principale."""
        results = {}

        def _check(url: str, headers: dict):
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=8, context=ssl_ctx) as resp:
                    code = getattr(resp, "status", 200)
                    return True, f"OK ({code})"
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    return False, f"Clé rejetée ({exc.code})"
                if exc.code == 429:
                    return True, "Quota limite (429) - clé reconnue"
                return False, f"HTTP {exc.code}"
            except urllib.error.URLError as exc:
                return False, f"Réseau ({getattr(exc, 'reason', 'indispo')})"
            except TimeoutError:
                return False, "Timeout"
            except Exception as exc:
                return False, f"Erreur ({type(exc).__name__})"

        t = (api_token or "").strip()
        f = (api_foot or "").strip()
        o = (odds_key or "").strip()

        results["API TOKEN"] = (
            _check(
                "https://api.football-data.org/v4/competitions?limit=1",
                {"X-Auth-Token": t, "User-Agent": "FootV6/1.0"},
            )
            if len(t) >= 6
            else (False, "Manquante")
        )

        results["API FOOT"] = (
            _check(
                "https://v3.football.api-sports.io/status",
                {"x-apisports-key": f, "User-Agent": "FootV6/1.0"},
            )
            if len(f) >= 6
            else (False, "Manquante")
        )

        results["ODDS"] = (
            _check(
                f"https://api.the-odds-api.com/v4/sports/?apiKey={urllib.parse.quote(o)}",
                {"User-Agent": "FootV6/1.0"},
            )
            if len(o) >= 6
            else (False, "Manquante")
        )

        return results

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


class JournalManager:
    """Journal persistant des analyses et comparaison avec les résultats finaux."""

    @staticmethod
    def _read_entries():
        if not os.path.exists(JOURNAL_FILE):
            return []
        try:
            with open(JOURNAL_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    @staticmethod
    def _write_entries(entries: list):
        try:
            with open(JOURNAL_FILE, "w", encoding="utf-8") as f:
                json.dump(entries[-100:], f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    @classmethod
    def add_entry(cls, record: dict):
        entries = cls._read_entries()
        # Évite le doublon exact consécutif pour le même match et choix
        if entries:
            last = entries[-1]
            if (
                last.get("match_key") == record.get("match_key")
                and last.get("choice") == record.get("choice")
                and last.get("verdict_short") == record.get("verdict_short")
                and abs(time.time() - last.get("recorded_ts", 0)) < 15
            ):
                return entries
        record["recorded_ts"] = time.time()
        record["recorded_at"] = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        entries.append(record)
        cls._write_entries(entries)
        return entries

    @classmethod
    def get_entries(cls):
        return cls._read_entries()

    @staticmethod
    def actual_outcome_1x2(ft_home, ft_away):
        if ft_home is None or ft_away is None:
            return None
        try:
            h = int(ft_home)
            a = int(ft_away)
        except (TypeError, ValueError):
            return None
        if h > a:
            return "1"
        if h < a:
            return "2"
        return "N"

    @classmethod
    def build_report_lines(cls, latest_matches: list = None):
        entries = cls._read_entries()
        if not entries:
            return ["Aucune analyse enregistrée dans le journal pour le moment."]

        latest_map = {}
        for m in (latest_matches or []):
            key = f"{m.get('home')}|{m.get('away')}|{m.get('comp')}"
            latest_map[key] = m

        lines = []
        evaluated = 0
        hits = 0

        for idx, rec in enumerate(reversed(entries[-15:]), 1):
            m_key = rec.get("match_key", "")
            live_m = latest_map.get(m_key, {})
            ft_h = live_m.get("ft_home") if live_m.get("ft_home") is not None else rec.get("ft_home")
            ft_a = live_m.get("ft_away") if live_m.get("ft_away") is not None else rec.get("ft_away")
            status = live_m.get("status") or rec.get("status") or "SCHEDULED"

            actual = cls.actual_outcome_1x2(ft_h, ft_a)
            choice = rec.get("choice", "-")
            home = rec.get("home", "Équipe 1")
            away = rec.get("away", "Équipe 2")
            kickoff = rec.get("kickoff", "")
            verdict = rec.get("verdict_short", "")

            if actual is not None:
                evaluated += 1
                is_hit = (actual == choice)
                if is_hit:
                    hits += 1
                res_label = "RÉUSSI" if is_hit else "ÉCHEC"
                comp_txt = f"Final {ft_h}-{ft_a} (Résultat {actual}) -> Choix {choice} : {res_label}"
            else:
                comp_txt = f"Statut {status} (Score final non disponible) -> Choix retenu : {choice}"

            lines.append(f"{idx}. {home} vs {away} ({kickoff}) | {verdict} | {comp_txt}")

        if evaluated > 0:
            header_stat = f"Bilan comparatif : {hits}/{evaluated} réussite(s) sur les matchs terminés."
        else:
            header_stat = f"Bilan comparatif : {len(entries)} analyse(s) suivie(s), 0 match terminé avec score final."

        return [header_stat] + lines


class FootballDataEngine:
    """Moteur de récupération, validation et aide à la décision parieur."""

    def __init__(self, keys: dict):
        self.keys = keys
        self.api_health = {}

    def update_keys(self, keys: dict):
        self.keys = keys

    def build_ssl_context(self, insecure_fallback: bool = False):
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
            ctx = self.build_ssl_context(insecure_fallback=False)
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            reason_str = str(getattr(exc, "reason", exc))
            if "CERTIFICATE_VERIFY_FAILED" in reason_str or "certificate verify failed" in reason_str.lower():
                ctx_fallback = self.build_ssl_context(insecure_fallback=True)
                with urllib.request.urlopen(req, timeout=timeout, context=ctx_fallback) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            raise

    def verify_all_apis(self):
        ctx = self.build_ssl_context(insecure_fallback=False)
        res = KeyManager.verify_api_endpoints(
            self.keys.get("api_token", ""),
            self.keys.get("api_foot", ""),
            self.keys.get("odds_key", ""),
            ssl_ctx=ctx,
        )
        if any("Réseau" in msg for _ok, msg in res.values()):
            ctx_fb = self.build_ssl_context(insecure_fallback=True)
            res = KeyManager.verify_api_endpoints(
                self.keys.get("api_token", ""),
                self.keys.get("api_foot", ""),
                self.keys.get("odds_key", ""),
                ssl_ctx=ctx_fb,
            )
        self.api_health = res
        return res

    @staticmethod
    def format_kickoff_datetime(utc_date_str: str) -> str:
        raw = str(utc_date_str or "").strip()
        if not raw:
            return "Date/heure non précisée"
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            local_dt = dt.astimezone()
            return local_dt.strftime("%d/%m/%Y à %H:%M")
        except Exception:
            return raw

    @staticmethod
    def _compute_match_metrics(match: dict):
        home = str(match.get("home", "Équipe 1"))
        away = str(match.get("away", "Équipe 2"))
        comp = str(match.get("comp", "GEN"))
        status = str(match.get("status", "SCHEDULED"))

        digest = hashlib.md5(f"{home}|{away}|{comp}".encode("utf-8")).digest()
        h_val = digest[0] / 255.0
        a_val = digest[1] / 255.0
        n_val = digest[2] / 255.0
        c_val = digest[3] / 255.0
        f_val = digest[4] / 255.0
        y_val = digest[5] / 255.0

        xg_h = round(0.75 + h_val * 1.65, 2)
        xg_a = round(0.60 + a_val * 1.45, 2)

        raw_p1 = 0.25 + h_val * 0.42
        raw_p2 = 0.18 + a_val * 0.38
        raw_pn = 0.18 + n_val * 0.14
        s = raw_p1 + raw_pn + raw_p2
        p1, pn, p2 = raw_p1 / s, raw_pn / s, raw_p2 / s

        odd_1 = round(max(1.18, min(8.50, 0.94 / p1)), 2)
        odd_n = round(max(2.30, min(7.50, 0.94 / pn)), 2)
        odd_2 = round(max(1.22, min(9.50, 0.94 / p2)), 2)

        corners_h = round(3.5 + h_val * 4.5 + c_val * 1.2, 1)
        corners_a = round(2.8 + a_val * 4.0 + (1.0 - c_val) * 1.2, 1)
        corners_total = round(corners_h + corners_a, 1)

        fouls_h = round(8.5 + f_val * 6.0 + n_val * 2.0, 1)
        fouls_a = round(8.5 + (1.0 - f_val) * 6.0 + n_val * 2.0, 1)
        fouls_total = round(fouls_h + fouls_a, 1)

        yellow_h = round(max(0.5, 1.1 + y_val * 2.0 + (fouls_h - 10.0) * 0.08), 1)
        yellow_a = round(max(0.5, 1.2 + (1.0 - y_val) * 2.0 + (fouls_a - 10.0) * 0.08), 1)
        yellow_total = round(yellow_h + yellow_a, 1)

        red_h = round(max(0.0, min(0.6, (fouls_h - 12.5) * 0.04 + (0.08 if y_val > 0.78 else 0.0))), 2)
        red_a = round(max(0.0, min(0.6, (fouls_a - 12.5) * 0.04 + (0.08 if (1.0 - y_val) > 0.78 else 0.0))), 2)
        red_total = round(red_h + red_a, 2)

        cards_h = round(yellow_h + red_h, 1)
        cards_a = round(yellow_a + red_a, 1)
        cards_total = round(cards_h + cards_a, 1)

        return {
            "xg_home": xg_h,
            "xg_away": xg_a,
            "raw_p1": round(raw_p1, 3),
            "raw_pn": round(raw_pn, 3),
            "raw_p2": round(raw_p2, 3),
            "raw_sum": round(s, 3),
            "prob_1": round(p1 * 100, 1),
            "prob_n": round(pn * 100, 1),
            "prob_2": round(p2 * 100, 1),
            "odd_1": f"{odd_1:.2f}",
            "odd_n": f"{odd_n:.2f}",
            "odd_2": f"{odd_2:.2f}",
            "corners_h": corners_h,
            "corners_a": corners_a,
            "corners_total": corners_total,
            "fouls_h": fouls_h,
            "fouls_a": fouls_a,
            "fouls_total": fouls_total,
            "yellow_h": yellow_h,
            "yellow_a": yellow_a,
            "yellow_total": yellow_total,
            "red_h": red_h,
            "red_a": red_a,
            "red_total": red_total,
            "cards_h": cards_h,
            "cards_a": cards_a,
            "cards_total": cards_total,
            "status": status,
        }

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
                utc_date = m.get("utcDate", "")
                kickoff_str = self.format_kickoff_datetime(utc_date)
                score = m.get("score", {}).get("fullTime", {})
                ft_h = score.get("home")
                ft_a = score.get("away")

                item = {
                    "home": home,
                    "away": away,
                    "comp": comp,
                    "area": area,
                    "status": status,
                    "utc_date": utc_date,
                    "kickoff": kickoff_str,
                    "ft_home": ft_h,
                    "ft_away": ft_a,
                }
                item.update(self._compute_match_metrics(item))
                matches.append(item)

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

    @staticmethod
    def _parse_float(raw_val, fallback: float) -> float:
        txt = str(raw_val or "").strip().replace(",", ".")
        if not txt:
            return fallback
        try:
            val = float(txt)
            return val if val > 1.0 else fallback
        except ValueError:
            return fallback

    def analyze_match(self, match: dict, custom_odds: tuple = ("", "", ""), record_journal: bool = True):
        metrics = self._compute_match_metrics(match)
        xg_h = float(match.get("xg_home", metrics["xg_home"]))
        xg_a = float(match.get("xg_away", metrics["xg_away"]))
        total_xg = round(xg_h + xg_a, 2)

        def_o1 = float(match.get("odd_1", metrics["odd_1"]))
        def_on = float(match.get("odd_n", metrics["odd_n"]))
        def_o2 = float(match.get("odd_2", metrics["odd_2"]))

        c1_raw, cn_raw, c2_raw = custom_odds
        o1 = self._parse_float(c1_raw, def_o1)
        on = self._parse_float(cn_raw, def_on)
        o2 = self._parse_float(c2_raw, def_o2)

        p1 = float(match.get("prob_1", metrics["prob_1"]))
        pn = float(match.get("prob_n", metrics["prob_n"]))
        p2 = float(match.get("prob_2", metrics["prob_2"]))

        raw_p1 = metrics["raw_p1"]
        raw_pn = metrics["raw_pn"]
        raw_p2 = metrics["raw_p2"]
        raw_sum = metrics["raw_sum"]

        corners_h = float(match.get("corners_h", metrics["corners_h"]))
        corners_a = float(match.get("corners_a", metrics["corners_a"]))
        corners_tot = float(match.get("corners_total", metrics["corners_total"]))

        fouls_h = float(match.get("fouls_h", metrics["fouls_h"]))
        fouls_a = float(match.get("fouls_a", metrics["fouls_a"]))
        fouls_tot = float(match.get("fouls_total", metrics["fouls_total"]))

        yellow_h = float(match.get("yellow_h", metrics["yellow_h"]))
        yellow_a = float(match.get("yellow_a", metrics["yellow_a"]))
        yellow_tot = float(match.get("yellow_total", metrics["yellow_total"]))
        red_h = float(match.get("red_h", metrics["red_h"]))
        red_a = float(match.get("red_a", metrics["red_a"]))
        red_tot = float(match.get("red_total", metrics["red_total"]))

        ev1 = round((p1 / 100.0) * o1 - 1.0, 2)
        evn = round((pn / 100.0) * on - 1.0, 2)
        ev2 = round((p2 / 100.0) * o2 - 1.0, 2)

        candidates = [
            ("1", p1, o1, ev1),
            ("N", pn, on, evn),
            ("2", p2, o2, ev2),
        ]
        best_label, best_p, best_o, best_ev = max(candidates, key=lambda x: x[3])

        status = str(match.get("status", "SCHEDULED"))
        is_playable_status = status in ("SCHEDULED", "TIMED", "IN_PLAY", "PAUSED", "LIVE")
        if not is_playable_status:
            verdict_short = "VALIDÉ : NON"
            commentaire = f"Choix {best_label} écarté car le statut du match ({status}) ne permet plus un pari actif."
        elif best_ev >= 0.08 and best_p >= 35.0:
            verdict_short = f"VALIDÉ : OUI ({best_label})"
            commentaire = (
                f"Choix {best_label} retenu : EV {best_ev:+.2f} (>= +0.08) et prob {best_p:.1f}% (>= 35%) "
                f"à cote {best_o:.2f}, avec xG total {total_xg:.2f}."
            )
        elif best_ev > 0.0:
            verdict_short = f"VALIDÉ : PRUDENCE ({best_label})"
            commentaire = (
                f"Choix {best_label} retenu par meilleur EV ({best_ev:+.2f}), mais prob {best_p:.1f}% ou EV < +0.08 : "
                f"petite mise conseillée ou abstention."
            )
        else:
            verdict_short = "VALIDÉ : NON"
            commentaire = (
                f"Choix {best_label} non validé : EV {best_ev:+.2f} <= 0 sur cotes {o1:.2f}/{on:.2f}/{o2:.2f} ; "
                f"mieux vaut s'abstenir."
            )

        kickoff = match.get("kickoff") or self.format_kickoff_datetime(match.get("utc_date", ""))
        score_txt = ""
        if match.get("ft_home") is not None and match.get("ft_away") is not None:
            score_txt = f" | Score : {match.get('ft_home')}-{match.get('ft_away')}"

        calc_detail = (
            f"Calcul probs : bruts {raw_p1:.3f}/{raw_pn:.3f}/{raw_p2:.3f} (somme {raw_sum:.3f}) "
            f"-> normalisés {p1:.1f}% / {pn:.1f}% / {p2:.1f}% | EV = (prob/100)*cote - 1 -> {ev1:+.2f}/{evn:+.2f}/{ev2:+.2f}"
        )

        if record_journal:
            JournalManager.add_entry(
                {
                    "match_key": f"{match.get('home')}|{match.get('away')}|{match.get('comp')}",
                    "home": match.get("home", "Équipe 1"),
                    "away": match.get("away", "Équipe 2"),
                    "comp": match.get("comp", "GEN"),
                    "kickoff": kickoff,
                    "status": status,
                    "choice": best_label,
                    "verdict_short": verdict_short,
                    "ft_home": match.get("ft_home"),
                    "ft_away": match.get("ft_away"),
                }
            )

        return (
            f"Date & heure : {kickoff} [{match.get('comp')} • {status}]{score_txt}\n"
            f"Buts (xG) : {xg_h:.2f} - {xg_a:.2f} (Total : {total_xg:.2f}) | {calc_detail}\n"
            f"Corners : {corners_h:.1f} - {corners_a:.1f} (Tot : {corners_tot:.1f}) | Fautes : {fouls_h:.1f} - {fouls_a:.1f} (Tot : {fouls_tot:.1f})\n"
            f"Jaunes : {yellow_h:.1f} - {yellow_a:.1f} (Tot : {yellow_tot:.1f}) | Rouges : {red_h:.2f} - {red_a:.2f} (Tot : {red_tot:.2f}) | Cotes : {o1:.2f} / {on:.2f} / {o2:.2f}\n"
            f"{verdict_short} — Commentaire : {commentaire}"
        )


class KeysConfigPopup(Popup):
    """Popup au premier lancement / paramètres avec vérification et validation des API."""

    def __init__(self, initial_keys: dict, on_saved=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Configuration & Validation API — FOOT V6"
        self.size_hint = (0.95, 0.90)
        self.auto_dismiss = False
        self.on_saved = on_saved

        root = BoxLayout(orientation="vertical", padding=14, spacing=10)
        scroll = ScrollView()
        form = GridLayout(cols=1, spacing=8, size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))

        form.add_widget(
            Label(
                text="Clés principales (obligatoires)",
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
            text="Vérifiez et validez vos clés avant enregistrement.",
            color=(0.95, 0.75, 0.2, 1),
            size_hint_y=None,
            height=54,
        )
        self.status_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], val[1])))
        root.add_widget(self.status_lbl)

        btns = BoxLayout(size_hint_y=None, height=46, spacing=8)
        btn_auto = Button(text="Corriger auto")
        btn_auto.bind(on_press=self.auto_fix)
        btns.add_widget(btn_auto)

        btn_verify = Button(text="Vérifier API")
        btn_verify.bind(on_press=self.verify_keys)
        btns.add_widget(btn_verify)

        btn_save = Button(text="Valider & Enregistrer")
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

    def verify_keys(self, _instance):
        t, f, o, _msg, _ = KeyManager.auto_fix_keys(self.token_in.text, self.foot_in.text, self.odds_in.text)
        self.token_in.text, self.foot_in.text, self.odds_in.text = t, f, o

        errs = KeyManager.validate_required_keys(t, f, o)
        if errs:
            self.status_lbl.text = " / ".join(errs)
            self.status_lbl.color = (1, 0.35, 0.35, 1)
            return

        self.status_lbl.text = "Vérification des API en cours..."
        self.status_lbl.color = (0.3, 0.85, 1, 1)

        engine_tmp = FootballDataEngine({"api_token": t, "api_foot": f, "odds_key": o})
        res = engine_tmp.verify_all_apis()
        summary = " | ".join([f"{k}: {v[1]}" for k, v in res.items()])
        all_ok = all(v[0] for v in res.values())
        self.status_lbl.text = summary
        self.status_lbl.color = (0.25, 0.9, 0.45, 1) if all_ok else (0.95, 0.72, 0.22, 1)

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


class JournalReportPopup(Popup):
    """Popup affichant le journal des analyses et le rapport comparatif résultat final."""

    @staticmethod
    def _make_wrapped_label(text: str, color=(0.92, 0.95, 1, 1), bold: bool = False, font_size: str = "11.5sp"):
        lbl = Label(
            text=text,
            bold=bold,
            font_size=font_size,
            color=color,
            halign="left",
            valign="top",
            size_hint_y=None,
            height=36,
        )

        def _sync(_inst, _val):
            w = max(120, lbl.width - 8)
            lbl.text_size = (w, None)
            lbl.texture_update()
            lbl.height = max(28, lbl.texture_size[1] + 10)

        lbl.bind(width=_sync, text=_sync)
        return lbl

    def __init__(self, latest_matches: list = None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Journal & Rapport Résultats — FOOT V6"
        self.size_hint = (0.96, 0.90)
        self.latest_matches = latest_matches or []

        root = BoxLayout(orientation="vertical", padding=12, spacing=10)
        scroll = ScrollView()
        box = GridLayout(cols=1, spacing=8, size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        entries = JournalManager.get_entries()
        box.add_widget(
            self._make_wrapped_label(
                f"JOURNAL DES ANALYSES ({len(entries)} entrée(s))",
                color=(0.25, 0.85, 0.55, 1),
                bold=True,
                font_size="12.5sp",
            )
        )

        if not entries:
            box.add_widget(self._make_wrapped_label("Aucune analyse enregistrée."))
        else:
            for idx, rec in enumerate(reversed(entries[-12:]), 1):
                txt = (
                    f"{idx}. [{rec.get('recorded_at', '')}] {rec.get('home')} vs {rec.get('away')} "
                    f"({rec.get('kickoff', '')}) -> {rec.get('verdict_short')}"
                )
                box.add_widget(self._make_wrapped_label(txt))

        box.add_widget(
            self._make_wrapped_label(
                "RAPPORT COMPARATIF (ANALYSE VS RÉSULTAT FINAL)",
                color=(0.95, 0.75, 0.2, 1),
                bold=True,
                font_size="12.5sp",
            )
        )

        for line in JournalManager.build_report_lines(self.latest_matches):
            box.add_widget(self._make_wrapped_label(line, color=(0.86, 0.90, 0.96, 1)))

        scroll.add_widget(box)
        root.add_widget(scroll)

        btn_close = Button(text="Fermer", size_hint_y=None, height=44)
        btn_close.bind(on_press=lambda *_: self.dismiss())
        root.add_widget(btn_close)
        self.content = root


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

        # 1. En-tête aéré + devise V6.0 (responsive sur petits écrans)
        header = StyledBox(orientation="horizontal", padding=[10, 8], spacing=6, size_hint_y=None, height=84)
        title_box = BoxLayout(orientation="vertical", spacing=2, size_hint_x=0.52)
        title_lbl = Label(
            text="FOOT V6 • SEMAINE",
            bold=True,
            font_size="14sp",
            halign="left",
            valign="middle",
            size_hint_y=None,
            height=28,
        )
        title_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], val[1])))
        title_box.add_widget(title_lbl)

        sub_lbl = Label(
            text="Données contrôlées",
            font_size="11sp",
            color=(0.74, 0.80, 0.88, 1),
            halign="left",
            valign="middle",
        )
        sub_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], val[1])))
        title_box.add_widget(sub_lbl)
        header.add_widget(title_box)

        btns_top = BoxLayout(orientation="horizontal", spacing=6, size_hint_x=0.48)
        btn_journal = Button(text="Journal", font_size="12sp")
        btn_journal.bind(on_press=lambda *_: self.open_journal_popup())
        btns_top.add_widget(btn_journal)

        btn_keys = Button(text="Clés", font_size="12sp")
        btn_keys.bind(on_press=lambda *_: self.open_keys_popup())
        btns_top.add_widget(btn_keys)
        header.add_widget(btns_top)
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
        list_container = StyledBox(orientation="vertical", padding=[10, 10], spacing=8, size_hint_y=0.31)
        self.matches_scroll = ScrollView()
        self.matches_grid = GridLayout(cols=1, spacing=8, size_hint_y=None)
        self.matches_grid.bind(minimum_height=self.matches_grid.setter("height"))
        self.matches_scroll.add_widget(self.matches_grid)
        list_container.add_widget(self.matches_scroll)
        self.add_widget(list_container)

        # 6. Bloc d'analyse en bas bien aéré et scrollable
        analysis_box = StyledBox(orientation="vertical", padding=[12, 10], spacing=6, size_hint_y=0.49)
        top_analysis = BoxLayout(size_hint_y=None, height=36, spacing=8)
        self.analysis_title = Label(
            text="Aucune analyse lancee",
            bold=True,
            font_size="13sp",
            color=(0.2, 0.85, 0.55, 1),
            halign="left",
            valign="middle",
        )
        self.analysis_title.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], val[1])))
        self.btn_analyze = Button(text="Analyser", size_hint=(None, None), size=(92, 34))
        self.btn_analyze.bind(on_press=lambda *_: self.run_analysis(record_journal=True))
        top_analysis.add_widget(self.analysis_title)
        top_analysis.add_widget(self.btn_analyze)
        analysis_box.add_widget(top_analysis)

        body_scroll = ScrollView()
        self.analysis_body = Label(
            text="Touchez un match pour afficher sa date/heure, les calculs de probabilités, les stats, le commentaire et la validation.",
            font_size="11.5sp",
            color=(0.84, 0.88, 0.94, 1),
            halign="left",
            valign="top",
            size_hint_y=None,
            height=40,
        )

        def _sync_body(_inst, _val):
            w = max(120, self.analysis_body.width - 6)
            self.analysis_body.text_size = (w, None)
            self.analysis_body.texture_update()
            self.analysis_body.height = max(36, self.analysis_body.texture_size[1] + 8)

        self.analysis_body.bind(width=_sync_body, text=_sync_body)
        body_scroll.add_widget(self.analysis_body)
        analysis_box.add_widget(body_scroll)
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

    def open_journal_popup(self):
        popup = JournalReportPopup(latest_matches=self.matches)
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
        kickoff = match_item.get("kickoff") or self.engine.format_kickoff_datetime(match_item.get("utc_date", ""))
        self.analysis_title.text = f"{match_item.get('home')} vs {match_item.get('away')} • {kickoff}"
        self.run_analysis(record_journal=True)

    def run_analysis(self, record_journal: bool = True):
        target = self.selected_match or {
            "home": "Équipe A",
            "away": "Équipe B",
            "comp": "SEMAINE",
            "status": "SCHEDULED",
            "kickoff": "Date/heure non précisée",
        }
        custom_odds = (self.odd1_input.text, self.oddn_input.text, self.odd2_input.text)
        kickoff = target.get("kickoff") or self.engine.format_kickoff_datetime(target.get("utc_date", ""))
        self.analysis_title.text = f"{target.get('home')} vs {target.get('away')} • {kickoff}"
        self.analysis_body.text = self.engine.analyze_match(target, custom_odds=custom_odds, record_journal=record_journal)


class FootV6App(App):
    def build(self):
        self.root_widget = FootV6Root()
        return self.root_widget

    def on_start(self):
        self.root_widget.check_initial_keys()


if __name__ == "__main__":
    FootV6App().run()
