# -*- coding: utf-8 -*-
# ─────────────────────────────────────────────────────────────────────────────
#  CLAUDE CODE LAUNCHER · NIGHT SIGNAL
#  Taha Semi Akalın marka & arayüz dili — "gece · sinyal · kanıt"
#  Yalnızca arayüz güncellendi; tüm başlatma/proxy/bat mantığı aynıdır.
# ─────────────────────────────────────────────────────────────────────────────
import subprocess
import threading
import json
import urllib.request
import os
import sys
import re
import math
import time
import random
import shutil
import tkinter as tk
import tkinter.font as tkfont

try:
    import customtkinter as ctk
except ImportError:
    print("Lutfen once: pip install customtkinter")
    sys.exit(1)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# ── Backend sabitleri ─────────────────────────────────────────────────────────
# Yollar artık sabit değil: exe/script nerede çalışıyorsa oradan çözülür,
# böylece proje başka bir klasöre taşınsa da çalışır.
def _app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _resource_path(name):
    base = getattr(sys, "_MEIPASS", _app_dir())
    return os.path.join(base, name)


def _find_claude_cmd():
    candidates = [
        os.path.join(os.environ.get("APPDATA", ""), "npm", "claude.cmd"),
        shutil.which("claude.cmd"),
        shutil.which("claude"),
    ]
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return candidates[0]


def _resolve_litellm_config():
    local = os.path.join(_app_dir(), "litellm_config.yaml")
    if os.path.exists(local):
        return local
    bundled = _resource_path("litellm_config.yaml")
    if os.path.exists(bundled):
        try:
            shutil.copyfile(bundled, local)
            return local
        except OSError:
            return bundled
    return local


OLLAMA_URL      = "http://localhost:11434"
CLAUDE_CMD      = _find_claude_cmd()
LITELLM_CONFIG  = _resolve_litellm_config()
LITELLM_PORT    = 4000

# ── NIGHT SIGNAL token'ları ───────────────────────────────────────────────────
# Ana palet: #16115E → #3730AA → #FF653F → #FFC85C
BG       = "#16115E"   # ana zemin, gece laciverti
BG2      = "#0E0A3C"   # derin bant: liste, kod alanı, footer
PANEL    = "#1C1670"   # kart yüzeyi
PANEL2   = "#221B82"   # vurgulu kart yüzeyi (seçili)
INDIGO   = "#3730AA"   # yapısal dolgu, scrollbar thumb
INDIGO_L = "#7B74E0"   # çizgi / ağ / bağlantı ışığı
CORAL    = "#FF653F"   # birincil aksiyon, numara, sinyal
AMBER    = "#FFC85C"   # vurgu, aktif durum, yıldız
TEXT     = "#F4F2FF"
MUTED    = "#ABA6DE"

# hairline'ler (rgba → zemine önceden kompozitlenmiş; token eklemesi, sapma değil)
LINE     = "#302B80"   # rgba(123,116,224,.26) over BG
LINE2    = "#49439F"   # rgba(123,116,224,.50) over BG
LINE_P   = "#352E8D"   # .26 over PANEL
LINE2_P  = "#4C45A8"   # .50 over PANEL

# türetilmiş etkileşim token'ları (ekleme)
PANEL_H  = "#26208A"   # kart hover
INDIGO_H = "#453CC0"   # indigo buton hover
CORAL_D  = "#E0502E"   # coral hover / basılı
GLOW     = ["#1A1465", "#201A72", "#282180", "#31298F"]  # ışık imleci katmanları


class LauncherApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Claude Code Launcher · Night Signal")
        self.geometry("780x900")
        self.minsize(740, 820)
        self.configure(fg_color=BG)

        self.selected_model = None
        self.model_rows     = []
        self._alive         = True
        self._toast_id      = 0
        self._current_cmd   = ""
        self._t0            = time.perf_counter()
        self._after_id      = None
        self._running_models = []   # /api/ps — bellekte yüklü modeller
        self._confirming     = False

        self._pick_fonts()
        self._build_ui()
        self.after(150, self._fit_to_screen)
        self._init_starfield()
        self._load_models()
        self._tick()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all("<Motion>", self._on_motion, add="+")

    # ── Pencereyi ekrana sığdır ───────────────────────────────────────────────
    def _fit_to_screen(self):
        """Yüksek DPI/ölçekte pencere ekrandan taşmasın; alt butonlar görünür kalsın."""
        try:
            self.update_idletasks()
            w, h = self.winfo_width(), self.winfo_height()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            if w < 10 or h < 10:
                self._fit_tries = getattr(self, "_fit_tries", 0) + 1
                if self._fit_tries < 5:
                    self.after(150, self._fit_to_screen)
                return
            # CTk geometry'yi kendi ölçek katsayısıyla çarptığı için oran üzerinden küçült
            arg_w = int(min(780, sw * 0.94 * (780.0 / w)))
            arg_h = int(min(900, sh * 0.92 * (900.0 / h)))
            arg_w, arg_h = max(arg_w, 620), max(arg_h, 560)
            if (arg_w, arg_h) != (780, 900):
                self.geometry(f"{arg_w}x{arg_h}")
                self.minsize(min(620, arg_w), min(560, arg_h))
                self.update_idletasks()
            # pencere konumu ekran dışına taşarsa içeri al (alt butonlar kırpılmasın)
            x, y = self.winfo_rootx(), self.winfo_rooty()
            w2, h2 = self.winfo_width(), self.winfo_height()
            nx = max(0, min(x, sw - w2))
            ny = max(0, min(y, sh - h2))
            if (nx, ny) != (x, y):
                scale = (w2 / float(arg_w)) if arg_w else 1.0
                tk.Wm.geometry(self, f"+{int(nx / scale)}+{int(ny / scale)}")
        except Exception:
            pass

    # ── Font seçimi: Syne → Bahnschrift → Segoe UI ────────────────────────────
    def _pick_fonts(self):
        fams = set(tkfont.families(self))
        self.F_DISPLAY = "Syne" if "Syne" in fams else (
            "Bahnschrift" if "Bahnschrift" in fams else "Segoe UI")
        self.F_BODY = "Segoe UI" if "Segoe UI" in fams else "Helvetica"
        self.F_MONO = next((f for f in ("Cascadia Code", "Cascadia Mono", "Consolas")
                            if f in fams), "Courier")
        self.F_GLYPH = "Segoe UI Symbol" if "Segoe UI Symbol" in fams else self.F_BODY

    # ── UI ────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Yıldız alanı + signal mesh (en alt katman)
        self.bg_canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.bg_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.bg_canvas.bind("<Configure>", self._on_bg_resize)
        self._bw, self._bh = 780, 900

        # Footer: hayalet maskot + kaşe bandı (derin bant)
        self.footer = tk.Canvas(self, bg=BG2, highlightthickness=0, bd=0, height=64)
        self.footer.pack(side="bottom", fill="x")
        self.footer.bind("<Configure>", self._on_footer_resize)
        self._build_footer_items()

        # ── Header ──
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(18, 0))

        self.seal = tk.Canvas(header, width=60, height=60, bg=BG,
                              highlightthickness=0, bd=0)
        self.seal.pack(side="left", padx=(0, 14))
        self._build_seal_items()

        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            titles, text="CLAUDE CODE LAUNCHER",
            font=ctk.CTkFont(family=self.F_DISPLAY, size=21, weight="bold"),
            text_color=TEXT, anchor="w"
        ).pack(anchor="w")
        ctk.CTkLabel(
            titles, text="Night Signal · yerel model istasyonu — local model station",
            font=ctk.CTkFont(family=self.F_BODY, size=11),
            text_color=MUTED, anchor="w"
        ).pack(anchor="w", pady=(2, 0))

        chip = ctk.CTkFrame(header, fg_color=PANEL2, corner_radius=16,
                            border_width=1, border_color=LINE2_P)
        chip.pack(side="right", padx=(10, 0))
        self.status_label = ctk.CTkLabel(
            chip, text="● bağlanıyor · connecting",
            font=ctk.CTkFont(family=self.F_MONO, size=11),
            text_color=MUTED
        )
        self.status_label.pack(padx=14, pady=7)

        # ── LiteLLM bar ──
        litellm_bar = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12,
                                   border_width=1, border_color=LINE_P)
        litellm_bar.pack(fill="x", padx=22, pady=(14, 0))
        ctk.CTkLabel(
            litellm_bar, text="✦",
            font=ctk.CTkFont(family=self.F_GLYPH, size=15),
            text_color=AMBER
        ).pack(side="left", padx=(14, 6), pady=10)
        ctk.CTkLabel(
            litellm_bar, text="LiteLLM Proxy",
            font=ctk.CTkFont(family=self.F_BODY, size=12, weight="bold"),
            text_color=TEXT
        ).pack(side="left")
        ctk.CTkLabel(
            litellm_bar, text="config ile ayrı pencerede başlar · starts in a new window",
            font=ctk.CTkFont(family=self.F_BODY, size=10),
            text_color=MUTED
        ).pack(side="left", padx=8)
        self.litellm_ps_btn = ctk.CTkButton(
            litellm_bar, text="▶ PS'de Başlat",
            width=118, height=28, corner_radius=8,
            font=ctk.CTkFont(family=self.F_BODY, size=11, weight="bold"),
            fg_color=INDIGO, hover_color=INDIGO_H,
            border_width=1, border_color=INDIGO_L,
            text_color=TEXT,
            command=self._launch_litellm_ps
        )
        self.litellm_ps_btn.pack(side="right", padx=12, pady=8)

        # ── Model listesi başlığı ──
        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=22, pady=(16, 6))
        ctk.CTkLabel(
            btn_row, text="YÜKLÜ MODELLER",
            font=ctk.CTkFont(family=self.F_DISPLAY, size=12, weight="bold"),
            text_color=TEXT
        ).pack(side="left")
        ctk.CTkLabel(
            btn_row, text="· installed models",
            font=ctk.CTkFont(family=self.F_BODY, size=10),
            text_color=MUTED
        ).pack(side="left", padx=6)
        ctk.CTkButton(
            btn_row, text="↺ Yenile · Refresh", width=124, height=26,
            corner_radius=8,
            font=ctk.CTkFont(family=self.F_BODY, size=11),
            fg_color=PANEL, hover_color=PANEL_H,
            border_width=1, border_color=LINE2_P,
            text_color=MUTED,
            command=self._load_models
        ).pack(side="right", padx=(6, 0))
        self.force_btn = ctk.CTkButton(
            btn_row, text="✕ Force Stop", width=104, height=26,
            corner_radius=8,
            font=ctk.CTkFont(family=self.F_BODY, size=11, weight="bold"),
            fg_color=PANEL, hover_color=PANEL_H,
            border_width=1, border_color=CORAL,
            text_color=CORAL, text_color_disabled=MUTED,
            command=self._confirm_force_stop
        )
        self.force_btn.pack(side="right", padx=(6, 0))
        self.stop_btn = ctk.CTkButton(
            btn_row, text="■ Durdur · Stop", width=112, height=26,
            corner_radius=8,
            font=ctk.CTkFont(family=self.F_BODY, size=11, weight="bold"),
            fg_color=PANEL, hover_color=PANEL_H,
            border_width=1, border_color=LINE2_P,
            text_color=MUTED, text_color_disabled=MUTED,
            state="disabled",
            command=self._stop_running_model
        )
        self.stop_btn.pack(side="right", padx=(6, 0))

        # ── Model listesi (derin bant + marka scrollbar'ı) ──
        self.model_frame = ctk.CTkScrollableFrame(
            self, fg_color=BG2,
            border_width=1, border_color=LINE,
            corner_radius=14, height=230,
            scrollbar_fg_color=BG2,
            scrollbar_button_color=INDIGO,
            scrollbar_button_hover_color=INDIGO_L
        )
        # pack çağrısı _build_ui sonunda: alt bloklar önce yerleşsin

        # ── Komut kutusu ──
        cmd_head = ctk.CTkFrame(self, fg_color="transparent")
        ctk.CTkLabel(
            cmd_head, text="POWERSHELL KOMUTU",
            font=ctk.CTkFont(family=self.F_DISPLAY, size=12, weight="bold"),
            text_color=TEXT
        ).pack(side="left")
        ctk.CTkLabel(
            cmd_head, text="· command",
            font=ctk.CTkFont(family=self.F_BODY, size=10),
            text_color=MUTED
        ).pack(side="left", padx=6)

        cmd_outer = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=14,
                                 border_width=1, border_color=LINE_P)
        dots_bar = ctk.CTkFrame(cmd_outer, fg_color=PANEL, corner_radius=0, height=30)
        dots_bar.pack(fill="x")
        for color in (CORAL, AMBER, INDIGO_L):
            ctk.CTkLabel(dots_bar, text="●", text_color=color,
                         font=ctk.CTkFont(size=10)).pack(side="left", padx=(8, 2), pady=6)
        ctk.CTkButton(
            dots_bar, text="⧉ kopyala · copy", width=110, height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=self.F_BODY, size=10),
            fg_color=PANEL, hover_color=PANEL_H,
            border_width=1, border_color=LINE2_P,
            text_color=MUTED,
            command=self._copy_cmd
        ).pack(side="right", padx=10, pady=4)
        ctk.CTkLabel(
            dots_bar, text="pwsh · NS-01",
            font=ctk.CTkFont(family=self.F_MONO, size=9),
            text_color=MUTED
        ).pack(side="right", padx=4)

        self.cmd_text = ctk.CTkTextbox(
            cmd_outer, height=100,
            font=ctk.CTkFont(family=self.F_MONO, size=12),
            fg_color=BG2, text_color=TEXT,
            border_width=0, wrap="none", corner_radius=8,
            scrollbar_button_color=INDIGO,
            scrollbar_button_hover_color=INDIGO_L
        )
        self.cmd_text.pack(fill="x", padx=12, pady=(2, 12))
        _txt = getattr(self.cmd_text, "_textbox", self.cmd_text)
        _txt.tag_configure("k", foreground=CORAL)    # $env: değişkenleri
        _txt.tag_configure("s", foreground=AMBER)    # dizeler
        _txt.tag_configure("c", foreground=MUTED)    # yorumlar
        self._set_cmd("# Önce bir model seç… · select a model first")

        # ── Alt butonlar ──
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.launch_btn = ctk.CTkButton(
            btn_frame, text="▶  Claude Code Başlat · Launch",
            font=ctk.CTkFont(family=self.F_DISPLAY, size=14, weight="bold"),
            height=50, corner_radius=12,
            fg_color=PANEL2, hover_color=CORAL_D,
            text_color=BG2, text_color_disabled=MUTED,
            state="disabled",
            command=self._launch
        )
        self.launch_btn.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.bat_btn = ctk.CTkButton(
            btn_frame, text="⤓ .bat",
            font=ctk.CTkFont(family=self.F_BODY, size=13, weight="bold"),
            height=50, width=96, corner_radius=12,
            fg_color=PANEL, hover_color=PANEL_H,
            border_width=1, border_color=LINE2_P,
            text_color=TEXT, text_color_disabled=MUTED,
            state="disabled",
            command=self._save_bat
        )
        self.bat_btn.pack(side="right")

        # ── Toast ──
        self.toast_label = ctk.CTkLabel(
            self, text="",
            font=ctk.CTkFont(family=self.F_MONO, size=11),
            text_color=AMBER
        )

        # ── Yerleşim: alt bloklar önce, model listesi kalan alanı alır ──
        # Böylece pencere/ölçek ne olursa olsun "Başlat" butonu asla kırpılmaz.
        self.toast_label.pack(side="bottom", pady=(2, 8))
        btn_frame.pack(side="bottom", fill="x", padx=22, pady=(14, 4))
        cmd_outer.pack(side="bottom", fill="x", padx=22)
        cmd_head.pack(side="bottom", fill="x", padx=22, pady=(14, 4))
        self.model_frame.pack(side="top", fill="both", expand=True, padx=22)

    # ── Yıldız alanı + signal mesh + ışık imleci ──────────────────────────────
    def _init_starfield(self):
        rng = random.Random(7)
        self._stars = []
        for i in range(30):
            kind = "signal" if i % 7 == 0 else "field"
            self._stars.append({
                "nx": rng.uniform(0.02, 0.98), "ny": rng.uniform(0.02, 0.98),
                "r": rng.uniform(1.0, 2.2), "ph": rng.uniform(0, 6.28),
                "sp": rng.uniform(0.4, 1.1), "kind": kind,
                "id": self.bg_canvas.create_oval(0, 0, 0, 0, fill=TEXT, outline="")
            })
        self._mesh = [self.bg_canvas.create_line(0, 0, 0, 0, fill=LINE, width=1,
                                                 state="hidden") for _ in range(40)]
        self._glow_ids = [
            self.bg_canvas.create_oval(0, 0, 0, 0, fill=c, outline="") for c in GLOW
        ]
        self._glow_core = self.bg_canvas.create_oval(0, 0, 0, 0, fill=INDIGO_L, outline="")
        self._gx, self._gy = self._bw / 2, self._bh / 2
        self._tx, self._ty = self._gx, self._gy
        for sid in self._glow_ids + [self._glow_core]:
            self.bg_canvas.tag_lower(sid)
        for lid in self._mesh:
            self.bg_canvas.tag_raise(lid, self._glow_ids[-1])
        for st in self._stars:
            self.bg_canvas.tag_raise(st["id"])

    def _on_bg_resize(self, e):
        self._bw, self._bh = max(e.width, 1), max(e.height, 1)

    def _on_motion(self, e):
        try:
            self._tx = e.x_root - self.winfo_rootx()
            self._ty = e.y_root - self.winfo_rooty()
        except tk.TclError:
            pass

    # ── Dönen yıldız / kaşe motifi ────────────────────────────────────────────
    def _build_seal_items(self):
        self.seal.create_oval(5, 5, 55, 55, outline=LINE2, width=1, dash=(2, 3))
        self._seal_star = self.seal.create_polygon(
            [30, 10, 36, 24, 50, 30, 36, 36, 30, 50, 24, 36, 10, 30, 24, 24],
            fill=AMBER, outline="")
        self._seal_core = self.seal.create_oval(26, 26, 34, 34, fill=CORAL, outline="")
        self._seal_orbit = self.seal.create_oval(0, 0, 4, 4, fill=INDIGO_L, outline="")
        self._seal_rot = 0.0

    # ── Footer: hayalet maskot + slogan ───────────────────────────────────────
    def _build_footer_items(self):
        f = self.footer
        self._f_hair = f.create_line(0, 0, 4000, 0, fill=LINE, width=1)
        self._ghost = f.create_polygon(
            [0, 0] * 12, fill=PANEL2, outline=INDIGO_L, width=1, smooth=True)
        self._eye_l = f.create_oval(0, 0, 0, 0, fill=BG2, outline="")
        self._eye_r = f.create_oval(0, 0, 0, 0, fill=BG2, outline="")
        self._ghost_star = f.create_polygon([0, 0] * 8, fill=AMBER, outline="")
        self._f_title = f.create_text(
            390, 24, text="gece · sinyal · kanıt", fill=TEXT,
            font=(self.F_DISPLAY, 12, "bold"))
        self._f_sub = f.create_text(
            390, 44, text="night · signal · proof", fill=MUTED,
            font=(self.F_BODY, 9))
        self._f_tag = f.create_text(
            760, 32, text="NS·01 — night signal", fill=MUTED,
            font=(self.F_MONO, 9), anchor="e")

    def _on_footer_resize(self, e):
        w = max(e.width, 1)
        self.footer.coords(self._f_hair, 0, 0, w, 0)
        self.footer.coords(self._f_title, w / 2, 24)
        self.footer.coords(self._f_sub, w / 2, 44)
        self.footer.coords(self._f_tag, w - 16, 32)

    # ── Tek animasyon döngüsü ─────────────────────────────────────────────────
    def _tick(self):
        if not self._alive:
            return
        try:
            t = time.perf_counter() - self._t0
            W, H = self._bw, self._bh

            # ışık imleci — yumuşak takip
            self._gx += (self._tx - self._gx) * 0.12
            self._gy += (self._ty - self._gy) * 0.12
            for gid, r in zip(self._glow_ids, (86, 58, 34, 16)):
                self.bg_canvas.coords(gid, self._gx - r, self._gy - r,
                                      self._gx + r, self._gy + r)
            self.bg_canvas.coords(self._glow_core, self._gx - 3, self._gy - 3,
                                  self._gx + 3, self._gy + 3)

            # yıldız alanı — yavaş sürüklenme + parlama
            pts = []
            for st in self._stars:
                x = (st["nx"] + 0.004 * math.sin(t * 0.10 + st["ph"])) * W
                y = (st["ny"] + 0.003 * math.cos(t * 0.13 + st["ph"])) * H
                s = math.sin(t * st["sp"] + st["ph"])
                r = st["r"] * (0.75 + 0.35 * s)
                if st["kind"] == "signal":
                    col = AMBER if s > 0 else CORAL
                    r *= 1.5
                else:
                    col = INDIGO_L if s > 0.3 else MUTED
                self.bg_canvas.coords(st["id"], x - r, y - r, x + r, y + r)
                self.bg_canvas.itemconfig(st["id"], fill=col)
                pts.append((x, y))

            # signal mesh — yakın yıldızlar arası kanıt çizgileri
            used = 0
            for i in range(len(pts)):
                for j in range(i + 1, len(pts)):
                    if used >= len(self._mesh):
                        break
                    dx, dy = pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]
                    if dx * dx + dy * dy < 140 * 140:
                        lid = self._mesh[used]
                        self.bg_canvas.coords(lid, pts[i][0], pts[i][1],
                                              pts[j][0], pts[j][1])
                        self.bg_canvas.itemconfig(lid, state="normal")
                        used += 1
            for k in range(used, len(self._mesh)):
                self.bg_canvas.itemconfig(self._mesh[k], state="hidden")

            # dönen kaşe
            self._seal_rot += 0.35
            coords = []
            for k in range(8):
                a = math.radians(k * 45 + self._seal_rot)
                r = 20 if k % 2 == 0 else 6.5
                coords += [30 + r * math.sin(a), 30 - r * math.cos(a)]
            self.seal.coords(self._seal_star, *coords)
            oa = math.radians(-self._seal_rot * 0.6)
            ox, oy = 30 + 25 * math.sin(oa), 30 - 25 * math.cos(oa)
            self.seal.coords(self._seal_orbit, ox - 2, oy - 2, ox + 2, oy + 2)

            # hayalet maskot — süzülme + göz kırpma
            gx, gy = 46, 34 + 2.5 * math.sin(t * 1.3)
            body = [
                gx - 13, gy + 12, gx - 13, gy - 2, gx - 9, gy - 11,
                gx, gy - 14, gx + 9, gy - 11, gx + 13, gy - 2, gx + 13, gy + 12,
                gx + 8, gy + 8, gx + 4, gy + 12, gx, gy + 8,
                gx - 4, gy + 12, gx - 8, gy + 8,
            ]
            self.footer.coords(self._ghost, *body)
            blink = 0.5 if (t % 3.6) < 0.15 else 2.2
            self.footer.coords(self._eye_l, gx - 6.5, gy - 4 - blink,
                               gx - 2.5, gy - 4 + blink)
            self.footer.coords(self._eye_r, gx + 2.5, gy - 4 - blink,
                               gx + 6.5, gy - 4 + blink)
            sx, sy = gx + 24 + 3 * math.sin(t * 0.9), gy - 16 + 2 * math.cos(t * 0.9)
            sc = []
            for k in range(8):
                a = math.radians(k * 45 + t * 40)
                r = 5 if k % 2 == 0 else 1.8
                sc += [sx + r * math.sin(a), sy - r * math.cos(a)]
            self.footer.coords(self._ghost_star, *sc)

            self._after_id = self.after(33, self._tick)
        except tk.TclError:
            self._alive = False

    def _on_close(self):
        self._alive = False
        try:
            if self._after_id:
                self.after_cancel(self._after_id)
        except Exception:
            pass
        self.destroy()

    # ── Komut kutusu: Night Signal renklendirme ───────────────────────────────
    def _set_cmd(self, text):
        self._current_cmd = text
        self.cmd_text.configure(state="normal")
        self.cmd_text.delete("1.0", "end")
        pat = re.compile(r'(\$env:[A-Za-z_]+)|("[^"]*")|(^\s*#.*$)')
        lines = text.split("\n")
        for li, line in enumerate(lines):
            tail = "\n" if li < len(lines) - 1 else ""
            pos = 0
            for m in pat.finditer(line):
                if m.start() > pos:
                    self.cmd_text.insert("end", line[pos:m.start()])
                tag = "k" if m.group(1) else ("s" if m.group(2) else "c")
                self.cmd_text.insert("end", m.group(0), tag)
                pos = m.end()
            self.cmd_text.insert("end", line[pos:] + tail)
        self.cmd_text.configure(state="disabled")

    def _copy_cmd(self):
        if not self._current_cmd:
            return
        self.clipboard_clear()
        self.clipboard_append(self._current_cmd)
        self._toast("✦ Komut kopyalandı · command copied", AMBER)

    # ── LiteLLM PS (mantık aynı) ──────────────────────────────────────────────
    def _launch_litellm_ps(self):
        model = self.selected_model or "qwen3.5:9b"
        if not os.path.exists(LITELLM_CONFIG):
            self._toast(f"✕ Config bulunamadı · not found: {LITELLM_CONFIG}", CORAL)
            return
        ps_cmd = (
            f'litellm --model ollama/{model} '
            f'--port {LITELLM_PORT} '
            f'--config "{LITELLM_CONFIG}"'
        )
        display_cmd = (
            f'litellm --model ollama/{model} `\n'
            f'  --port {LITELLM_PORT} `\n'
            f'  --config "{LITELLM_CONFIG}"'
        )
        self._set_cmd(display_cmd)
        subprocess.Popen(
            ['powershell', '-NoExit', '-Command', ps_cmd],
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        self._toast(f"✦ LiteLLM başlatıldı · started → {model} (port {LITELLM_PORT})", AMBER)

    # ── Model yükleme (mantık aynı) ───────────────────────────────────────────
    def _load_models(self):
        for w in self.model_frame.winfo_children():
            w.destroy()
        self.selected_model = None
        self.model_rows = []
        self._running_models = []
        self._update_stop_state()
        self._set_actions_enabled(False)
        self.status_label.configure(text="● bağlanıyor · connecting", text_color=MUTED)
        self._list_state("✦", AMBER,
                         "Ollama'ya bağlanılıyor…\nconnecting to Ollama…")
        threading.Thread(target=self._fetch_models, daemon=True).start()

    def _fetch_models(self):
        try:
            req = urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=5)
            data = json.loads(req.read())
        except Exception:
            if self._alive:
                self.after(0, self._show_error)
            return
        # /api/tags = kurulu modeller, /api/ps = bellekte yüklü (çalışan) modeller
        running = []
        try:
            rreq = urllib.request.urlopen(f"{OLLAMA_URL}/api/ps", timeout=5)
            running = json.loads(rreq.read()).get("models", [])
        except Exception:
            pass
        if self._alive:
            self.after(0, lambda: self._render_models(data.get("models", []), running))

    def _list_state(self, glyph, color, msg):
        box = ctk.CTkFrame(self.model_frame, fg_color="transparent")
        box.pack(expand=True, pady=28)
        ctk.CTkLabel(box, text=glyph,
                     font=ctk.CTkFont(family=self.F_GLYPH, size=28),
                     text_color=color).pack()
        ctk.CTkLabel(box, text=msg,
                     font=ctk.CTkFont(family=self.F_BODY, size=12),
                     text_color=MUTED if color != CORAL else CORAL,
                     justify="center").pack(pady=(8, 0))

    def _render_models(self, models, running=None):
        for w in self.model_frame.winfo_children():
            w.destroy()
        self.model_rows = []
        self._running_models = running or []
        self._update_stop_state()
        if not models:
            self.status_label.configure(text="● bağlandı · 0 model", text_color=AMBER)
            self._list_state("◇", AMBER,
                             "Hiç model yok · no models installed\n"
                             "ollama pull <model-adı> ile indirin.")
            return
        if self._running_models:
            names = ", ".join(m.get("name", "?") for m in self._running_models)
            self.status_label.configure(
                text=f"● çalışıyor · {names}", text_color=AMBER)
        else:
            self.status_label.configure(
                text=f"● hazır · {len(models)} model kurulu", text_color=INDIGO_L)
        for idx, m in enumerate(models):
            name = m.get("name", "")
            size_bytes = m.get("size", 0)
            size_str = (f"{size_bytes/1e9:.1f} GB" if size_bytes >= 1e9
                        else f"{size_bytes/1e6:.0f} MB")
            param = m.get("details", {}).get("parameter_size", "")
            quant = m.get("details", {}).get("quantization_level", "")
            meta = "  ".join(filter(None, [size_str, param, quant]))
            self._make_row(idx, name, meta)

    def _make_row(self, idx, name, meta):
        row = ctk.CTkFrame(self.model_frame, fg_color=PANEL, corner_radius=10,
                           border_width=1, border_color=LINE_P, cursor="hand2")
        row.pack(fill="x", padx=8, pady=4)
        num = ctk.CTkLabel(row, text=f"{idx+1:02d}", width=28,
                           font=ctk.CTkFont(family=self.F_MONO, size=11, weight="bold"),
                           text_color=CORAL, cursor="hand2")
        num.pack(side="left", padx=(12, 2), pady=11)
        glyph = ctk.CTkLabel(row, text=self._icon(name), width=22,
                             font=ctk.CTkFont(family=self.F_GLYPH, size=13),
                             text_color=AMBER, cursor="hand2")
        glyph.pack(side="left", padx=(0, 6))
        name_lbl = ctk.CTkLabel(row, text=name, anchor="w", wraplength=280,
                                font=ctk.CTkFont(family=self.F_BODY, size=13, weight="bold"),
                                text_color=TEXT, cursor="hand2")
        name_lbl.pack(side="left", padx=(0, 8))
        dot = ctk.CTkLabel(row, text="○", width=18,
                           font=ctk.CTkFont(family=self.F_GLYPH, size=12),
                           text_color=MUTED, cursor="hand2")
        dot.pack(side="right", padx=(4, 12))
        meta_lbl = ctk.CTkLabel(row, text=meta,
                                font=ctk.CTkFont(family=self.F_MONO, size=10),
                                text_color=MUTED, cursor="hand2")
        meta_lbl.pack(side="right", padx=4)

        rec = {"name": name, "frame": row, "dot": dot}
        self.model_rows.append(rec)
        for w in (row, num, glyph, name_lbl, dot, meta_lbl):
            w.bind("<Button-1>", lambda e, n=name: self._select(n))
            w.bind("<Enter>", lambda e, r=rec: self._row_enter(r))
            w.bind("<Leave>", lambda e, r=rec: self._row_leave(r))

    def _row_enter(self, rec):
        if self.selected_model != rec["name"]:
            rec["frame"].configure(fg_color=PANEL_H, border_color=INDIGO_L)

    def _row_leave(self, rec):
        self.after(15, lambda: self._row_check_leave(rec))

    def _row_check_leave(self, rec):
        if not self._alive:
            return
        try:
            f = rec["frame"]
            px, py = f.winfo_pointerxy()
            fx, fy = f.winfo_rootx(), f.winfo_rooty()
            inside = fx <= px < fx + f.winfo_width() and fy <= py < fy + f.winfo_height()
            if not inside and self.selected_model != rec["name"]:
                f.configure(fg_color=PANEL, border_color=LINE_P)
        except tk.TclError:
            pass

    def _show_error(self):
        for w in self.model_frame.winfo_children():
            w.destroy()
        self._running_models = []
        self._update_stop_state()
        self.status_label.configure(text="● bağlanamadı · offline", text_color=CORAL)
        self._list_state("✕", CORAL,
                         "Ollama çalışmıyor · Ollama is offline\n\n"
                         "PowerShell'de çalıştır · run:\n  ollama serve")

    # ── Model durdurma · stop / force stop ───────────────────────────────────
    def _run_quiet(self, args, timeout=25):
        """Arka planda sessiz komut çalıştırır (konsol açmaz)."""
        try:
            return subprocess.run(
                args, capture_output=True, text=True, timeout=timeout,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception:
            return None

    def _update_stop_state(self):
        has_running = bool(self._running_models)
        self.stop_btn.configure(
            state="normal" if has_running else "disabled",
            text_color=CORAL if has_running else MUTED,
            border_color=CORAL if has_running else LINE2_P,
        )

    def _stop_running_model(self):
        running = [m.get("name", "") for m in self._running_models if m.get("name")]
        if not running:
            self._toast("◇ Bellekte çalışan model yok · nothing loaded", MUTED)
            return
        # Seçili model bellekteyse sadece onu, değilse tüm yüklü modelleri durdur
        targets = [self.selected_model] if self.selected_model in running else running
        self.stop_btn.configure(state="disabled", text_color=MUTED, border_color=LINE2_P)
        threading.Thread(target=self._stop_worker, args=(targets,), daemon=True).start()

    def _stop_worker(self, targets):
        stopped, failed = [], []
        for name in targets:
            res = self._run_quiet(["ollama", "stop", name])
            (stopped if res is not None and res.returncode == 0 else failed).append(name)
        if not self._alive:
            return

        def done():
            if stopped:
                self._toast(f"■ Durduruldu · stopped → {', '.join(stopped)}", AMBER)
            if failed:
                self._toast(f"✕ Durdurulamadı · failed → {', '.join(failed)}", CORAL)
            self.after(350, self._load_models)
        self.after(0, done)

    def _confirm_force_stop(self):
        if self._confirming:
            return
        self._confirming = True
        dlg = ctk.CTkToplevel(self)
        dlg.title("Ollama'yı kapat · force stop")
        dlg.configure(fg_color=BG)
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        body = ctk.CTkFrame(dlg, fg_color=PANEL, corner_radius=14,
                            border_width=1, border_color=LINE_P)
        body.pack(fill="both", expand=True, padx=14, pady=14)

        head = ctk.CTkFrame(body, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(14, 4))
        ctk.CTkLabel(head, text="⏻",
                     font=ctk.CTkFont(family=self.F_GLYPH, size=22),
                     text_color=CORAL).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(head, text="Ollama'yı kapat?",
                     font=ctk.CTkFont(family=self.F_DISPLAY, size=16, weight="bold"),
                     text_color=TEXT).pack(side="left")

        ctk.CTkLabel(
            body,
            text=("Çalışan tüm modeller bellekten düşer ve ollama servisi durdurulur.\n"
                  "Model dosyaları silinmez · model files are not deleted."),
            font=ctk.CTkFont(family=self.F_BODY, size=11),
            text_color=MUTED, justify="left", anchor="w",
        ).pack(fill="x", padx=16, pady=(2, 12))

        btns = ctk.CTkFrame(body, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(
            btns, text="Vazgeç · Cancel", height=34, corner_radius=9,
            font=ctk.CTkFont(family=self.F_BODY, size=12),
            fg_color=PANEL2, hover_color=PANEL_H, text_color=TEXT,
            border_width=1, border_color=LINE2_P,
            command=lambda: self._close_confirm(dlg),
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            btns, text="⏻ Force Stop", height=34, corner_radius=9,
            font=ctk.CTkFont(family=self.F_BODY, size=12, weight="bold"),
            fg_color=CORAL, hover_color=CORAL_D, text_color=BG2,
            command=lambda: (self._close_confirm(dlg), self._force_stop_ollama()),
        ).pack(side="right", fill="x", expand=True)

        dlg.update_idletasks()
        w, h = 430, 206
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + (self.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
        dlg.protocol("WM_DELETE_WINDOW", lambda: self._close_confirm(dlg))

    def _close_confirm(self, dlg):
        self._confirming = False
        try:
            dlg.grab_release()
            dlg.destroy()
        except Exception:
            pass

    def _force_stop_ollama(self):
        running = [m.get("name", "") for m in self._running_models if m.get("name")]
        threading.Thread(target=self._force_worker, args=(running,), daemon=True).start()

    def _force_worker(self, running):
        # Önce modelleri düzgün boşalt, sonra servisi kapat
        for name in running:
            self._run_quiet(["ollama", "stop", name], timeout=15)
        stopped = []
        for image in ("ollama.exe", "ollama app.exe"):
            res = self._run_quiet(["taskkill", "/IM", image, "/F"])
            if res is not None and res.returncode == 0:
                stopped.append(image.replace(".exe", ""))
        if not self._alive:
            return

        def done():
            if stopped:
                self._toast(f"⏻ Kapatıldı · stopped → {', '.join(stopped)}", AMBER)
            else:
                self._toast("◇ Çalışan Ollama process'i yok · nothing to stop", MUTED)
            self.after(400, self._load_models)
        self.after(0, done)

    # ── Model seçimi (mantık aynı) ────────────────────────────────────────────
    def _select(self, name):
        self.selected_model = name
        for rec in self.model_rows:
            if rec["name"] == name:
                rec["frame"].configure(fg_color=PANEL2, border_color=AMBER)
                rec["dot"].configure(text="●", text_color=AMBER)
            else:
                rec["frame"].configure(fg_color=PANEL, border_color=LINE_P)
                rec["dot"].configure(text="○", text_color=MUTED)
        cmd = (
            '$env:ANTHROPIC_AUTH_TOKEN="ollama"\n'
            '$env:ANTHROPIC_BASE_URL="http://localhost:11434"\n'
            '$env:ANTHROPIC_API_KEY=""\n'
            f'& "{CLAUDE_CMD}"'
        )
        self._set_cmd(cmd)
        self._set_actions_enabled(True)

    def _set_actions_enabled(self, enabled):
        if enabled:
            self.launch_btn.configure(state="normal", fg_color=CORAL,
                                      hover_color=CORAL_D, text_color=BG2)
            self.bat_btn.configure(state="normal", fg_color=PANEL,
                                   hover_color=PANEL_H, text_color=TEXT)
        else:
            self.launch_btn.configure(state="disabled", fg_color=PANEL2)
            self.bat_btn.configure(state="disabled", fg_color=PANEL)

    # ── Launch / Bat (mantık aynı) ────────────────────────────────────────────
    def _launch(self):
        if not self.selected_model:
            return
        try:
            cmd_path = CLAUDE_CMD if os.path.exists(CLAUDE_CMD) else _find_claude_cmd()
            ps_cmd = (
                '$env:ANTHROPIC_AUTH_TOKEN="ollama"; '
                '$env:ANTHROPIC_BASE_URL="http://localhost:11434"; '
                '$env:ANTHROPIC_API_KEY=""; '
                f'& "{cmd_path}" --model {self.selected_model}'
            )
            known = self._console_hwnds()
            subprocess.Popen(
                ['powershell', '-NoExit', '-Command', ps_cmd],
                creationflags=subprocess.CREATE_NEW_CONSOLE
            )
            # yeni konsol penceresi bazen arkada açılır — öne getir
            self.after(700, lambda: self._focus_new_console(known))
            self._toast(f"✦ Claude Code başlatıldı · launched → {self.selected_model}", AMBER)
        except Exception as e:
            self._toast(f"✕ Hata · error: {e}", CORAL)

    # ── Yeni konsol penceresini öne getir ────────────────────────────────────
    @staticmethod
    def _console_hwnds(title_filter=None):
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        found = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _cb(hwnd, _):
            try:
                if not u.IsWindowVisible(hwnd):
                    return True
                cls = ctypes.create_unicode_buffer(128)
                u.GetClassNameW(hwnd, cls, 128)
                if cls.value not in ("ConsoleWindowClass",
                                     "CASCADIA_HOSTING_WINDOW_CLASS"):
                    return True
                if title_filter:
                    txt = ctypes.create_unicode_buffer(256)
                    u.GetWindowTextW(hwnd, txt, 256)
                    if title_filter not in txt.value.lower():
                        return True
                found.append(int(hwnd))
            except Exception:
                pass
            return True

        u.EnumWindows(proto(_cb), 0)
        return found

    def _focus_new_console(self, known, tries=8):
        if not self._alive:
            return
        try:
            import ctypes
            u = ctypes.windll.user32
            new = [h for h in self._console_hwnds() if h not in known]
            if not new:
                # aynı Windows Terminal penceresinde yeni sekme açıldıysa
                new = self._console_hwnds("claude")
            if new:
                hwnd = new[-1]
                u.ShowWindow(hwnd, 9)          # SW_RESTORE
                u.BringWindowToTop(hwnd)
                u.SetForegroundWindow(hwnd)
                return
        except Exception:
            pass
        if tries > 0:
            self.after(350, lambda: self._focus_new_console(known, tries - 1))

    def _save_bat(self):
        if not self.selected_model:
            return
        safe = self.selected_model.replace(":", "_").replace("/", "_")
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        path = os.path.join(desktop, f"launch_{safe}.bat")
        content = (
            "@echo off\n"
            "set ANTHROPIC_AUTH_TOKEN=ollama\n"
            "set ANTHROPIC_BASE_URL=http://localhost:11434\n"
            "set ANTHROPIC_API_KEY=\n"
            f'call "{CLAUDE_CMD}"\n'
            "pause\n"
        )
        try:
            with open(path, "w") as f:
                f.write(content)
            self._toast(f"✦ Masaüstüne kaydedildi · saved: launch_{safe}.bat", AMBER)
        except Exception as e:
            self._toast(f"✕ Kaydetme hatası · save error: {e}", CORAL)

    # ── Yardımcılar ───────────────────────────────────────────────────────────
    def _toast(self, msg, color=AMBER):
        self._toast_id += 1
        tid = self._toast_id
        self.toast_label.configure(text=msg, text_color=color)
        self.after(4000, lambda: self._clear_toast(tid))

    def _clear_toast(self, tid):
        if self._alive and tid == self._toast_id:
            self.toast_label.configure(text="")

    def _icon(self, name):
        n = name.lower()
        if "coder" in n or "code" in n:     return "◈"
        if "qwen" in n:                     return "✦"
        if "llama" in n:                    return "▲"
        if "mistral" in n or "mixtral" in n: return "≈"
        if "gemma" in n:                    return "◆"
        if "deepseek" in n:                 return "✧"
        if "phi" in n:                      return "∅"
        return "●"


if __name__ == "__main__":
    app = LauncherApp()
    app.mainloop()