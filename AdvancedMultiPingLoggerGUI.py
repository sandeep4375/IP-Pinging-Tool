import os
import subprocess
import threading
import datetime
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import winsound

import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt


# ---------------- THEME ----------------
themes = {
    "light": {
        "bg": "white",
        "fg": "#000000",
        "header_bg": "#0078D7",
        "header_fg": "white",
        "frame_bg": "white",
        "text_bg": "#F4F4F4",
        "text_fg": "#000000",
        "accent": "#0078D7"
    },
    "dark": {
        "bg": "#121212",
        "fg": "#FFFFFF",
        "header_bg": "#1F1B24",
        "header_fg": "#FFFFFF",
        "frame_bg": "#1E1E1E",
        "text_bg": "#181818",
        "text_fg": "#FFFFFF",
        "accent": "#80CBC4"
    }
}
current_theme = "light"
def get_theme(): return themes[current_theme]


# ---------------- GLOBALS ----------------
selected_log_dir = ""
default_log_dir = os.path.join(os.path.expanduser("~"), "Documents", "PingLogs")
os.makedirs(default_log_dir, exist_ok=True)
ping_sessions = []
live_graph_started = False
ip_entries = []


# ---------------- UTILS ----------------
def safe_filename(text: str):
    return "".join([c if c.isalnum() else "_" for c in text])


def get_log_directory():
    return selected_log_dir if selected_log_dir else default_log_dir


def select_log_folder():
    global selected_log_dir
    folder = filedialog.askdirectory()
    if folder:
        selected_log_dir = folder
        folder_label.config(text=f"Saving To: {folder}")
    else:
        folder_label.config(text="Saving To: (Default Folder)")


def open_log_folder():
    try:
        os.startfile(get_log_directory())
    except:
        messagebox.showerror("Error", "Unable to open folder.")


# ---------------- LIVE GRAPH ----------------
class LiveGraphManager:
    def __init__(self):
        self.run = False
        self.fig = None
        self.ax = None
        self.colors = {}
        self.color_cycle = [
            "tab:blue", "tab:orange", "tab:green", "tab:red",
            "tab:purple", "tab:brown", "tab:pink", "tab:gray",
            "tab:olive", "tab:cyan"
        ]

    def start(self):
        if not self.fig:
            self.fig, self.ax = plt.subplots(figsize=(10, 4))
            plt.ion()
            self.fig.show()
        self.run = True

    def stop(self):
        self.run = False

    def update(self, sessions):
        if not self.run or not self.fig:
            return

        th = get_theme()
        self.ax.clear()
        self.fig.patch.set_facecolor(th["bg"])
        self.ax.set_title("Live Latency Graph (ms)", color=th["fg"], fontname="Times New Roman")
        self.ax.set_ylabel("Latency (ms)", color=th["fg"], fontname="Times New Roman")
        self.ax.set_xlabel("Ping Count", color=th["fg"], fontname="Times New Roman")

        for idx, s in enumerate(sessions):
            if not s.latencies:
                continue
            if s.ip not in self.colors:
                self.colors[s.ip] = self.color_cycle[idx % len(self.color_cycle)]
            x = list(range(1, len(s.latencies) + 1))
            y = s.latencies
            self.ax.plot(x, y, marker='o', linestyle='-', label=s.ip, color=self.colors[s.ip])

        self.ax.grid(True, linestyle="--", alpha=0.4)
        self.ax.legend(facecolor=th["bg"], labelcolor=th["fg"])
        self.ax.tick_params(colors=th["fg"])
        self.fig.canvas.draw()
        self.fig.canvas.flush_events()


live_graph = LiveGraphManager()
def schedule_live_graph():
    if live_graph.run:
        live_graph.update(ping_sessions)
        root.after(1000, schedule_live_graph)


