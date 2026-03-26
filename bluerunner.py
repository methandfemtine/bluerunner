#!/usr/bin/env python3

import os
import sys
import subprocess
import re
import threading
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox


class ProtonSelectorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Proton Version Selector")

        self.config_dir = os.path.join(os.path.expanduser("~"), ".config", "bluerunner")
        self.config_file = os.path.join(self.config_dir, "config.json")
        self.queue_file = os.path.join(self.config_dir, "queue.json")

        self.load_settings()

        if hasattr(self, 'saved_geometry') and self.saved_geometry:
            self.root.geometry(self.saved_geometry)
        else:
            self.root.geometry("760x720")

        self.proton_versions = []
        self.steam_games = []
        self.selected_game = None
        self.app_entries = []

        self.setup_ui()
        self.find_steam_library()
        self.find_proton_versions()

        self.refresh_games_with_progress()

        self.load_queue()

        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def on_closing(self):
        self.save_settings()
        self.root.destroy()

    def setup_ui(self):
        colors = {
            'bg_main': '#FFF8F9',
            'bg_frame': '#FFF0F3',
            'bg_entry': '#FFFFFF',
            'bg_button': '#FFE4EC',
            'fg_main': '#4A2C2A',
            'fg_secondary': '#6B4C48',
            'accent': '#E58BA8',
            'accent_hover': '#D47F9A',
            'highlight': '#7FB069',
            'border': '#E8D4DC',
        }

        style = ttk.Style()
        style.theme_use('clam')

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(3, weight=1)
        main_frame.rowconfigure(6, weight=2)

        self.root.configure(bg=colors['bg_main'])
        style.configure('TFrame', background=colors['bg_main'])
        style.configure('TLabel', background=colors['bg_main'], foreground=colors['fg_main'])
        style.configure('Header.TLabel',
                       background=colors['bg_main'],
                       foreground=colors['fg_main'],
                       font=('Arial', 10, 'bold'))
        style.configure('TButton',
                       background=colors['bg_button'],
                       foreground=colors['fg_main'],
                       bordercolor=colors['border'],
                       darkcolor=colors['bg_button'],
                       lightcolor=colors['bg_button'])
        style.map('TButton',
                 background=[('active', colors['accent_hover']), ('pressed', colors['accent'])],
                 foreground=[('active', colors['fg_main'])])

        style.configure('Accent.TButton',
                       background=colors['accent'],
                       foreground='#FFFFFF')
        style.map('Accent.TButton',
                 background=[('active', colors['accent_hover']), ('pressed', colors['accent'])])

        style.configure('Treeview',
                       background=colors['bg_entry'],
                       foreground=colors['fg_main'],
                       fieldbackground=colors['bg_entry'])
        style.map('Treeview',
                 background=[('selected', colors['accent'])],
                 foreground=[('selected', '#FFFFFF')])

        style.configure('TEntry',
                       fieldbackground=colors['bg_entry'],
                       bordercolor=colors['border'])
        style.map('TEntry',
                 fieldbackground=[('readonly', colors['bg_entry'])],
                 bordercolor=[('focus', colors['accent'])])

        style.configure('TCombobox',
                       fieldbackground=colors['bg_entry'],
                       background=colors['bg_button'])
        style.map('TCombobox',
                 fieldbackground=[('readonly', colors['bg_entry'])])

        ttk.Label(main_frame, text="Steam Game / Prefix:", style='Header.TLabel'
                  ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        game_top = ttk.Frame(main_frame)
        game_top.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        game_top.columnconfigure(0, weight=1)

        self.game_listbox = tk.Listbox(game_top, height=5,
                                       selectbackground=colors['accent'],
                                       selectforeground='white',
                                       bg='#FFFFFF',
                                       fg=colors['fg_main'],
                                       highlightcolor=colors['accent'],
                                       highlightbackground=colors['border'],
                                       relief='flat',
                                       borderwidth=1)
        self.game_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        game_scroll = ttk.Scrollbar(game_top, orient="vertical", command=self.game_listbox.yview)
        game_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.game_listbox.config(yscrollcommand=game_scroll.set)
        self.game_listbox.bind('<<ListboxSelect>>', self.on_game_selected)

        ttk.Button(main_frame, text="↺ Refresh Games",
                   command=self.find_steam_games
                   ).grid(row=0, column=0, sticky="e")

        hdr = ttk.Frame(main_frame)
        hdr.grid(row=2, column=0, sticky="ew")
        ttk.Label(hdr, text="Applications to run:", style='Header.TLabel'
                  ).pack(side=tk.LEFT)
        ttk.Button(hdr, text="+ Add Application",
                   command=self.add_app_row).pack(side=tk.RIGHT)

        canvas_frame = ttk.LabelFrame(main_frame, text="Queue")
        canvas_frame.grid(row=3, column=0, sticky="nsew", pady=(4, 10))
        canvas_frame.columnconfigure(0, weight=1)
        canvas_frame.rowconfigure(0, weight=1)

        self.queue_canvas = tk.Canvas(canvas_frame,
                                      highlightthickness=0,
                                      bg='#FFFFFF',
                                      highlightbackground=colors['border'])
        q_scroll = ttk.Scrollbar(canvas_frame, orient="vertical",
                                  command=self.queue_canvas.yview)
        self.queue_canvas.configure(yscrollcommand=q_scroll.set)
        q_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.queue_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.queue_inner = ttk.Frame(self.queue_canvas)
        self.queue_window = self.queue_canvas.create_window(
            (0, 0), window=self.queue_inner, anchor="nw")
        self.queue_inner.bind("<Configure>", self._on_queue_configure)
        self.queue_canvas.bind("<Configure>", self._on_canvas_configure)

        for col, (label, w) in enumerate([
            ("#", 3), ("EXE Path", 40), ("Proton Version", 25), ("Status", 10), ("", 6)
        ]):
            ttk.Label(self.queue_inner, text=label, style='Header.TLabel').grid(
                row=0, column=col, padx=4, pady=2, sticky="w")

        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=4, column=0, pady=6)

        self.run_seq_btn = ttk.Button(btn_frame, text="▶ Run All (Sequential)",
                                      command=self.run_all_sequential,
                                      state='disabled')
        self.run_seq_btn.pack(side=tk.LEFT, padx=6)

        self.run_par_btn = ttk.Button(btn_frame, text="⚡ Run All (Parallel)",
                                      command=self.run_all_parallel,
                                      state='disabled')
        self.run_par_btn.pack(side=tk.LEFT, padx=6)

        ttk.Button(btn_frame, text="✕ Clear Queue",
                   command=self.clear_queue).pack(side=tk.LEFT, padx=6)

        ttk.Button(btn_frame, text="💾 Save Queue",
                   command=self.save_queue).pack(side=tk.LEFT, padx=6)

        ttk.Button(btn_frame, text="📂 Load Queue",
                   command=self.load_queue).pack(side=tk.LEFT, padx=6)

        ttk.Label(main_frame, text="Output:", style='Header.TLabel'
                  ).grid(row=5, column=0, sticky="w")

        out_frame = ttk.Frame(main_frame)
        out_frame.grid(row=6, column=0, sticky="nsew")
        out_scroll = ttk.Scrollbar(out_frame)
        out_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.output_text = tk.Text(out_frame, height=10, width=80,
                                   yscrollcommand=out_scroll.set,
                                   bg='#FFFFFF',
                                   fg=colors['fg_main'],
                                   insertbackground=colors['accent'],
                                   highlightcolor=colors['accent'],
                                   highlightbackground=colors['border'],
                                   relief='flat',
                                   borderwidth=1,
                                   font=('Consolas', 9))
        self.output_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        out_scroll.config(command=self.output_text.yview)

        ttk.Button(main_frame, text="Clear Output",
                   command=lambda: self.output_text.delete('1.0', tk.END)
                   ).grid(row=7, column=0, sticky="e", pady=(4, 0))


    def load_settings(self):
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r') as f:
                    settings = json.load(f)
                self.saved_geometry = settings.get('geometry', None)
            else:
                self.saved_geometry = None
        except Exception:
            self.saved_geometry = None

    def save_settings(self):
        try:
            os.makedirs(self.config_dir, exist_ok=True)
            settings = {
                'geometry': self.root.geometry()
            }
            with open(self.config_file, 'w') as f:
                json.dump(settings, f, indent=2)
        except Exception as e:
            self.log(f"Warning: Could not save settings: {e}")

    def save_queue(self):
        try:
            os.makedirs(self.config_dir, exist_ok=True)
            queue_data = []
            for entry in self.app_entries:
                queue_data.append({
                    'exe_path': entry['exe_var'].get(),
                    'proton_name': entry['proton_var'].get()
                })
            with open(self.queue_file, 'w') as f:
                json.dump(queue_data, f, indent=2)
            self.log("Queue saved")
        except Exception as e:
            self.log(f"Warning: Could not save queue: {e}")

    def load_queue(self):
        try:
            if os.path.exists(self.queue_file):
                with open(self.queue_file, 'r') as f:
                    queue_data = json.load(f)
                for item in queue_data:
                    self.add_app_row(item['exe_path'])
                    if self.app_entries:
                        last_entry = self.app_entries[-1]
                        last_entry['proton_var'].set(item.get('proton_name', ''))
                self.log(f"Loaded {len(queue_data)} item(s) from saved queue")
        except Exception as e:
            self.log(f"Warning: Could not load queue: {e}")

    def send_notification(self, title, message):
        try:
            subprocess.run(['notify-send', title, message], check=False)
        except Exception:
            pass

    def find_steam_games_with_progress(self):
        self.log("Scanning for Steam games...")
        self.root.config(cursor="watch")
        self.root.update()

        try:
            self.find_steam_games()
        finally:
            self.root.config(cursor="")
            self.root.update()

    def refresh_games_with_progress(self):
        self.root.after(100, self.find_steam_games_with_progress)

    def _on_queue_configure(self, event):
        self.queue_canvas.configure(
            scrollregion=self.queue_canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.queue_canvas.itemconfig(
            self.queue_window, width=event.width)


    def add_app_row(self, exe_path=""):
        row_num = len(self.app_entries) + 1
        grid_row = row_num

        exe_var = tk.StringVar(value=exe_path)
        proton_var = tk.StringVar()
        status_var = tk.StringVar(value="Queued")

        proton_names = [v['name'] for v in self.proton_versions]

        exe_entry = ttk.Entry(self.queue_inner, textvariable=exe_var, width=38)
        exe_entry.grid(row=grid_row, column=1, padx=4, pady=2, sticky="ew")

        proton_cb = ttk.Combobox(self.queue_inner, textvariable=proton_var,
                                  values=proton_names, state='readonly', width=22)
        proton_cb.grid(row=grid_row, column=2, padx=4)
        if proton_names:
            proton_cb.current(0)

        status_lbl = ttk.Label(self.queue_inner, textvariable=status_var, width=9)
        status_lbl.grid(row=grid_row, column=3, padx=4)

        def browse(ev=None, var=exe_var):
            path = filedialog.askopenfilename(
                title="Select EXE",
                filetypes=[("Executable", "*.exe"), ("All files", "*.*")])
            if path:
                var.set(path)

        browse_btn = ttk.Button(self.queue_inner, text="…", width=3,
                                command=browse)
        browse_btn.grid(row=grid_row, column=4, padx=2)

        def remove(idx=row_num - 1):
            self.remove_app_row(idx)

        remove_btn = ttk.Button(self.queue_inner, text="✕", width=3,
                                command=remove)
        remove_btn.grid(row=grid_row, column=5, padx=2)

        label = ttk.Label(self.queue_inner, text=str(row_num), style='Header.TLabel')
        label.grid(row=grid_row, column=0, padx=4)

        entry = {
            'exe_var': exe_var,
            'proton_var': proton_var,
            'status_var': status_var,
            'widgets': [exe_entry, proton_cb, status_lbl, browse_btn, remove_btn],
            'grid_row': grid_row,
            'label': label,
        }
        self.app_entries.append(entry)
        self.refresh_action_buttons()

    def remove_app_row(self, idx):
        if idx >= len(self.app_entries):
            return
        entry = self.app_entries.pop(idx)
        for w in entry['widgets']:
            w.destroy()
        entry['label'].destroy()
        self._rebuild_queue_grid()
        self.refresh_action_buttons()

    def _rebuild_queue_grid(self):
        for entry in self.app_entries:
            for w in entry['widgets']:
                w.grid_forget()
            entry['label'].grid_forget()

        for i, entry in enumerate(self.app_entries):
            grid_row = i + 1
            entry['grid_row'] = grid_row
            entry['label'].config(text=str(i + 1))
            entry['label'].grid(row=grid_row, column=0, padx=4)
            entry['widgets'][0].grid(row=grid_row, column=1, padx=4, pady=2, sticky="ew")
            entry['widgets'][1].grid(row=grid_row, column=2, padx=4)
            entry['widgets'][2].grid(row=grid_row, column=3, padx=4)
            entry['widgets'][3].grid(row=grid_row, column=4, padx=2)
            entry['widgets'][4].grid(row=grid_row, column=5, padx=2)

    def clear_queue(self):
        for entry in list(self.app_entries):
            for w in entry['widgets']:
                w.destroy()
            entry['label'].destroy()
        self.app_entries.clear()
        self.refresh_action_buttons()

    def refresh_action_buttons(self):
        has_entries = bool(self.app_entries)
        has_game = self.selected_game is not None
        state = 'normal' if (has_entries and has_game) else 'disabled'
        self.run_seq_btn.config(state=state)
        self.run_par_btn.config(state=state)


    def find_steam_library(self):
        steam_paths = [
            os.path.expanduser("~/.steam/steam"),
            os.path.expanduser("~/.local/share/Steam"),
            os.path.expanduser("~/.steam/root"),
            "/usr/share/steam",
            "/usr/local/share/steam",
        ]
        self.steam_root = None
        for path in steam_paths:
            if os.path.exists(path):
                self.steam_root = path
                break

        if not self.steam_root:
            self.log("Warning: Could not find Steam installation")
            return

        self.library_folders = [self.steam_root]
        library_vdf = os.path.join(self.steam_root, "steamapps", "libraryfolders.vdf")
        if os.path.exists(library_vdf):
            try:
                with open(library_vdf, 'r') as f:
                    content = f.read()
                paths = re.findall(r'"path"\s+"([^"]+)"', content)
                for path in paths:
                    path = path.replace('\\\\', '/')
                    if os.path.exists(path) and path not in self.library_folders:
                        self.library_folders.append(path)
            except Exception as e:
                self.log(f"Error parsing library folders: {e}")

        self.log(f"Found {len(self.library_folders)} Steam library folder(s)")

    def find_proton_versions(self):
        self.proton_versions = []
        if not self.steam_root:
            return

        search_bases = []
        if hasattr(self, 'library_folders'):
            for folder in self.library_folders:
                search_bases.append(os.path.join(folder, "steamapps", "common"))
        else:
            search_bases.append(os.path.join(self.steam_root, "steamapps", "common"))

        proton_dirs = []
        for base in search_bases:
            if not os.path.exists(base):
                continue
            for item in os.listdir(base):
                if "Proton" in item:
                    full_path = os.path.join(base, item)
                    proton_file = os.path.join(full_path, "proton")
                    if os.path.isfile(proton_file) and os.access(proton_file, os.X_OK):
                        proton_dirs.append((item, full_path))

        proton_dirs.sort(key=lambda x: x[0])
        self.proton_versions = [
            {'name': name, 'path': path,
             'proton_script': os.path.join(path, "proton")}
            for name, path in proton_dirs
        ]

        self.log(f"Found {len(self.proton_versions)} Proton version(s)")

    def find_steam_games(self):
        self.steam_games = []
        self.game_listbox.delete(0, tk.END)

        if not hasattr(self, 'library_folders'):
            return

        proton_appids = {'1580130', '1493710', '1245040', '1161040',
                         '1054830', '996510', '961940', '858280'}

        for library in self.library_folders:
            compatdata_path = os.path.join(library, "steamapps", "compatdata")
            if not os.path.exists(compatdata_path):
                continue
            for app_id in os.listdir(compatdata_path):
                if app_id in proton_appids or not app_id.isdigit():
                    continue
                app_path = os.path.join(compatdata_path, app_id)
                if os.path.isdir(app_path):
                    name = self.get_game_name(app_id)
                    self.steam_games.append({
                        'app_id': app_id,
                        'name': name,
                        'prefix_path': app_path,
                    })
                    self.game_listbox.insert(tk.END, f"{name}  (ID: {app_id})")

        self.log(f"Found {len(self.steam_games)} game(s) with prefixes")

    def get_game_name(self, app_id):
        for library in self.library_folders:
            manifest = os.path.join(library, "steamapps", f"appmanifest_{app_id}.acf")
            if os.path.exists(manifest):
                try:
                    content = open(manifest).read()
                    m = re.search(r'"name"\s+"([^"]+)"', content)
                    if m:
                        return m.group(1)
                except Exception:
                    pass
        return f"Game {app_id}"


    def on_game_selected(self, event):
        sel = self.game_listbox.curselection()
        if sel:
            self.selected_game = self.steam_games[sel[0]]
            self.log(f"Selected prefix: {self.selected_game['name']}")
            self.refresh_action_buttons()


    def _build_env(self):
        env = os.environ.copy()
        env['STEAM_COMPAT_DATA_PATH'] = self.selected_game['prefix_path']
        env['STEAM_COMPAT_CLIENT_INSTALL_PATH'] = self.steam_root
        return env

    def _proton_for_entry(self, entry):
        name = entry['proton_var'].get()
        for pv in self.proton_versions:
            if pv['name'] == name:
                return pv
        return None

    def _launch_one(self, entry, env, label=None):
        exe = entry['exe_var'].get().strip()
        proton = self._proton_for_entry(entry)

        if not exe:
            entry['status_var'].set("Skipped")
            self.log(f"[{label or exe}] Skipped – no EXE set")
            return None
        if not proton:
            entry['status_var'].set("Error")
            self.log(f"[{label or exe}] No Proton selected")
            return None

        cmd = [proton['proton_script'], 'run', exe]
        entry['status_var'].set("Running…")
        tag = label or os.path.basename(exe)
        self.log(f"\n[{tag}] Starting with {proton['name']}")
        self.log(f"  EXE   : {exe}")
        self.log(f"  Prefix: {self.selected_game['prefix_path']}")

        try:
            proc = subprocess.Popen(
                cmd, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                universal_newlines=True, bufsize=1)

            for line in proc.stdout:
                self.log(f"  [{tag}] {line.rstrip()}")

            proc.wait()
            code = proc.returncode
            entry['status_var'].set("Done ✓" if code == 0 else f"Exit {code}")
            self.log(f"[{tag}] Finished – exit code {code}")
            return code
        except Exception as e:
            entry['status_var'].set("Error")
            self.log(f"[{tag}] Error: {e}")
            return None

    def run_all_sequential(self):
        if not self.app_entries:
            return

        def worker():
            env = self._build_env()
            for i, entry in enumerate(self.app_entries, 1):
                label = f"App {i}"
                self._launch_one(entry, env, label=label)
            self.log("\n=== All apps finished (sequential) ===")
            self.send_notification("BlueRunner", "All sequential tasks completed!")

        threading.Thread(target=worker, daemon=True).start()

    def run_all_parallel(self):
        if not self.app_entries:
            return

        env = self._build_env()
        threads = []
        for i, entry in enumerate(self.app_entries, 1):
            t = threading.Thread(
                target=self._launch_one,
                args=(entry, env),
                kwargs={'label': f"App {i}"},
                daemon=True)
            threads.append(t)

        def watch():
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.log("\n=== All apps finished (parallel) ===")
            self.send_notification("BlueRunner", "All parallel tasks completed!")

        threading.Thread(target=watch, daemon=True).start()

    def log(self, message):
        self.output_text.insert(tk.END, message + "\n")
        self.output_text.see(tk.END)
        self.root.update_idletasks()


def main():
    root = tk.Tk()
    app = ProtonSelectorApp(root)
    try:
        root.iconbitmap(default='icon.ico')
    except Exception:
        pass
    root.mainloop()


if __name__ == "__main__":
    main()
