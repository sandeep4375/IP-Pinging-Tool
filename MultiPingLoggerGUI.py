import os
import subprocess
import threading
import datetime
import time
import tkinter as tk
from tkinter import messagebox, filedialog
from tkinter import ttk
import winsound
import matplotlib.pyplot as plt

# ---------------- GLOBALS ----------------
selected_log_dir = ""   # User-chosen folder (optional)
default_log_dir = os.path.join(os.path.expanduser("~"), "Documents", "PingLogs")
os.makedirs(default_log_dir, exist_ok=True)

ping_sessions = []      # List of PingSession objects
ping_threads = []       # List of threads
ip_rows = []            # List of IP row widgets (entry + remove button)

# ---------------- HELPERS ----------------
def safe_filename(text: str) -> str:
    return "".join([c if c.isalnum() else "_" for c in text])


def get_log_directory() -> str:
    """Return user-selected folder or default folder."""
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
    folder = get_log_directory()
    try:
        os.startfile(folder)
    except Exception as e:
        messagebox.showerror("Error", f"Could not open log folder:\n{e}")


# ---------------- PING SESSION CLASS ----------------
class PingSession:
    def __init__(self, ip: str, notebook: ttk.Notebook, interval: float):
        self.ip = ip.strip()
        self.interval = interval
        self.success_count = 0
        self.fail_count = 0
        self.total_count = 0
        self.time_stamps = []
        self.status_points = []  # 1 = success, 0 = fail
        self.running = True
        self.log_file = ""

        # Prepare log file
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        safe_ip = safe_filename(self.ip)
        folder = get_log_directory()
        os.makedirs(folder, exist_ok=True)
        self.log_file = os.path.join(folder, f"PingLog_{safe_ip}_{timestamp}.txt")

        # Create tab in Notebook
        self.tab_frame = tk.Frame(notebook)
        notebook.add(self.tab_frame, text=self.ip)

        self.stats_label = tk.Label(self.tab_frame, text="Stats: --",
                                    font=("Arial", 10), fg="darkblue")
        self.stats_label.pack(pady=3, anchor="w")

        self.log_text = tk.Text(self.tab_frame, height=20, width=90)
        self.log_text.pack(fill="both", expand=True)

        # Header in file
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(f"Ping Log Started for {self.ip} at {timestamp}\n")
            f.write("-" * 60 + "\n")

        self.log_text.insert(tk.END, f"Log File: {self.log_file}\n\n")
        self.log_text.see(tk.END)

    def log_line(self, text: str):
        """Write a line to this session's log file and GUI text box."""
        self.log_text.insert(tk.END, text)
        self.log_text.see(tk.END)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(text)

    def update_stats_label(self):
        if self.total_count == 0:
            self.stats_label.config(text="Stats: --")
            return
        uptime = (self.success_count / self.total_count) * 100
        packet_loss = (self.fail_count / self.total_count) * 100
        self.stats_label.config(
            text=f"Uptime: {uptime:.2f}% | Fail: {packet_loss:.2f}%"
        )

    def ping_loop(self):
        """Run in a dedicated thread for this IP."""
        while self.running:
            try:
                result = subprocess.run(
                    ["ping", "-n", "1", self.ip],
                    capture_output=True,
                    text=True
                )
            except Exception as e:
                now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                err_line = f"[{now}] ERROR running ping: {e}\n"
                self.log_line(err_line)
                break

            now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.total_count += 1

            out = result.stdout.lower()
            is_success = (
                ("reply from" in out) and
                ("request timed out" not in out) and
                ("destination host unreachable" not in out) and
                ("general failure" not in out)
            )

            if is_success:
                self.success_count += 1
                status = "SUCCESS - Reply Received"
                self.status_points.append(1)
            else:
                self.fail_count += 1
                status = "FAILED - No Reply"
                self.status_points.append(0)
                try:
                    winsound.Beep(1000, 200)
                except RuntimeError:
                    pass

            self.time_stamps.append(now)
            line = f"[{now}] {status}\n"
            self.log_line(line)
            self.update_stats_label()

            # sleep interval
            time.sleep(self.interval)

    def stop(self):
        self.running = False

    def generate_summary_and_graph(self):
        if self.total_count == 0:
            return

        uptime = (self.success_count / self.total_count) * 100
        downtime = (self.fail_count / self.total_count) * 100

        summary = (
            "\n----- SUMMARY -----\n"
            f"Total Pings: {self.total_count}\n"
            f"Success: {self.success_count}\n"
            f"Failed: {self.fail_count}\n"
            f"Uptime: {uptime:.2f}%\n"
            f"Downtime: {downtime:.2f}%\n"
            "-------------------\n"
        )

        self.log_line(summary)

        # Graph
        if not self.status_points:
            return

        graph_file = self.log_file.replace(".txt", ".png")
        colors = ["green" if s == 1 else "red" for s in self.status_points]
        x_vals = list(range(1, len(self.status_points) + 1))

        plt.figure(figsize=(12, 4))
        plt.scatter(x_vals, self.status_points, c=colors)
        plt.plot(x_vals, self.status_points, linewidth=0.7, alpha=0.6)
        plt.title(f"Ping Status Graph ({self.ip})")
        plt.xlabel("Ping Number")
        plt.ylabel("Status (1 = Success, 0 = Fail)")
        plt.yticks([0, 1], ["Fail", "Success"])
        plt.grid(True, linestyle="--", alpha=0.4)
        plt.tight_layout()
        plt.savefig(graph_file)
        plt.close()

        self.log_line(f"Graph saved: {graph_file}\n")
        try:
            os.startfile(graph_file)
        except Exception:
            pass