# ---------------- PING SESSION ----------------
class PingSession:
    def __init__(self, ip: str, notebook: ttk.Notebook, interval: float):
        self.ip = ip
        self.interval = interval
        self.running = True
        self.total = 0
        self.replies = 0
        self.timeouts = 0
        self.latencies = []

        safe = safe_filename(ip)
        folder = get_log_directory()
        self.log_file = os.path.join(folder, f"{safe}.txt")
        self.graph_file = os.path.join(folder, f"{safe}.png")

        th = get_theme()
        self.tab = tk.Frame(notebook, bg=th["frame_bg"])
        notebook.add(self.tab, text=ip)

        self.stats = tk.Label(self.tab, text="Stats: --",
                              font=("Times New Roman", 12, "bold"),
                              fg=th["accent"], bg=th["frame_bg"])
        self.stats.pack(anchor="w")

        self.log = tk.Text(self.tab, height=22, width=90,
                           font=("Times New Roman", 10),
                           bg=th["text_bg"], fg=th["text_fg"])
        self.log.pack(fill="both", expand=True)
        self.log.tag_config("ok", foreground="green")
        self.log.tag_config("bad", foreground="red")

        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write("\n================================\n")
            f.write(f"Session started: {datetime.datetime.now()}\n")
            f.write("================================\n")

    def add_line(self, text, tag=None):
        self.log.insert(tk.END, text + "\n", tag)
        self.log.see(tk.END)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(text + "\n")

    def update_stats(self):
        avg = 0
        if self.replies > 0:
            vals = [x for x in self.latencies if x > 0]
            if vals:
                avg = sum(vals) / len(vals)
        self.stats.config(text=f"Total: {self.total}   Replies: {self.replies}   Timeouts: {self.timeouts}   Avg Latency: {avg:.2f}ms")

    def ping_loop(self):
        while self.running:
            out = subprocess.run(["ping", "-n", "1", self.ip], capture_output=True, text=True).stdout.splitlines()
            self.total += 1

            reply = [l for l in out if "reply from" in l.lower() and "time=" in l.lower()]
            timeout = [l for l in out if "request timed out" in l.lower()]

            if reply:
                line = reply[0]
                try:
                    ms = int("".join([c for c in line.lower().split("time=")[1] if c.isdigit()]))
                except:
                    ms = 0
                self.latencies.append(ms)
                self.replies += 1
                timestamp = datetime.datetime.now().strftime("[%Y-%m-%d %H:%M:%S] ")
                self.add_line(timestamp + line, "ok")
            elif timeout:
                self.latencies.append(0)
                self.timeouts += 1
                timestamp = datetime.datetime.now().strftime("[%Y-%m-%d %H:%M:%S] ")
                self.add_line(timestamp + "Request timed out.", "bad")

                winsound.Beep(1100, 200)
            else:
                self.latencies.append(0)
                self.timeouts += 1
                timestamp = datetime.datetime.now().strftime("[%Y-%m-%d %H:%M:%S] ")
                self.add_line(timestamp + "Request timed out.", "bad")

                winsound.Beep(1100, 200)

            self.update_stats()
            time.sleep(self.interval)

    def stop(self):
        self.running = False

    def save_graph(self):
        if not self.latencies:
            return
        th = get_theme()
        x = list(range(1, len(self.latencies) + 1))
        c = ["red" if v == 0 else "green" for v in self.latencies]

        fig, ax = plt.subplots(figsize=(11, 4))
        fig.patch.set_facecolor(th["bg"])
        ax.scatter(x, self.latencies, c=c)
        ax.plot(x, self.latencies, color=th["accent"])
        ax.set_title(f"Latency Graph – {self.ip}", color=th["fg"], fontname="Times New Roman")
        ax.set_xlabel("Ping Count", color=th["fg"], fontname="Times New Roman")
        ax.set_ylabel("Latency (ms)", color=th["fg"], fontname="Times New Roman")
        ax.grid(True, linestyle="--", alpha=0.5)
        ax.tick_params(colors=th["fg"])
        plt.tight_layout()
        fig.savefig(self.graph_file)
        plt.close(fig)
        os.startfile(self.graph_file)


# ---------------- IP ROWS ----------------
def add_ip_row(default=""):
    th = get_theme()
    frame = tk.Frame(ip_rows_frame, bg=th["frame_bg"])
    entry = tk.Entry(frame, width=45, font=("Times New Roman", 11))
    entry.insert(0, default)
    entry.pack(side="left")
    btn = tk.Button(frame, text="✖", command=lambda: remove_row(frame, entry),
                    font=("Times New Roman", 11), fg="red", bg=th["frame_bg"], bd=0)
    btn.pack(side="left")
    frame.pack(anchor="w")
    ip_entries.append(entry)


def remove_row(frame, entry):
    if entry in ip_entries:
        ip_entries.remove(entry)
    frame.destroy()


# ---------------- BUTTON STYLING ----------------
def style_button(btn, normal, hover):
    btn.config(bg=normal, fg="white", font=("Times New Roman", 12, "bold"),
               relief="flat", bd=0)
    def on(e): btn.config(bg=hover)
    def off(e): btn.config(bg=normal)
    btn.bind("<Enter>", on)
    btn.bind("<Leave>", off)


# ---------------- THEME HANDLING ----------------
def set_theme(name):
    global current_theme
    current_theme = name
    apply_theme()


