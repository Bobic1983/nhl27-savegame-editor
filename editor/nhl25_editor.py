"""German desktop UI for the copy-only NHL 25 save editor (Python/Tk)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from nhl25_editor_core import EditorDocument, FIELDS, FIELD_MAP
from nhl27_i18n import PlainVar


class EditorApp:
    def __init__(self, root):
        self.root = root
        self.document = None
        self.current = None
        self.busy = False
        self.events = queue.Queue()
        self.variables = {}
        self.inputs = {}
        self.combo_values = {}
        self.form_baseline = {}
        self.source_text = tk.StringVar(value="Noch keine Datei geöffnet")
        self.status = tk.StringVar(value="DATA oder ein Save-ZIP öffnen, um zu beginnen.")
        self.counter = tk.StringVar(value="0 Spieler")
        self.change_count = tk.StringVar(value="Keine Änderungen")
        root.title("NHL 25 • Savegame Editor")
        root.geometry("1320x860")
        root.minsize(1100, 780)
        root.configure(bg="#13283a")
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TFrame", background="#13283a")
        style.configure("TLabel", background="#13283a", foreground="#243449", font=("Bahnschrift", 10))
        style.configure("TButton", font=("Bahnschrift", 10), padding=(12, 7))
        style.configure("Accent.TButton", background="#007c80", foreground="white")
        style.map("Accent.TButton", background=[("active", "#00666a"), ("disabled", "#a9b8bd")])
        style.configure("Treeview", rowheight=29, font=("Bahnschrift", 10), background="white", fieldbackground="white")
        style.configure("Treeview.Heading", font=("Bahnschrift", 10, "bold"), padding=6)
        style.map("Treeview", background=[("selected", "#d2eeed")], foreground=[("selected", "#123d41")])
        style.configure("TNotebook.Tab", padding=(16, 10), font=("Bahnschrift", 10))
        header = tk.Frame(root, bg="#0b1b29", padx=22, pady=15)
        header.pack(fill="x")
        tk.Label(header, text="NHL 25", fg="#7ce0d4", bg="#0b1b29", font=("Bahnschrift", 11, "bold")).pack(anchor="w")
        tk.Label(header, text="Savegame Editor", fg="white", bg="#0b1b29", font=("Bahnschrift", 23, "bold")).pack(anchor="w")
        tk.Label(header, text="Spieler bearbeiten · Änderungen prüfen · Als neue DATA exportieren", fg="#bdcedd", bg="#0b1b29", font=("Bahnschrift", 10)).pack(anchor="w", pady=(3, 0))
        toolbar = ttk.Frame(root, padding=(18, 12))
        toolbar.pack(fill="x")
        self.open_button = ttk.Button(toolbar, text="Datei öffnen …", command=self.open_file)
        self.open_button.pack(side="left")
        self.export_button = ttk.Button(toolbar, text="Neue DATA exportieren …", command=self.export, style="Accent.TButton")
        self.export_button.pack(side="right")
        self.source_label = ttk.Label(toolbar, textvariable=self.source_text, wraplength=720)
        self.source_label.pack(side="left", padx=15)
        body = ttk.Panedwindow(root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=18)
        left = ttk.Frame(body, padding=(0, 0, 14, 0))
        right = ttk.Frame(body)
        body.add(left, weight=0)        # the list keeps its width, a wider window is for the card (user 01.01.2027)
        body.add(right, weight=1)
        ttk.Label(left, text="SPIELER SUCHEN", font=("Bahnschrift", 10, "bold")).pack(anchor="w", pady=(0, 7))
        self.search = tk.StringVar()
        self.search_entry = ttk.Entry(left, textvariable=self.search, font=("Bahnschrift", 11))
        self.search_entry.pack(fill="x", pady=(0, 8))
        self.search.trace_add("write", self.filter_players)
        table_frame = ttk.Frame(left)
        table_frame.pack(fill="both", expand=True)
        self.players = ttk.Treeview(table_frame, columns=("name", "ovr", "term"), show="headings", selectmode="browse")
        for key, title, width in (("name", "Spieler", 245), ("ovr", "GES", 48), ("term", "Jahre", 55)):
            self.players.heading(key, text=title)
            self.players.column(key, width=width, minwidth=40, stretch=key == "name")
        self.players.pack(side="left", fill="both", expand=True)
        bar = ttk.Scrollbar(table_frame, orient="vertical", command=self.players.yview)
        # Reserve space before the wide table consumes the available pane width.
        bar.pack(side="right", fill="y", before=self.players)
        self.player_scrollbar = bar
        self.players.configure(yscrollcommand=bar.set)
        self.players.bind("<<TreeviewSelect>>", self.select_player)
        ttk.Label(left, textvariable=self.counter).pack(anchor="w", pady=7)
        self.player_title = ttk.Label(right, text="Spieler auswählen", font=("Bahnschrift", 18, "bold"))
        self.player_title.pack(anchor="w", pady=(0, 4))
        self.player_details = ttk.Label(right, text="Die geladenen Dateien bleiben unverändert, gespeichert wird in einen neuen Ordner.", wraplength=720)
        self.player_details.pack(anchor="w", pady=(0, 10))
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        for group in ("Stammdaten", "Vertrag", "Attribute"):
            page = ttk.Frame(self.tabs)
            self.tabs.add(page, text=group)
            canvas = tk.Canvas(page, bg="#13283a", highlightthickness=0)
            scrollbar = ttk.Scrollbar(page, orient="vertical", command=canvas.yview)
            scrollbar.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            canvas.configure(yscrollcommand=scrollbar.set)
            tab = ttk.Frame(canvas, padding=16)
            window = canvas.create_window((0, 0), window=tab, anchor="nw")
            tab.bind("<Configure>", lambda event, c=canvas: c.configure(scrollregion=c.bbox("all")))
            canvas.bind("<Configure>", lambda event, c=canvas, w=window: c.itemconfigure(w, width=event.width))
            fields = [f for f in FIELDS if f.group == group]
            for index, field in enumerate(fields):
                col = (index // 13) * 2 if group == "Attribute" else 0
                row = index % 13 if group == "Attribute" else index
                ttk.Label(tab, text=field.label).grid(row=row, column=col, sticky="w", padx=(0, 8), pady=5)
                variable = PlainVar() if field.kind == "name" else tk.StringVar()
                self.variables[field.key] = variable
                if field.choices is not None:
                    widget = ttk.Combobox(tab, textvariable=variable, state="readonly", width=37)
                else:
                    widget = ttk.Entry(tab, textvariable=variable, width=12 if group == "Attribute" else 30)
                widget.grid(row=row, column=col+1, sticky="ew", padx=(0, 15), pady=5)
                self.inputs[field.key] = widget
            tab.columnconfigure(1, weight=1)
            if group == "Attribute":
                tab.columnconfigure(3, weight=1)
                ttk.Button(tab, text="Alle Attribute auf 99", command=self.all_99).grid(row=14, column=0, columnspan=4, sticky="w", pady=(15, 0))
            elif group == "Vertrag":
                ttk.Label(tab, text="Gehalt als ganzen Betrag eingeben, z. B. 3.000.000.\nSchrittweite: 5.000. Restlaufzeit: 0–8 Jahre.\n\nGehalt, Laufzeit und 2-Way wurden gemeinsam im Spiel getestet.\nWaiver und Verfügbarkeit sind noch nicht zugeordnet.", wraplength=600).grid(row=5, column=0, columnspan=2, sticky="w", pady=22)
            else:
                ttk.Label(tab, text="Ab 27 Jahren kann die Präzision als Exakt erscheinen.\nSpielertyp 4 hängt vom Positionskontext ab.\nNur Franchise und Elite sind als Potential-Edits bestätigt.\nUnbekannte bestehende Werte bleiben erhalten; Draftposition bis 255.", wraplength=650, font=("Bahnschrift", 9)).grid(row=12, column=0, columnspan=2, sticky="w", pady=(12, 0))
        review = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(review, text="Änderungen")
        self.review = ttk.Treeview(review, columns=("player", "field", "before", "after"), show="headings")
        for key, title, width in (("player", "Spieler", 180), ("field", "Feld", 160), ("before", "Vorher", 110), ("after", "Nachher", 110)):
            self.review.heading(key, text=title)
            self.review.column(key, width=width, minwidth=70)
        review_vertical = ttk.Scrollbar(review, orient="vertical", command=self.review.yview)
        review_vertical.pack(side="right", fill="y")
        self.review.configure(yscrollcommand=review_vertical.set)
        self.review.pack(fill="both", expand=True)
        review_bar = ttk.Scrollbar(review, orient="horizontal", command=self.review.xview)
        review_bar.pack(fill="x")
        self.review.configure(xscrollcommand=review_bar.set)
        ttk.Label(review, text="Neue Eingaben zuerst vormerken. Export berücksichtigt alle vorgemerkten Spieler.", wraplength=620).pack(anchor="w", pady=10)
        actions = ttk.Frame(right, padding=(0, 12))
        actions.pack(fill="x")
        self.stage_button = ttk.Button(actions, text="Änderungen vormerken", command=self.stage)
        self.stage_button.pack(side="left")
        self.reset_button = ttk.Button(actions, text="Spieler zurücksetzen", command=self.reset_player)
        self.reset_button.pack(side="left", padx=8)
        ttk.Label(actions, textvariable=self.change_count).pack(side="right")
        footer = ttk.Frame(root, padding=(18, 8, 18, 12))
        footer.pack(fill="x")
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=110)
        self.progress.pack(side="right", padx=(10, 0))
        ttk.Label(footer, textvariable=self.status, wraplength=1050).pack(side="left")
        self.set_busy(False)
        self.root.after(100, self.poll)

    def set_busy(self, busy):
        self.busy = busy
        for button in (self.open_button, self.export_button, self.stage_button, self.reset_button):
            button.configure(state="disabled" if busy else "normal")
        self.export_button.configure(state="normal" if not busy and self.document else "disabled")
        for key, widget in self.inputs.items():
            widget.configure(state="disabled" if busy or self.current is None else "readonly" if FIELD_MAP[key].choices is not None else "normal")
        self.search_entry.configure(state="disabled" if busy else "normal")
        if busy:
            self.progress.start(12)
        else:
            self.progress.stop()

    def work(self, task, done):
        self.set_busy(True)
        def run():
            try:
                self.events.put(("done", done, task()))
            except Exception as error:
                self.events.put(("error", str(error)))
        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        # Always reschedule: an exception in a result handler used to end this loop silently (pythonw has no
        # console), leaving every later task – e.g. an export that was already written – stuck as "busy".
        try:
            while True:
                event = self.events.get_nowait()
                try:
                    if event[0] == "status":
                        self.status.set(event[1])
                    elif event[0] == "error":
                        self.set_busy(False)
                        self.status.set("Vorgang abgebrochen. Keine erfolgreiche Ausgabe erstellt.")
                        messagebox.showerror("Vorgang fehlgeschlagen", event[1], parent=self.root)
                    else:
                        self.set_busy(False)
                        event[1](event[2])
                except Exception as error:
                    self.busy = False
                    try:
                        self.set_busy(False)
                    except Exception:
                        pass
                    self.status.set(f"Fehler in der Anzeige: {error}")
                    messagebox.showerror("Anzeigefehler", f"{type(error).__name__}: {error}", parent=self.root)
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self.poll)

    def open_file(self):
        if self.busy:
            return
        if self.document:
            if not self.stage():
                return
            if self.document.pending and not messagebox.askyesno("Andere Datei öffnen", "Vorgemerkte Änderungen verwerfen und eine andere Datei öffnen?", parent=self.root):
                return
        path = filedialog.askopenfilename(title="NHL 25 DATA oder Save-ZIP öffnen", filetypes=[("DATA und ZIP", "DATA *.zip"), ("Alle Dateien", "*")])
        if path:
            self.status.set("Datei wird dekodiert und Spielerliste geladen …")
            self.work(lambda: EditorDocument(Path(path)), self.loaded)

    def loaded(self, document):
        self.document = document
        self.current = None
        self.form_baseline = {}
        self.source_text.set(str(document.source))
        self.search.set("")
        self.filter_players()
        self.refresh_review()
        self.status.set(f"{len(document.players):,} Spieler geladen. Quelle bleibt unverändert.")
        items = self.players.get_children()
        if items:
            self.players.selection_set(items[0])
        self.set_busy(False)

    def filter_players(self, *_):
        if not self.document or self.busy:
            return
        if not self.stage():
            return
        query = self.search.get().casefold().split()
        self.players.delete(*self.players.get_children())
        count = 0
        for offset, player in sorted(self.document.players.items(), key=lambda item: (item[1].last_name.casefold(), item[1].first_name.casefold())):
            values = self.document.values(offset)
            name = f"{values['first_name']} {values['last_name']}"
            if all(word in name.casefold() for word in query):
                self.players.insert("", "end", iid=str(offset), values=(name + (" *" if any(p == offset for p, _ in self.document.pending) else ""), values["active_overall"], values["term"]))
                count += 1
        self.counter.set(f"{count} / {len(self.document.players)} Spieler")
        if self.current is not None and self.players.exists(str(self.current)):
            self.players.selection_set(str(self.current))

    def select_player(self, _=None):
        if self.busy or not self.document or not self.players.selection():
            return
        offset = int(self.players.selection()[0])
        if offset == self.current:
            return
        if not self.stage():
            if self.current is not None and self.players.exists(str(self.current)):
                self.players.selection_set(str(self.current))
            return
        self.current = offset
        self.populate()

    def populate(self):
        values = self.document.values(self.current)
        self.player_title.configure(text=f"{values['first_name']} {values['last_name']}")
        s, p = self.document.stream, self.current
        self.player_details.configure(text=f"Geburtstag: {s[p+0x12A]+1:02d}.{s[p+0x12B]+1:02d}.{values['birth_year']}  ·  GES {values['active_overall']}  ·  Quelle: {self.document.players[p].city}")
        for field in FIELDS:
            value = values[field.key]
            if field.choices is not None:
                options = {f"{label} [{raw}]": raw for raw, label in field.choices.items()}
                if value not in options.values():
                    options[f"Unbekannt [{value}] – unverändert erhalten"] = value
                self.combo_values[field.key] = options
                self.inputs[field.key].configure(values=list(options))
                shown = next(label for label, raw in options.items() if raw == value)
            elif field.kind == "salary":
                shown = f"{value:,}".replace(",", ".")
            elif field.key == "draft_year" and value == 2155:
                shown = "Keine Angabe"
            else:
                shown = str(value)
            self.variables[field.key].set(shown)
        self.form_baseline = {key: variable.get() for key, variable in self.variables.items()}
        self.set_busy(False)

    def stage(self):
        if not self.document or self.current is None:
            return True
        changed = {key: variable.get() for key, variable in self.variables.items() if variable.get() != self.form_baseline.get(key)}
        if not changed:
            return True
        try:
            values = {}
            for key, text in changed.items():
                field = FIELD_MAP[key]
                if field.choices is not None:
                    values[key] = self.combo_values[key][text]
                elif field.kind == "name":
                    values[key] = text.strip()
                else:
                    try:
                        values[key] = int(text.replace(".", "").replace(" ", "") if field.kind == "salary" else text)
                    except ValueError:
                        raise ValueError(f"{field.label}: Bitte eine ganze Zahl eingeben.") from None
            self.document.stage(self.current, values)
        except (ValueError, KeyError) as error:
            messagebox.showerror("Eingabe prüfen", str(error), parent=self.root)
            return False
        self.form_baseline = {key: variable.get() for key, variable in self.variables.items()}
        self.refresh_review()
        if self.players.exists(str(self.current)):
            values = self.document.values(self.current)
            marker = " *" if any(offset == self.current for offset, _ in self.document.pending) else ""
            self.players.item(str(self.current), values=(f"{values['first_name']} {values['last_name']}{marker}", values['active_overall'], values['term']))
        self.status.set("Änderungen vorgemerkt. Quelle unverändert; Export erstellt eine neue DATA.")
        return True

    def refresh_review(self):
        self.review.delete(*self.review.get_children())
        changes = self.document.changes() if self.document else []
        for change in changes:
            field = FIELD_MAP[change['field']]
            def display(value):
                return field.choices.get(value, f"Rohwert {value}") if field.choices else f"{value:,}".replace(",", ".") if field.kind == "salary" else value
            self.review.insert("", "end", values=(change['player'], change['label'], display(change['before']), display(change['after'])))
        self.change_count.set(f"{len(changes)} Felder · {len({c['record_offset'] for c in changes})} Spieler")

    def all_99(self):
        if self.busy or self.current is None:
            return
        for field in FIELDS:
            if field.group == "Attribute":
                self.variables[field.key].set("99")

    def reset_player(self):
        if self.busy or self.current is None:
            return
        self.document.pending = {key: value for key, value in self.document.pending.items() if key[0] != self.current}
        self.populate()
        self.refresh_review()
        self.filter_players()
        self.status.set("Änderungen für diesen Spieler zurückgesetzt.")

    def export(self):
        if self.busy or not self.document or not self.stage():
            return
        if not self.document.pending:
            messagebox.showinfo("Keine Änderungen", "Zuerst mindestens ein Feld ändern.", parent=self.root)
            return
        self.tabs.select(3)
        path = filedialog.asksaveasfilename(title="Neuen Ausgabeordner benennen (wird erstellt)", initialdir=str(self.document.source.parent), initialfile=f"NHL25-Edit-{datetime.now():%Y%m%d-%H%M%S}", filetypes=[("Ausgabeordner", "*")], confirmoverwrite=False)
        if not path:
            return
        if Path(path).exists():
            messagebox.showerror("Ordner existiert", "Bitte einen neuen Ordnernamen wählen.", parent=self.root)
            return
        self.status.set("Export wird vorbereitet …")
        document = self.document
        self.work(lambda: document.export(Path(path), lambda msg: self.events.put(("status", msg))), self.exported)

    def exported(self, result):
        path, report = result
        self.status.set(f"Export geprüft: {path}")
        messagebox.showinfo("DATA erfolgreich erstellt", f"{path}\n\n{sum(report['decoded_byte_differences_per_stream'])} geänderte Bytes; alle zehn Streams geprüft.\n\nOriginal sichern. DATA in denselben Franchise-Slot einsetzen, aus dem die Quelle stammt, sauber unmounten und im Spiel prüfen.\n\nPrüfbericht liegt neben DATA.", parent=self.root)

    def close(self):
        if self.busy:
            messagebox.showinfo("Vorgang läuft", "Bitte den laufenden Vorgang abwarten.", parent=self.root)
            return
        unsaved_form = any(variable.get() != self.form_baseline.get(key, "") for key, variable in self.variables.items())
        if (self.document and self.document.pending) or unsaved_form:
            if not messagebox.askyesno("Editor schließen", "Editor schließen? Vorgemerkte Änderungen gehen verloren. Bereits exportierte Dateien bleiben erhalten.", parent=self.root):
                return
        self.root.destroy()


def main():
    root = tk.Tk()
    EditorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