# ---------------- IP ROW MANAGEMENT ----------------
def add_ip_row(default_ip: str = ""):
    row_frame = tk.Frame(ip_rows_frame)
    entry = tk.Entry(row_frame, width=40)
    entry.pack(side="left", padx=3, pady=2)
    if default_ip:
        entry.insert(0, default_ip)

    def remove_this_row():
        ip_rows.remove(row_data)
        row_frame.destroy()

    remove_btn = tk.Button(row_frame, text="×", command=remove_this_row, fg="red")
    remove_btn.pack(side="left", padx=3)

    row_frame.pack(anchor="w")
    row_data = {"frame": row_frame, "entry": entry, "button": remove_btn}
    ip_rows.append(row_data)


# ---------------- CONTROL FUNCTIONS ----------------
def start_ping_all():
    global ping_sessions, ping_threads
    # If already running, block
    if any(s.running for s in ping_sessions):
        messagebox.showwarning("Warning", "Pinging already in progress. Stop first.")
        return

    # Clear old sessions + tabs
    ping_sessions = []
    ping_threads = []
    for tab in notebook.tabs():
        notebook.forget(tab)

    # Get interval
    try:
        interval = float(interval_entry.get())
        if interval <= 0:
            raise ValueError
    except ValueError:
        messagebox.showerror("Error", "Enter a valid positive ping interval (seconds).")
        return

    # Collect IPs from rows
    ips = []
    for row in ip_rows:
        ip = row["entry"].get().strip()
        if ip:
            ips.append(ip)

    if not ips:
        messagebox.showerror("Error", "Please enter at least one IP / Domain.")
        return

    # Create PingSession per IP
    for ip in ips:
        session = PingSession(ip, notebook, interval)
        ping_sessions.append(session)
        t = threading.Thread(target=session.ping_loop, daemon=True)
        ping_threads.append(t)
        t.start()


def stop_ping_all():
    # Signal all sessions to stop
    for session in ping_sessions:
        session.stop()

    # Allow threads to exit
    time.sleep(0.5)

    # Generate summary & graph per session
    for session in ping_sessions:
        session.generate_summary_and_graph()


# ---------------- GUI SETUP ----------------
root = tk.Tk()
root.title("Advanced Multi-IP Ping Logger")
root.geometry("900x650")

# IP rows area
ip_rows_frame = tk.LabelFrame(root, text="IP / Domain List")
ip_rows_frame.pack(fill="x", padx=10, pady=5)

add_ip_row("8.8.8.8")      # one default row
add_ip_row("1.1.1.1")      # second example row

add_btn = tk.Button(root, text="+ Add More IP", command=lambda: add_ip_row(""),
                    bg="lightgray")
add_btn.pack(pady=3)

# Interval + folder controls
controls_frame = tk.Frame(root)
controls_frame.pack(fill="x", padx=10, pady=5)

tk.Label(controls_frame, text="Ping Interval (seconds):").grid(row=0, column=0, sticky="w")
interval_entry = tk.Entry(controls_frame, width=8)
interval_entry.insert(0, "1")
interval_entry.grid(row=0, column=1, sticky="w", padx=5)

select_folder_btn = tk.Button(
    controls_frame, text="Select Log Save Folder", command=select_log_folder,
    bg="purple", fg="white", width=20
)
select_folder_btn.grid(row=0, column=2, padx=10)

open_folder_btn = tk.Button(
    controls_frame, text="Open Log Folder", command=open_log_folder,
    bg="blue", fg="white", width=16
)
open_folder_btn.grid(row=0, column=3, padx=5)

folder_label = tk.Label(root, text="Saving To: (Default Folder)", fg="darkblue")
folder_label.pack(pady=2)

# Start/Stop buttons
btn_frame = tk.Frame(root)
btn_frame.pack(pady=5)

start_btn = tk.Button(btn_frame, text="Start Ping All", command=start_ping_all,
                      bg="green", fg="white", width=18)
start_btn.pack(side="left", padx=8)

stop_btn = tk.Button(btn_frame, text="Stop & Save Summary", command=stop_ping_all,
                     bg="red", fg="white", width=18)
stop_btn.pack(side="left", padx=8)

# Notebook for per-IP logs
notebook = ttk.Notebook(root)
notebook.pack(fill="both", expand=True, padx=10, pady=10)

root.mainloop()
