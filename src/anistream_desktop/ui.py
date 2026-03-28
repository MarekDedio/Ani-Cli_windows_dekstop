from __future__ import annotations

import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from anipy_api.anime import Anime
from anipy_api.provider import get_provider
from anipy_api.provider.base import LanguageTypeEnum, ProviderSearchResult

from .config import APP_NAME, SettingsStore
from .downloads import download_episodes, format_episode_label, resolve_quality
from .player_detection import (
    PlayerCandidate,
    PlayerLaunchError,
    discover_players,
    launch_player,
    make_custom_candidate,
)
from .proxy import LocalStreamProxy


COLOR_SURFACE = "#e8eef5"
COLOR_PANEL = "#ffffff"
COLOR_PANEL_ALT = "#f1f6fb"
COLOR_LIST_BG = "#f8fbff"
COLOR_FIELD = "#ffffff"
COLOR_CONTROL_BG = "#d8e2ec"
COLOR_STATUS_BAR = "#e6eef7"
COLOR_BORDER = "#96a8bb"
COLOR_TEXT = "#0f172a"
COLOR_MUTED = "#475569"
COLOR_PRIMARY = "#0b5fff"
COLOR_PRIMARY_HOVER = "#084ccf"
COLOR_SECONDARY = "#0f766e"
COLOR_SECONDARY_HOVER = "#115e59"
COLOR_NEUTRAL_BUTTON = "#334155"
COLOR_NEUTRAL_BUTTON_HOVER = "#1e293b"

QUALITY_OPTIONS = ["Best", "1080", "720", "480", "360"]


class DownloadProgressWindow(ctk.CTkToplevel):
    def __init__(self, parent: ctk.CTk) -> None:
        super().__init__(parent)
        self.title("Downloading Episodes")
        self.geometry("520x210")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.pack(fill="both", expand=True, padx=20, pady=20)

        self.title_label = ctk.CTkLabel(
            self.main_frame,
            text="Downloading...",
            font=("Segoe UI Semibold", 18),
        )
        self.title_label.pack(anchor="w", pady=(0, 12))

        self.status_label = ctk.CTkLabel(
            self.main_frame,
            text="Preparing download...",
            font=("Segoe UI", 13),
            justify="left",
            wraplength=470,
        )
        self.status_label.pack(anchor="w", pady=(0, 16))

        self.progress_bar = ctk.CTkProgressBar(self.main_frame, width=470)
        self.progress_bar.pack(anchor="w")
        self.progress_bar.set(0)

        self.percent_label = ctk.CTkLabel(
            self.main_frame,
            text="0%",
            font=("Segoe UI Semibold", 12),
        )
        self.percent_label.pack(anchor="e", pady=(6, 16))

        self.close_button = ctk.CTkButton(
            self.main_frame,
            text="Close",
            command=self.destroy,
            state="disabled",
        )
        self.close_button.pack(anchor="e")

    def update_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def update_progress(self, percent: float) -> None:
        clamped = max(0.0, min(percent, 100.0))
        self.progress_bar.set(clamped / 100.0)
        self.percent_label.configure(text=f"{clamped:.0f}%")

    def finish(self, text: str) -> None:
        self.update_status(text)
        self.update_progress(100.0)
        self.title_label.configure(text="Download Complete")
        self.close_button.configure(state="normal")

    def fail(self, text: str) -> None:
        self.update_status(text)
        self.title_label.configure(text="Download Failed")
        self.close_button.configure(state="normal")


class AniStreamApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("Light")
        ctk.set_default_color_theme("blue")

        self.title(APP_NAME)
        self.geometry("1180x760")
        self.minsize(980, 680)
        self.configure(fg_color=COLOR_SURFACE)

        self.provider = get_provider("allanime")
        self.settings_store = SettingsStore()
        self.settings = self.settings_store.load()
        self.stream_proxy = LocalStreamProxy()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self.player_candidates = discover_players()
        if self.settings.preferred_player_path:
            stored_candidate = make_custom_candidate(self.settings.preferred_player_path)
            if all(candidate.path != stored_candidate.path for candidate in self.player_candidates):
                self.player_candidates.append(stored_candidate)
        if not self.settings.preferred_player_path and self.player_candidates:
            first_candidate = self.player_candidates[0]
            self.settings.preferred_player_name = first_candidate.name
            self.settings.preferred_player_path = str(first_candidate.path)
            self.settings_store.save(self.settings)

        self.search_results: list[ProviderSearchResult] = []
        self.selected_anime: Anime | None = None
        self.selected_search_result: ProviderSearchResult | None = None
        self.current_episodes: list[int | float] = []

        self.status_var = tk.StringVar(value="Search for a title to get started.")
        self.quality_var = tk.StringVar(value=self.settings.preferred_quality)
        self.player_detail_var = tk.StringVar()
        self.download_dir_var = tk.StringVar(value=self.settings.download_dir)

        self._setup_ui()
        self._refresh_player_options()

    def _setup_ui(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=310, fg_color=COLOR_PANEL, corner_radius=24)
        self.sidebar.grid(row=0, column=0, sticky="nsw", padx=18, pady=18)
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(7, weight=1)

        hero_label = ctk.CTkLabel(
            self.sidebar,
            text="AniStream Desktop",
            font=("Segoe UI Semibold", 26),
            text_color=COLOR_TEXT,
        )
        hero_label.grid(row=0, column=0, sticky="w", padx=22, pady=(24, 4))

        hero_subtitle = ctk.CTkLabel(
            self.sidebar,
            text="Search anime, choose an episode, and open it in your own player.",
            font=("Segoe UI", 13),
            text_color=COLOR_MUTED,
            wraplength=250,
            justify="left",
        )
        hero_subtitle.grid(row=1, column=0, sticky="w", padx=22, pady=(0, 18))

        settings_label = ctk.CTkLabel(
            self.sidebar,
            text="Playback",
            font=("Segoe UI Semibold", 15),
            text_color=COLOR_TEXT,
        )
        settings_label.grid(row=2, column=0, sticky="w", padx=22)

        self.player_menu = ctk.CTkOptionMenu(
            self.sidebar,
            values=["No players found"],
            command=self.on_player_selected,
            width=250,
            fg_color=COLOR_PRIMARY,
            button_color=COLOR_PRIMARY,
            button_hover_color=COLOR_PRIMARY_HOVER,
            text_color="#ffffff",
            dropdown_fg_color=COLOR_PANEL,
            dropdown_hover_color=COLOR_PANEL_ALT,
            dropdown_text_color=COLOR_TEXT,
        )
        self.player_menu.grid(row=3, column=0, sticky="ew", padx=22, pady=(8, 8))

        browse_player = ctk.CTkButton(
            self.sidebar,
            text="Browse Player...",
            command=self.browse_player,
            width=250,
            fg_color=COLOR_PANEL_ALT,
            border_width=1,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT,
            hover_color="#dce8f5",
        )
        browse_player.grid(row=4, column=0, sticky="ew", padx=22, pady=(0, 6))

        player_detail = ctk.CTkLabel(
            self.sidebar,
            textvariable=self.player_detail_var,
            font=("Segoe UI", 12),
            text_color=COLOR_MUTED,
            wraplength=250,
            justify="left",
        )
        player_detail.grid(row=5, column=0, sticky="w", padx=22, pady=(0, 18))

        controls_label = ctk.CTkLabel(
            self.sidebar,
            text="Episode Options",
            font=("Segoe UI Semibold", 15),
            text_color=COLOR_TEXT,
        )
        controls_label.grid(row=6, column=0, sticky="w", padx=22, pady=(0, 8))

        controls_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        controls_frame.grid(row=7, column=0, sticky="new", padx=22)
        controls_frame.grid_columnconfigure(0, weight=1)

        language_label = ctk.CTkLabel(
            controls_frame,
            text="Audio",
            font=("Segoe UI", 12),
            text_color=COLOR_MUTED,
        )
        language_label.grid(row=0, column=0, sticky="w")

        self.language_segment = ctk.CTkSegmentedButton(
            controls_frame,
            values=["Sub", "Dub"],
            command=self.on_language_changed,
            fg_color=COLOR_CONTROL_BG,
            selected_color=COLOR_PRIMARY,
            selected_hover_color=COLOR_PRIMARY_HOVER,
            unselected_color=COLOR_CONTROL_BG,
            unselected_hover_color="#c7d3df",
            text_color=COLOR_TEXT,
        )
        self.language_segment.grid(row=1, column=0, sticky="ew", pady=(6, 14))
        self.language_segment.set(self.settings.preferred_language.capitalize())

        quality_label = ctk.CTkLabel(
            controls_frame,
            text="Quality",
            font=("Segoe UI", 12),
            text_color=COLOR_MUTED,
        )
        quality_label.grid(row=2, column=0, sticky="w")

        self.quality_menu = ctk.CTkOptionMenu(
            controls_frame,
            values=QUALITY_OPTIONS,
            variable=self.quality_var,
            command=lambda _: self.save_settings(),
            fg_color=COLOR_PRIMARY,
            button_color=COLOR_PRIMARY,
            button_hover_color=COLOR_PRIMARY_HOVER,
            text_color="#ffffff",
            dropdown_fg_color=COLOR_PANEL,
            dropdown_hover_color=COLOR_PANEL_ALT,
            dropdown_text_color=COLOR_TEXT,
        )
        self.quality_menu.grid(row=3, column=0, sticky="ew", pady=(6, 14))

        downloads_label = ctk.CTkLabel(
            controls_frame,
            text="Downloads",
            font=("Segoe UI", 12),
            text_color=COLOR_MUTED,
        )
        downloads_label.grid(row=4, column=0, sticky="w")

        self.download_dir_button = ctk.CTkButton(
            controls_frame,
            text="Choose Download Folder",
            command=self.browse_download_dir,
            fg_color=COLOR_PANEL_ALT,
            border_width=1,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT,
            hover_color="#dce8f5",
        )
        self.download_dir_button.grid(row=5, column=0, sticky="ew", pady=(6, 8))

        download_dir_label = ctk.CTkLabel(
            controls_frame,
            textvariable=self.download_dir_var,
            font=("Segoe UI", 12),
            text_color=COLOR_MUTED,
            wraplength=250,
            justify="left",
        )
        download_dir_label.grid(row=6, column=0, sticky="w", pady=(0, 20))

        actions_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        actions_frame.grid(row=8, column=0, sticky="sew", padx=22, pady=(0, 24))
        actions_frame.grid_columnconfigure(0, weight=1)

        self.play_button = ctk.CTkButton(
            actions_frame,
            text="Play Selected Episode",
            command=self.play_selected_episode,
            height=42,
            fg_color=COLOR_PRIMARY,
            hover_color=COLOR_PRIMARY_HOVER,
            text_color="#ffffff",
        )
        self.play_button.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.download_selected_button = ctk.CTkButton(
            actions_frame,
            text="Download Selected",
            command=self.download_selected_episodes,
            height=40,
            fg_color=COLOR_SECONDARY,
            hover_color=COLOR_SECONDARY_HOVER,
            text_color="#ffffff",
        )
        self.download_selected_button.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        self.download_all_button = ctk.CTkButton(
            actions_frame,
            text="Download All Episodes",
            command=self.download_all_episodes,
            height=40,
            fg_color=COLOR_NEUTRAL_BUTTON,
            hover_color=COLOR_NEUTRAL_BUTTON_HOVER,
            text_color="#ffffff",
        )
        self.download_all_button.grid(row=2, column=0, sticky="ew")

        self.main_panel = ctk.CTkFrame(self, fg_color=COLOR_PANEL, corner_radius=24)
        self.main_panel.grid(row=0, column=1, sticky="nsew", padx=(0, 18), pady=18)
        self.main_panel.grid_columnconfigure(0, weight=1)
        self.main_panel.grid_columnconfigure(1, weight=1)
        self.main_panel.grid_rowconfigure(2, weight=1)

        search_row = ctk.CTkFrame(self.main_panel, fg_color="transparent")
        search_row.grid(row=0, column=0, columnspan=2, sticky="ew", padx=24, pady=(24, 12))
        search_row.grid_columnconfigure(0, weight=1)

        self.query_entry = ctk.CTkEntry(
            search_row,
            placeholder_text="Search for an anime title...",
            height=42,
            font=("Segoe UI", 14),
            fg_color=COLOR_FIELD,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT,
            placeholder_text_color=COLOR_MUTED,
        )
        self.query_entry.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.query_entry.bind("<Return>", lambda _event: self.perform_search())

        self.search_button = ctk.CTkButton(
            search_row,
            text="Search",
            height=42,
            command=self.perform_search,
            fg_color=COLOR_PRIMARY,
            hover_color=COLOR_PRIMARY_HOVER,
            text_color="#ffffff",
        )
        self.search_button.grid(row=0, column=1)

        self.results_header = ctk.CTkLabel(
            self.main_panel,
            text="Search Results",
            font=("Segoe UI Semibold", 18),
            text_color=COLOR_TEXT,
        )
        self.results_header.grid(row=1, column=0, sticky="nw", padx=24, pady=(6, 8))

        self.episodes_header = ctk.CTkLabel(
            self.main_panel,
            text="Episodes",
            font=("Segoe UI Semibold", 18),
            text_color=COLOR_TEXT,
        )
        self.episodes_header.grid(row=1, column=1, sticky="nw", padx=12, pady=(6, 8))

        self.results_container = ctk.CTkFrame(
            self.main_panel,
            fg_color=COLOR_LIST_BG,
            corner_radius=18,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        self.results_container.grid(row=2, column=0, sticky="nsew", padx=(24, 12), pady=(0, 14))
        self.results_container.grid_rowconfigure(0, weight=1)
        self.results_container.grid_columnconfigure(0, weight=1)

        self.results_list = tk.Listbox(
            self.results_container,
            bg=COLOR_LIST_BG,
            fg=COLOR_TEXT,
            selectbackground=COLOR_PRIMARY,
            selectforeground="#ffffff",
            borderwidth=0,
            highlightbackground=COLOR_BORDER,
            highlightcolor=COLOR_PRIMARY,
            highlightthickness=1,
            activestyle="none",
            exportselection=False,
            font=("Segoe UI", 11),
        )
        self.results_list.grid(row=0, column=0, sticky="nsew", padx=(1, 0), pady=1)
        self.results_list.bind("<<ListboxSelect>>", self.on_search_result_selected)

        results_scroll = ttk.Scrollbar(self.results_container, orient="vertical", command=self.results_list.yview)
        results_scroll.grid(row=0, column=1, sticky="ns", pady=1, padx=(0, 1))
        self.results_list.configure(yscrollcommand=results_scroll.set)

        self.episodes_container = ctk.CTkFrame(
            self.main_panel,
            fg_color=COLOR_LIST_BG,
            corner_radius=18,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        self.episodes_container.grid(row=2, column=1, sticky="nsew", padx=(12, 24), pady=(0, 14))
        self.episodes_container.grid_rowconfigure(0, weight=1)
        self.episodes_container.grid_columnconfigure(0, weight=1)

        self.episodes_list = tk.Listbox(
            self.episodes_container,
            bg=COLOR_LIST_BG,
            fg=COLOR_TEXT,
            selectbackground=COLOR_PRIMARY,
            selectforeground="#ffffff",
            borderwidth=0,
            highlightbackground=COLOR_BORDER,
            highlightcolor=COLOR_PRIMARY,
            highlightthickness=1,
            activestyle="none",
            exportselection=False,
            selectmode=tk.EXTENDED,
            font=("Segoe UI", 11),
        )
        self.episodes_list.grid(row=0, column=0, sticky="nsew", padx=(1, 0), pady=1)
        self.episodes_list.bind("<Double-Button-1>", lambda _event: self.play_selected_episode())

        episodes_scroll = ttk.Scrollbar(self.episodes_container, orient="vertical", command=self.episodes_list.yview)
        episodes_scroll.grid(row=0, column=1, sticky="ns", pady=1, padx=(0, 1))
        self.episodes_list.configure(yscrollcommand=episodes_scroll.set)

        status_bar = ctk.CTkFrame(
            self.main_panel,
            fg_color=COLOR_STATUS_BAR,
            corner_radius=16,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        status_bar.grid(row=3, column=0, columnspan=2, sticky="ew", padx=24, pady=(0, 22))

        self.status_label = ctk.CTkLabel(
            status_bar,
            textvariable=self.status_var,
            font=("Segoe UI", 12),
            text_color=COLOR_TEXT,
            anchor="w",
            justify="left",
        )
        self.status_label.pack(fill="x", padx=16, pady=12)

    def _refresh_player_options(self) -> None:
        if not self.player_candidates:
            self.player_menu.configure(values=["Browse to your player..."])
            self.player_menu.set("Browse to your player...")
            self.player_detail_var.set("No common video player was auto-detected yet.")
            return

        values = [candidate.name for candidate in self.player_candidates]
        self.player_menu.configure(values=values)

        selected_name = self.settings.preferred_player_name or self.player_candidates[0].name
        if selected_name not in values:
            selected_name = self.player_candidates[0].name
        self.player_menu.set(selected_name)
        self.on_player_selected(selected_name)

    def current_language(self) -> LanguageTypeEnum:
        return LanguageTypeEnum.DUB if self.language_segment.get().lower() == "dub" else LanguageTypeEnum.SUB

    def current_quality(self) -> str:
        return self.quality_var.get()

    def on_language_changed(self, _selected_value: str) -> None:
        self.save_settings()
        if self.selected_search_result and self.results_list.curselection():
            self.on_search_result_selected()

    def selected_player(self) -> PlayerCandidate | None:
        selected_name = self.player_menu.get()
        for candidate in self.player_candidates:
            if candidate.name == selected_name:
                return candidate
        if self.settings.preferred_player_path:
            return make_custom_candidate(self.settings.preferred_player_path)
        return None

    def save_settings(self) -> None:
        selected_player = self.selected_player()
        self.settings.preferred_player_name = selected_player.name if selected_player else ""
        self.settings.preferred_player_path = str(selected_player.path) if selected_player else ""
        self.settings.preferred_language = self.language_segment.get().lower()
        self.settings.preferred_quality = self.quality_var.get()
        self.settings.download_dir = self.download_dir_var.get()
        self.settings_store.save(self.settings)

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def browse_player(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Choose your video player",
            filetypes=[("Applications", "*.exe"), ("All files", "*.*")],
        )
        if not chosen:
            return

        custom_candidate = make_custom_candidate(chosen)
        if all(candidate.path != custom_candidate.path for candidate in self.player_candidates):
            self.player_candidates.append(custom_candidate)
        self._refresh_player_options()
        self.player_menu.set(custom_candidate.name)
        self.on_player_selected(custom_candidate.name)

    def on_player_selected(self, selected_name: str) -> None:
        for candidate in self.player_candidates:
            if candidate.name == selected_name:
                self.player_detail_var.set(str(candidate.path))
                self.settings.preferred_player_name = candidate.name
                self.settings.preferred_player_path = str(candidate.path)
                self.save_settings()
                return
        self.player_detail_var.set("Choose your preferred player executable.")

    def browse_download_dir(self) -> None:
        selected_dir = filedialog.askdirectory(title="Choose download folder")
        if not selected_dir:
            return
        self.download_dir_var.set(selected_dir)
        self.save_settings()

    def perform_search(self) -> None:
        query = self.query_entry.get().strip()
        if not query:
            return

        self.set_status("Searching...")
        self.results_list.delete(0, tk.END)
        self.episodes_list.delete(0, tk.END)
        self.search_results.clear()
        self.selected_anime = None
        self.selected_search_result = None
        self.current_episodes.clear()

        def worker() -> None:
            try:
                results = self.provider.get_search(query)
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda: self._handle_search_error(exc))
                return
            self.after(0, lambda: self._populate_search_results(results))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_search_error(self, exc: Exception) -> None:
        self.set_status("Search failed.")
        messagebox.showerror("Search Failed", str(exc))

    def _populate_search_results(self, results: list[ProviderSearchResult]) -> None:
        self.search_results = results
        if not results:
            self.results_list.insert(tk.END, "No results found.")
            self.set_status("No matching anime were found.")
            return

        for result in results:
            labels = sorted(language.value.upper() for language in result.languages)
            badge = "/".join(labels) if labels else "UNKNOWN"
            self.results_list.insert(tk.END, f"{result.name}  [{badge}]")
        self.set_status(f"Found {len(results)} results.")

    def on_search_result_selected(self, _event: object = None) -> None:
        selection = self.results_list.curselection()
        if not selection:
            return

        index = selection[0]
        if index >= len(self.search_results):
            return

        self.selected_search_result = self.search_results[index]
        self.selected_anime = Anime.from_search_result(self.provider, self.selected_search_result)
        self.episodes_list.delete(0, tk.END)
        self.current_episodes.clear()

        requested_language = self.current_language()
        available_languages = self.selected_search_result.languages
        if requested_language not in available_languages and available_languages:
            fallback = LanguageTypeEnum.SUB if LanguageTypeEnum.SUB in available_languages else next(iter(available_languages))
            self.language_segment.set(fallback.value.capitalize())
            self.save_settings()
            requested_language = fallback
            self.set_status(f"{fallback.value.upper()} was selected because the other audio track is not available.")
        else:
            self.set_status(f"Loading episodes for {self.selected_search_result.name}...")

        def worker() -> None:
            try:
                episodes = self.selected_anime.get_episodes(requested_language)
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda: self._handle_episode_error(exc))
                return
            self.after(0, lambda: self._populate_episodes(episodes))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_episode_error(self, exc: Exception) -> None:
        self.set_status("Could not load episodes.")
        messagebox.showerror("Episode Lookup Failed", str(exc))

    def _populate_episodes(self, episodes: list[int | float]) -> None:
        self.current_episodes = episodes
        self.episodes_list.delete(0, tk.END)

        if not episodes:
            self.episodes_list.insert(tk.END, "No episodes found.")
            self.set_status("No episodes were returned for this title.")
            return

        for episode in episodes:
            self.episodes_list.insert(tk.END, f"Episode {format_episode_label(episode)}")
        self.set_status(f"Loaded {len(episodes)} episodes.")

    def ensure_player_ready(self) -> PlayerCandidate | None:
        player = self.selected_player()
        if player and player.path.exists():
            return player

        messagebox.showinfo(
            "Choose a Player",
            "Pick the video player you already have installed. After that, Play will use it automatically.",
        )
        self.browse_player()
        player = self.selected_player()
        if player and player.path.exists():
            return player

        messagebox.showwarning("Player Needed", "Please choose a video player before trying to watch an episode.")
        return None

    def _selected_episode_values(self) -> list[int | float]:
        indexes = list(self.episodes_list.curselection())
        return [self.current_episodes[index] for index in indexes if index < len(self.current_episodes)]

    def play_selected_episode(self) -> None:
        if not self.selected_anime or not self.selected_search_result:
            messagebox.showwarning("Anime Needed", "Choose an anime first.")
            return

        player = self.ensure_player_ready()
        if not player:
            return

        selected_episodes = self._selected_episode_values()
        if len(selected_episodes) != 1:
            messagebox.showwarning("Episode Needed", "Select exactly one episode to play.")
            return

        episode = selected_episodes[0]
        self.set_status("Preparing the stream...")

        def worker() -> None:
            try:
                stream = self.selected_anime.get_video(
                    episode,
                    self.current_language(),
                    preferred_quality=resolve_quality(self.current_quality()),
                )
                if stream is None:
                    raise RuntimeError("No playable stream was found for the selected episode.")
                play_url = self.stream_proxy.register_stream(
                    remote_url=stream.url,
                    referrer=stream.referrer,
                    title=self.selected_anime.name,
                )
                launch_player(player.path, play_url)
            except PlayerLaunchError as exc:
                self.after(0, lambda: self._handle_player_error(exc))
                return
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda: self._handle_player_error(exc))
                return
            self.after(
                0,
                lambda: self.set_status(
                    f"Playing episode {format_episode_label(episode)} in {player.name}."
                ),
            )

        threading.Thread(target=worker, daemon=True).start()

    def _handle_player_error(self, exc: Exception) -> None:
        self.set_status("Playback failed.")
        messagebox.showerror("Playback Failed", str(exc))

    def download_selected_episodes(self) -> None:
        selected = self._selected_episode_values()
        if not selected:
            messagebox.showwarning("Episode Needed", "Select at least one episode to download.")
            return
        self._start_download(selected)

    def download_all_episodes(self) -> None:
        if not self.current_episodes:
            messagebox.showwarning("Episodes Needed", "Load an anime before downloading.")
            return
        if not messagebox.askyesno(
            "Download All Episodes",
            f"Download all {len(self.current_episodes)} episodes to:\n{self.download_dir_var.get()}",
        ):
            return
        self._start_download(self.current_episodes)

    def _start_download(self, episodes: list[int | float]) -> None:
        if not self.selected_anime:
            messagebox.showwarning("Anime Needed", "Choose an anime first.")
            return

        progress_window = DownloadProgressWindow(self)
        download_root = Path(self.download_dir_var.get()).expanduser()
        anime = self.selected_anime
        language = self.current_language()
        quality = self.current_quality()

        def set_status_text(text: str) -> None:
            self.set_status(text)
            if progress_window.winfo_exists():
                progress_window.update_status(text)

        def set_progress(percent: float) -> None:
            if progress_window.winfo_exists():
                progress_window.update_progress(percent)

        def worker() -> None:
            try:
                paths = download_episodes(
                    anime=anime,
                    episodes=episodes,
                    language=language,
                    quality_option=quality,
                    download_root=download_root,
                    progress_callback=lambda percent: self.after(0, lambda: set_progress(percent)),
                    status_callback=lambda text: self.after(0, lambda: set_status_text(text)),
                )
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda: self._finish_failed_download(progress_window, exc))
                return

            self.after(0, lambda: self._finish_successful_download(progress_window, paths))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_successful_download(self, progress_window: DownloadProgressWindow, paths: list[Path]) -> None:
        count = len(paths)
        self.set_status(f"Downloaded {count} episode{'s' if count != 1 else ''}.")
        if progress_window.winfo_exists():
            progress_window.finish(f"Downloaded {count} episode{'s' if count != 1 else ''} successfully.")

    def _finish_failed_download(self, progress_window: DownloadProgressWindow, exc: Exception) -> None:
        self.set_status("Download failed.")
        if progress_window.winfo_exists():
            progress_window.fail(str(exc))
        messagebox.showerror("Download Failed", str(exc))

    def on_close(self) -> None:
        self.save_settings()
        self.stream_proxy.close()
        self.destroy()