def apply_theme():
    th = get_theme()
    root.configure(bg=th["bg"])
    header_canvas.config(bg=th["header_bg"])
    header_canvas.delete("all")
    header_canvas.create_text(475, 30, text="Multi-IP Advanced Ping Logger",
                              fill=th["header_fg"], font=("Times New Roman", 22, "bold"))

    ip_rows_frame.config(bg=th["frame_bg"])
    controls_frame.config(bg=th["frame_bg"])
    folder_label.config(bg=th["bg"], fg=th["accent"])
    btn_frame.config(bg=th["bg"])
    for s in ping_sessions:
        s.tab.config(bg=th["frame_bg"])
        s.log.config(bg=th["text_bg"], fg=th["text_fg"])
        s.stats.config(bg=th["frame_bg"], fg=th["accent"])


# ---------------- START & STOP ----------------
def start_ping():
    global live_graph_started
    ping_sessions.clear()
    for tab in notebook.tabs():
        notebook.forget(tab)

    try:
        interval = float(interval_entry.get())
    except:
        messagebox.showerror("Error", "Enter valid interval.")
        return

    ips = [e.get().strip() for e in ip_entries if e.get().strip()]
    if not ips:
        messagebox.showerror("Error", "Add at least one IP.")
        return

    for ip in ips:
        s = PingSession(ip, notebook, interval)
        ping_sessions.append(s)
        threading.Thread(target=s.ping_loop, daemon=True).start()

    live_graph.start()
    if not live_graph_started:
        live_graph_started = True
        schedule_live_graph()


def stop_ping():
    live_graph.stop()
    for s in ping_sessions:
        s.stop()
    time.sleep(0.4)
    for s in ping_sessions:
        s.save_graph()


# ---------------- GUI ----------------
root = tk.Tk()
root.geometry("940x720")
root.title("Multi-IP Advanced Ping Logger")
root.configure(bg=get_theme()["bg"])

# MENU
menu = tk.Menu(root)
theme_menu = tk.Menu(menu, tearoff=0)
theme_menu.add_radiobutton(label="Light", command=lambda: set_theme("light"))
theme_menu.add_radiobutton(label="Dark", command=lambda: set_theme("dark"))
menu.add_cascade(label="Settings", menu=theme_menu)
root.config(menu=menu)

# HEADER
header_canvas = tk.Canvas(root, height=60, bg=get_theme()["header_bg"], highlightthickness=0)
header_canvas.pack(fill="x")
header_canvas.create_text(475, 30, text="Multi-IP Advanced Ping Logger",
                          fill=get_theme()["header_fg"], font=("Times New Roman", 22, "bold"))

# IP rows
ip_rows_frame = tk.LabelFrame(root, text="IP Address List",
                              font=("Times New Roman", 12, "bold"),
                              bg=get_theme()["frame_bg"])
ip_rows_frame.pack(fill="x", padx=10, pady=6)

add_ip_row("8.8.8.8")
add_ip_row("1.1.1.1")

add_btn = tk.Button(root, text="+ Add More IP", command=add_ip_row)
style_button(add_btn, "#9E9E9E", "#BDBDBD")
add_btn.pack(pady=3)

# Controls
controls_frame = tk.Frame(root, bg=get_theme()["frame_bg"])
controls_frame.pack(fill="x", padx=10, pady=6)

tk.Label(controls_frame, text="Interval (sec):",
         font=("Times New Roman", 12, "bold"),
         bg=get_theme()["frame_bg"], fg=get_theme()["fg"]).grid(row=0, column=0)

interval_entry = tk.Entry(controls_frame, width=8, font=("Times New Roman", 12))
interval_entry.insert(0, "1")
interval_entry.grid(row=0, column=1, padx=5)

btn_select = tk.Button(controls_frame, text="Select Log Save Folder", command=select_log_folder)
style_button(btn_select, "#9C27B0", "#BA68C8")
btn_select.grid(row=0, column=2, padx=10)

btn_open = tk.Button(controls_frame, text="Open Folder", command=open_log_folder)
style_button(btn_open, "#1565C0", "#1E88E5")
btn_open.grid(row=0, column=3)

folder_label = tk.Label(root, text="Saving To: (Default Folder)",
                        fg=get_theme()["accent"], bg=get_theme()["bg"],
                        font=("Times New Roman", 11, "bold"))
folder_label.pack(pady=2)

# Start & Stop
btn_frame = tk.Frame(root, bg=get_theme()["bg"])
btn_frame.pack(pady=6)

start_btn = tk.Button(btn_frame, text="START PINGING", command=start_ping, width=18)
style_button(start_btn, "#2E7D32", "#43A047")
start_btn.pack(side="left", padx=8)

stop_btn = tk.Button(btn_frame, text="STOP & SAVE", command=stop_ping, width=18)
style_button(stop_btn, "#D32F2F", "#E53935")
stop_btn.pack(side="left", padx=8)

# Notebook
notebook = ttk.Notebook(root)
notebook.pack(expand=True, fill="both", padx=10, pady=10)

apply_theme()
root.mainloop()
