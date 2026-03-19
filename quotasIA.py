import json
import re
import time
import webbrowser
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from providers import (
    clear_saved_copilot_token,
    fetch_copilot_quota,
    fetch_openrouter_quota,
    load_saved_copilot_token,
    poll_copilot_device_flow_once,
    save_copilot_token,
    start_copilot_device_flow,
)


IA_EXTENSIONS = {
    "github.copilot": "GitHub Copilot",
    "github.copilot-chat": "GitHub Copilot Chat",
    "codeium.codeium": "Codeium",
    "tabnine.tabnine-vscode": "TabNine",
}

DEFAULT_TIMEOUT_SECONDS = 15


def detect_extensions(extensions_path: Path):
    """Retourne une liste d'informations sur les extensions IA détectées."""
    scan_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    results = []

    if not extensions_path.exists():
        return {
            "scan_time": scan_time,
            "extensions_path": str(extensions_path),
            "exists": False,
            "results": [],
        }

    directories = [p for p in extensions_path.iterdir() if p.is_dir()]

    for ext_id, ext_name in IA_EXTENSIONS.items():
        # Les dossiers incluent une version: ex github.copilot-1.388.0
        pattern = re.compile(rf"^{re.escape(ext_id)}-(.+)$")
        matches = []

        for directory in directories:
            match = pattern.match(directory.name.lower())
            if match:
                matches.append((directory, match.group(1)))

        if matches:
            matches.sort(key=lambda item: item[0].name.lower())
            latest_dir, version = matches[-1]
            results.append(
                {
                    "id": ext_id,
                    "name": ext_name,
                    "installed": True,
                    "version": version,
                    "folder": latest_dir.name,
                    "path": str(latest_dir),
                }
            )
        else:
            results.append(
                {
                    "id": ext_id,
                    "name": ext_name,
                    "installed": False,
                    "version": "-",
                    "folder": "-",
                    "path": "-",
                }
            )

    return {
        "scan_time": scan_time,
        "extensions_path": str(extensions_path),
        "exists": True,
        "results": results,
    }


class QuotaViewerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Analyseur Extensions IA VS Code")
        self.root.geometry("1120x700")

        self.extensions_path = Path.home() / ".vscode" / "extensions"
        self.scan_data = None
        self.cloud_data = None
        self.copilot_auth_state = None
        self.copilot_poll_job = None
        self.previous_provider_percent = {}
        self.provider_summary_widgets = {}

        self._setup_styles()
        self._build_ui()
        self._restore_copilot_token_if_available()
        self.scan_extensions()

    def _setup_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Title.TLabel", font=("Segoe UI", 13, "bold"))
        style.configure("Subtle.TLabel", foreground="#4b5563")
        style.configure("CardTitle.TLabel", font=("Segoe UI", 10, "bold"))
        style.configure("MetricValue.TLabel", font=("Segoe UI", 15, "bold"), foreground="#0f172a")
        style.configure("MetricMeta.TLabel", foreground="#475569")
        style.configure("Cloud.Horizontal.TProgressbar", thickness=14)
        style.configure("CloudLow.Horizontal.TProgressbar", thickness=14, background="#22c55e")
        style.configure("CloudMid.Horizontal.TProgressbar", thickness=14, background="#f59e0b")
        style.configure("CloudHigh.Horizontal.TProgressbar", thickness=14, background="#ef4444")
        style.configure("Treeview", rowheight=24)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)

        title = ttk.Label(
            main,
            text="Tableau de bord IA: installation locale + quotas cloud",
            style="Title.TLabel",
        )
        title.pack(anchor="w")

        subtitle = ttk.Label(
            main,
            text=(
                "Local: extensions installees dans VS Code. "
                "Cloud: quotas recuperees via API quand disponibles."
            ),
            style="Subtle.TLabel",
        )
        subtitle.pack(anchor="w", pady=(2, 10))

        notebook = ttk.Notebook(main)
        notebook.pack(fill="both", expand=True)

        self.local_tab = ttk.Frame(notebook)
        self.cloud_tab = ttk.Frame(notebook)
        notebook.add(self.local_tab, text="Installation locale")
        notebook.add(self.cloud_tab, text="Quotas cloud")

        self._build_local_tab()
        self._build_cloud_tab()

    def _build_local_tab(self):
        main = self.local_tab

        info_frame = ttk.Frame(main)
        info_frame.pack(fill="x", pady=(0, 8))

        self.path_var = tk.StringVar(value="Chemin extensions: -")
        self.time_var = tk.StringVar(value="Dernier scan: -")

        ttk.Label(info_frame, textvariable=self.path_var).pack(anchor="w")
        ttk.Label(info_frame, textvariable=self.time_var).pack(anchor="w")

        columns = ("extension", "statut", "version", "dossier", "chemin")
        self.tree = ttk.Treeview(main, columns=columns, show="headings", height=14)

        self.tree.heading("extension", text="Extension")
        self.tree.heading("statut", text="Statut")
        self.tree.heading("version", text="Version")
        self.tree.heading("dossier", text="Dossier")
        self.tree.heading("chemin", text="Chemin")

        self.tree.column("extension", width=180, anchor="w")
        self.tree.column("statut", width=100, anchor="center")
        self.tree.column("version", width=120, anchor="center")
        self.tree.column("dossier", width=240, anchor="w")
        self.tree.column("chemin", width=320, anchor="w")

        scrollbar_y = ttk.Scrollbar(main, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar_y.set)

        table_frame = ttk.Frame(main)
        table_frame.pack(fill="both", expand=True)
        self.tree.pack(in_=table_frame, side="left", fill="both", expand=True)
        scrollbar_y.pack(in_=table_frame, side="right", fill="y")

        button_frame = ttk.Frame(main)
        button_frame.pack(fill="x", pady=(10, 0))

        ttk.Button(button_frame, text="Scanner", command=self.scan_extensions).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(button_frame, text="Exporter JSON", command=self.export_json).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(button_frame, text="Fermer", command=self.root.destroy).pack(side="right")

    def _build_cloud_tab(self):
        main = self.cloud_tab

        creds = ttk.LabelFrame(main, text="Identifiants (optionnel)", padding=10)
        creds.pack(fill="x", pady=(0, 8))

        ttk.Label(creds, text="OpenRouter API Key:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.openrouter_key_var = tk.StringVar()
        ttk.Entry(creds, textvariable=self.openrouter_key_var, show="*", width=60).grid(
            row=0, column=1, sticky="we", padx=(0, 8)
        )
        ttk.Label(
            creds,
            text="Format attendu: sk-or-v1-... (ce n'est pas un lien URL)",
            style="Subtle.TLabel",
        ).grid(row=0, column=2, sticky="w")

        ttk.Label(creds, text="GitHub token (Copilot prototype):").grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=(8, 0)
        )
        self.github_token_var = tk.StringVar()
        ttk.Entry(creds, textvariable=self.github_token_var, show="*", width=60).grid(
            row=1, column=1, sticky="we", padx=(0, 8), pady=(8, 0)
        )

        oauth_buttons = ttk.Frame(creds)
        oauth_buttons.grid(row=2, column=1, sticky="w", pady=(8, 0))
        self.copilot_login_btn = ttk.Button(
            oauth_buttons,
            text="Se connecter Copilot",
            command=self.start_copilot_oauth,
        )
        self.copilot_login_btn.pack(side="left", padx=(0, 8))
        self.copilot_logout_btn = ttk.Button(
            oauth_buttons,
            text="Deconnecter Copilot",
            command=self.logout_copilot_oauth,
        )
        self.copilot_logout_btn.pack(side="left", padx=(0, 8))

        self.copilot_status_var = tk.StringVar(value="Copilot OAuth: non connecte")
        ttk.Label(creds, textvariable=self.copilot_status_var).grid(
            row=3, column=1, sticky="w", pady=(8, 0)
        )

        creds.columnconfigure(1, weight=1)

        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=(0, 8))
        self.sync_btn = ttk.Button(actions, text="Synchroniser quotas", command=self.sync_cloud_quotas)
        self.sync_btn.pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Exporter JSON cloud", command=self.export_cloud_json).pack(
            side="left", padx=(0, 8)
        )

        info = ttk.Frame(main)
        info.pack(fill="x", pady=(0, 8))
        self.cloud_time_var = tk.StringVar(value="Derniere sync cloud: -")
        ttk.Label(info, textvariable=self.cloud_time_var).pack(anchor="w")

        summary = ttk.LabelFrame(main, text="Resume Consommation Cloud", padding=10)
        summary.pack(fill="x", pady=(0, 8))

        cards = ttk.Frame(summary)
        cards.pack(fill="x")
        cards.columnconfigure(0, weight=1)
        cards.columnconfigure(1, weight=1)

        self._build_provider_summary_card(cards, 0, "OpenRouter", "openrouter")
        self._build_provider_summary_card(cards, 1, "GitHub Copilot", "copilot")

        columns = (
            "provider",
            "source",
            "status",
            "plan",
            "used",
            "limit",
            "remaining",
            "used_percent",
            "reset_at",
            "error",
        )
        self.cloud_tree = ttk.Treeview(main, columns=columns, show="headings", height=14)

        self.cloud_tree.heading("provider", text="Provider")
        self.cloud_tree.heading("source", text="Source")
        self.cloud_tree.heading("status", text="Statut")
        self.cloud_tree.heading("plan", text="Plan")
        self.cloud_tree.heading("used", text="Utilise")
        self.cloud_tree.heading("limit", text="Limite")
        self.cloud_tree.heading("remaining", text="Restant")
        self.cloud_tree.heading("used_percent", text="Utilisation %")
        self.cloud_tree.heading("reset_at", text="Reset")
        self.cloud_tree.heading("error", text="Erreur")

        # Tableau compact, priorite aux champs de consommation.
        self.cloud_tree.column("provider", width=130, anchor="w", stretch=False)
        self.cloud_tree.column("source", width=65, anchor="center", stretch=False)
        self.cloud_tree.column("status", width=125, anchor="w", stretch=False)
        self.cloud_tree.column("plan", width=165, anchor="w", stretch=False)
        self.cloud_tree.column("used", width=82, anchor="e", stretch=False)
        self.cloud_tree.column("limit", width=82, anchor="e", stretch=False)
        self.cloud_tree.column("remaining", width=85, anchor="e", stretch=False)
        self.cloud_tree.column("used_percent", width=95, anchor="e", stretch=False)
        self.cloud_tree.column("reset_at", width=115, anchor="w", stretch=False)
        self.cloud_tree.column("error", width=220, anchor="w", stretch=True)

        self.cloud_tree.tag_configure("usage_low", background="#ecfdf5")
        self.cloud_tree.tag_configure("usage_mid", background="#fffbeb")
        self.cloud_tree.tag_configure("usage_high", background="#fef2f2")
        self.cloud_tree.tag_configure("usage_unknown", background="#f8fafc")

        scrollbar_y = ttk.Scrollbar(main, orient="vertical", command=self.cloud_tree.yview)
        self.cloud_tree.configure(yscrollcommand=scrollbar_y.set)

        table_frame = ttk.Frame(main)
        table_frame.pack(fill="both", expand=True)
        self.cloud_tree.pack(in_=table_frame, side="left", fill="both", expand=True)
        scrollbar_y.pack(in_=table_frame, side="right", fill="y")

        log_frame = ttk.LabelFrame(main, text="Journal de debug cloud", padding=8)
        log_frame.pack(fill="both", expand=False, pady=(8, 0))
        self.cloud_log = tk.Text(log_frame, height=8, wrap="word")
        self.cloud_log.pack(side="left", fill="both", expand=True)
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.cloud_log.yview)
        log_scroll.pack(side="right", fill="y")
        self.cloud_log.configure(yscrollcommand=log_scroll.set)
        self.cloud_log.insert("end", "Pret pour synchronisation cloud.\n")
        self.cloud_log.configure(state="disabled")

    def _build_provider_summary_card(self, parent, column, label, provider_key):
        card = ttk.Frame(parent, padding=(10, 8))
        card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 6, 0))

        title = ttk.Label(card, text=label, style="CardTitle.TLabel")
        title.grid(row=0, column=0, sticky="w")

        percent_var = tk.StringVar(value="-- %")
        ttk.Label(card, textvariable=percent_var, style="MetricValue.TLabel").grid(
            row=0, column=1, sticky="e"
        )

        progress = ttk.Progressbar(card, style="Cloud.Horizontal.TProgressbar", maximum=100, value=0)
        progress.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 4))

        details_var = tk.StringVar(value="Utilisation indisponible")
        ttk.Label(card, textvariable=details_var, style="MetricMeta.TLabel").grid(
            row=2, column=0, sticky="w"
        )

        delta_var = tk.StringVar(value="Evolution: --")
        ttk.Label(card, textvariable=delta_var, style="MetricMeta.TLabel").grid(
            row=2, column=1, sticky="e"
        )

        card.columnconfigure(0, weight=1)
        self.provider_summary_widgets[provider_key] = {
            "percent": percent_var,
            "details": details_var,
            "delta": delta_var,
            "progress": progress,
        }

    def scan_extensions(self):
        self.scan_data = detect_extensions(self.extensions_path)
        self.path_var.set(f"Chemin extensions: {self.scan_data['extensions_path']}")
        self.time_var.set(f"Dernier scan: {self.scan_data['scan_time']}")

        for item_id in self.tree.get_children():
            self.tree.delete(item_id)

        if not self.scan_data["exists"]:
            messagebox.showwarning(
                "Dossier introuvable",
                "Le dossier des extensions VS Code est introuvable sur cette machine.",
            )
            return

        for item in self.scan_data["results"]:
            status = "Installee" if item["installed"] else "Non installee"
            self.tree.insert(
                "",
                "end",
                values=(
                    item["name"],
                    status,
                    item["version"],
                    item["folder"],
                    item["path"],
                ),
            )

    def sync_cloud_quotas(self):
        self._append_cloud_log("Debut de synchronisation cloud.")
        self._append_cloud_log("Appel adaptateur OpenRouter...")
        openrouter = fetch_openrouter_quota(self.openrouter_key_var.get())
        self._append_cloud_log(
            f"OpenRouter -> statut: {openrouter.get('status')}"
            + (f" | erreur: {openrouter.get('error')}" if openrouter.get("error") else "")
        )

        self._append_cloud_log("Appel adaptateur Copilot (OAuth/API)...")
        copilot = fetch_copilot_quota(self.github_token_var.get())
        self._append_cloud_log(
            f"Copilot -> statut: {copilot.get('status')}"
            + (f" | erreur: {copilot.get('error')}" if copilot.get("error") else "")
        )

        rows = [openrouter, copilot]
        sync_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.cloud_data = {
            "sync_time": sync_time,
            "results": rows,
        }
        self.cloud_time_var.set(f"Derniere sync cloud: {sync_time}")

        for item_id in self.cloud_tree.get_children():
            self.cloud_tree.delete(item_id)

        for row in rows:
            tag = self._cloud_row_tag(row)
            self.cloud_tree.insert(
                "",
                "end",
                tags=(tag,),
                values=(
                    row.get("provider", "-"),
                    row.get("source", "-"),
                    row.get("status", "-"),
                    row.get("plan", "-"),
                    self._format_number(row.get("used")),
                    self._format_number(row.get("limit")),
                    self._format_number(row.get("remaining")),
                    self._format_percent(row.get("used_percent")),
                    row.get("reset_at") or "-",
                    row.get("error") or "",
                ),
            )

        self._update_provider_summaries(rows)

        self._append_cloud_log(f"Synchronisation terminee a {sync_time}.")

    def _update_provider_summaries(self, rows):
        mapping = {
            "OpenRouter": "openrouter",
            "GitHub Copilot": "copilot",
        }

        found = set()
        for row in rows:
            provider_name = row.get("provider")
            key = mapping.get(provider_name)
            if not key or key not in self.provider_summary_widgets:
                continue
            found.add(key)
            self._set_provider_summary(key, row)

        for key in self.provider_summary_widgets:
            if key not in found:
                self._set_provider_summary(
                    key,
                    {
                        "used_percent": None,
                        "used": None,
                        "remaining": None,
                        "status": "Indisponible",
                    },
                )

    def _set_provider_summary(self, key, row):
        widgets = self.provider_summary_widgets[key]
        used_percent = row.get("used_percent")
        used = row.get("used")
        remaining = row.get("remaining")
        status = row.get("status") or "-"

        if used_percent is None:
            widgets["progress"].configure(value=0, style="Cloud.Horizontal.TProgressbar")
            widgets["percent"].set("-- %")
            widgets["details"].set(f"Statut: {status}")
            widgets["delta"].set("Evolution: --")
            self.previous_provider_percent[key] = None
            return

        percent_value = max(0.0, min(100.0, float(used_percent)))
        widgets["progress"].configure(value=percent_value, style=self._progress_style_for_percent(percent_value))
        widgets["percent"].set(f"{percent_value:.1f}%")
        widgets["details"].set(
            f"Utilise: {self._format_number(used)} | Restant: {self._format_number(remaining)}"
        )

        prev = self.previous_provider_percent.get(key)
        if prev is None:
            delta_text = "Evolution: premier point"
        else:
            delta = percent_value - prev
            if abs(delta) < 0.05:
                delta_text = "Evolution: stable"
            elif delta > 0:
                delta_text = f"Evolution: +{delta:.1f} pts"
            else:
                delta_text = f"Evolution: {delta:.1f} pts"

        widgets["delta"].set(delta_text)
        self.previous_provider_percent[key] = percent_value

    @staticmethod
    def _progress_style_for_percent(percent_value):
        if percent_value >= 80:
            return "CloudHigh.Horizontal.TProgressbar"
        if percent_value >= 50:
            return "CloudMid.Horizontal.TProgressbar"
        return "CloudLow.Horizontal.TProgressbar"

    @staticmethod
    def _cloud_row_tag(row):
        status = (row.get("status") or "").lower()
        if "erreur" in status or "configuration" in status:
            return "usage_unknown"

        used_percent = row.get("used_percent")
        if used_percent is None:
            return "usage_unknown"

        try:
            value = float(used_percent)
        except (TypeError, ValueError):
            return "usage_unknown"

        if value >= 80:
            return "usage_high"
        if value >= 50:
            return "usage_mid"
        return "usage_low"

    def start_copilot_oauth(self):
        if self.copilot_auth_state is not None or self.copilot_poll_job is not None:
            self._append_cloud_log("Un login Copilot est deja en cours.")
            return

        self.copilot_login_btn.configure(state="disabled")

        try:
            flow = start_copilot_device_flow()
        except Exception as exc:
            self._append_cloud_log(f"Echec demarrage OAuth Copilot: {exc}")
            messagebox.showerror("Copilot OAuth", f"Impossible de demarrer le login: {exc}")
            self.copilot_login_btn.configure(state="normal")
            return

        device_code = flow.get("device_code", "")
        user_code = flow.get("user_code", "")
        verification_uri = flow.get("verification_uri", "https://github.com/login/device")
        interval = max(3, int(flow.get("interval", 5)))
        expires_in = max(60, int(flow.get("expires_in", 900)))

        if not device_code or not user_code:
            self._append_cloud_log("Reponse OAuth invalide: device_code/user_code manquant.")
            messagebox.showerror("Copilot OAuth", "Reponse OAuth invalide.")
            self.copilot_login_btn.configure(state="normal")
            return

        self.copilot_auth_state = {
            "device_code": device_code,
            "interval_ms": interval * 1000,
            "expires_at": time.time() + expires_in,
            "verification_uri": verification_uri,
            "user_code": user_code,
        }

        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(user_code)
        except Exception:
            pass

        self._append_cloud_log(f"Copilot OAuth demarre. Code: {user_code}")
        self._append_cloud_log(f"Ouvrir: {verification_uri}")
        self.copilot_status_var.set(f"Copilot OAuth: en attente (code {user_code})")

        try:
            webbrowser.open(verification_uri)
        except Exception:
            pass

        messagebox.showinfo(
            "Copilot OAuth",
            f"Code copie dans le presse-papiers: {user_code}\n\n"
            f"Valide-le ici: {verification_uri}\n\n"
            "L'application va verifier automatiquement la connexion.",
        )

        self._schedule_next_copilot_poll(interval * 1000)

    def _schedule_next_copilot_poll(self, delay_ms):
        if self.copilot_poll_job is not None:
            self.root.after_cancel(self.copilot_poll_job)
        self.copilot_poll_job = self.root.after(delay_ms, self._poll_copilot_oauth_once)

    def _poll_copilot_oauth_once(self):
        self.copilot_poll_job = None
        state = self.copilot_auth_state
        if not state:
            return

        if time.time() >= state["expires_at"]:
            self._append_cloud_log("Copilot OAuth expire: recommencer la connexion.")
            self.copilot_status_var.set("Copilot OAuth: expire")
            self.copilot_auth_state = None
            self.copilot_login_btn.configure(state="normal")
            return

        try:
            result = poll_copilot_device_flow_once(state["device_code"])
        except Exception as exc:
            self._append_cloud_log(f"Erreur polling OAuth Copilot: {exc}")
            self.copilot_status_var.set("Copilot OAuth: erreur de polling")
            self._schedule_next_copilot_poll(state["interval_ms"])
            return

        status = result.get("status")
        if status == "success":
            token = result.get("access_token", "")
            if token:
                save_copilot_token(token)
                self.github_token_var.set(token)
                self._append_cloud_log("Copilot OAuth reussi. Token enregistre.")
                self.copilot_status_var.set("Copilot OAuth: connecte")
                self.copilot_auth_state = None
                self.copilot_login_btn.configure(state="normal")
                self.sync_cloud_quotas()
                return
            self._append_cloud_log("Copilot OAuth: succes sans token.")
            self.copilot_status_var.set("Copilot OAuth: token manquant")
            self.copilot_auth_state = None
            self.copilot_login_btn.configure(state="normal")
            return

        if status == "pending":
            self._append_cloud_log("Copilot OAuth en attente de validation utilisateur.")
            self._schedule_next_copilot_poll(state["interval_ms"])
            return

        if status == "slow_down":
            retry = int(result.get("retry_after", 10)) * 1000
            self._append_cloud_log("Copilot OAuth demande de ralentir le polling.")
            self._schedule_next_copilot_poll(max(state["interval_ms"], retry))
            return

        if status == "expired":
            self._append_cloud_log("Copilot OAuth code expire.")
            self.copilot_status_var.set("Copilot OAuth: expire")
            self.copilot_auth_state = None
            self.copilot_login_btn.configure(state="normal")
            return

        self._append_cloud_log(f"Copilot OAuth erreur: {result.get('error', 'inconnue')}")
        self.copilot_status_var.set("Copilot OAuth: echec")
        self.copilot_auth_state = None
        self.copilot_login_btn.configure(state="normal")

    def logout_copilot_oauth(self):
        clear_saved_copilot_token()
        self.github_token_var.set("")
        self.copilot_auth_state = None
        if self.copilot_poll_job is not None:
            self.root.after_cancel(self.copilot_poll_job)
            self.copilot_poll_job = None
        self.copilot_status_var.set("Copilot OAuth: non connecte")
        self.copilot_login_btn.configure(state="normal")
        self._append_cloud_log("Copilot OAuth deconnecte (token local supprime).")

    def _restore_copilot_token_if_available(self):
        token = load_saved_copilot_token()
        if token:
            self.github_token_var.set(token)
            self.copilot_status_var.set("Copilot OAuth: token local charge")
            self._append_cloud_log("Token Copilot local detecte et charge.")

    @staticmethod
    def _format_number(value):
        if value is None:
            return "-"
        try:
            return f"{float(value):.2f}"
        except (TypeError, ValueError):
            return str(value)

    @staticmethod
    def _format_percent(value):
        if value is None:
            return "-"
        try:
            return f"{float(value):.1f}%"
        except (TypeError, ValueError):
            return str(value)

    def export_json(self):
        if not self.scan_data:
            messagebox.showinfo("Information", "Aucune donnee a exporter.")
            return

        default_filename = f"extensions_ia_scan_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        file_path = filedialog.asksaveasfilename(
            title="Exporter le scan en JSON",
            defaultextension=".json",
            initialfile=default_filename,
            filetypes=[("JSON", "*.json")],
        )

        if not file_path:
            return

        with open(file_path, "w", encoding="utf-8") as output:
            json.dump(self.scan_data, output, ensure_ascii=False, indent=2)

        messagebox.showinfo("Export termine", f"Fichier cree: {file_path}")

    def export_cloud_json(self):
        if not self.cloud_data:
            messagebox.showinfo("Information", "Aucune donnee cloud a exporter.")
            return

        default_filename = f"quotas_cloud_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        file_path = filedialog.asksaveasfilename(
            title="Exporter les quotas cloud en JSON",
            defaultextension=".json",
            initialfile=default_filename,
            filetypes=[("JSON", "*.json")],
        )

        if not file_path:
            return

        with open(file_path, "w", encoding="utf-8") as output:
            json.dump(self.cloud_data, output, ensure_ascii=False, indent=2)

        self._append_cloud_log(f"Export cloud cree: {file_path}")
        messagebox.showinfo("Export termine", f"Fichier cree: {file_path}")

    def _append_cloud_log(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.cloud_log.configure(state="normal")
        self.cloud_log.insert("end", f"[{timestamp}] {message}\n")
        self.cloud_log.see("end")
        self.cloud_log.configure(state="disabled")


def main():
    root = tk.Tk()
    app = QuotaViewerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()