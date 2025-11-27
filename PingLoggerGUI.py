import os
import subprocess
import threading
import datetime
import time
import tkinter as tk
from tkinter import messagebox, filedialog
import winsound
import matplotlib.pyplot as plt

# ---------------- GLOBAL VARIABLES ----------------
running = False
success_count = 0
fail_count = 0
total_count = 0
log_file = ""
selected_log_dir = ""   # folder set by user

# Default log directory backup
default_log_dir = os.path.join(os.path.expanduser("~"), "Documents", "PingLogs")
os.makedirs(default_log_dir, exist_ok=True)

time_stamps = []
status_points = []


def safe_filename(text: str) -> str:
    return "".join([c if c.isalnum() else "_" for c in text])


def select_log_folder():
    global selected_log_dir
    folder = filedialog.askdirectory()
    if folder:
        selected_log_dir = folder
        folder_label.config(text=f"Saving To: {folder}")
    else:
        folder_label.config(text="Saving To: (Default Folder)")


def get_log_directory():
    """Return selected folder or default folder."""
    return selected_log_dir if selected_log_dir else default_log_dir


def ping_host():
    global running, success_count, fail_count, total_count, log_file

    ip = ip_entry.get().strip()
    if not ip:
        messagebox.showerror("Error", "Enter a valid IP / Domain")
        return

    # Read interval
    try:
        interval = float(interval_entry.get())
        if interval <= 0:
            raise ValueError
    except ValueError:
        messagebox.showerror("Error", "Enter a valid positive ping interval (seconds)")
        return

    # Prepare log file (inside chosen folder)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe_ip = safe_filename(ip)
    folder = get_log_directory()
    os.makedirs(folder, exist_ok=True)
    log_file = os.path.join(folder, f"PingLog_{safe_ip}_{timestamp}.txt")

    # Write log file header
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(f"Ping Log Started for {ip} at {timestamp}\n")
        f.write("-" * 60 + "\n")

    log_text.insert(tk.END, f"Log File: {log_file}\n\n")
    log_text.see(tk.END)

    running = True
    time_stamps.clear()
    status_points.clear()

    while running:
        result = subprocess.run(["ping", "-n", "1", ip], capture_output=True, text=True)
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        total_count += 1

        out = result.stdout.lower()
        is_success = ("reply from" in out) and ("request timed out" not in out) and \
                     ("destination host unreachable" not in out) and ("general failure" not in out)

        if is_success:
            success_count += 1
            status = "SUCCESS - Reply Received"
            status_points.append(1)
        else:
            fail_count += 1
            status = "FAILED - No Reply"
            status_points.append(0)
            try:
                winsound.Beep(1000, 300)
            except RuntimeError:
                pass

        time_stamps.append(now)
        log_line = f"[{now}] {status}\n"
        log_text.insert(tk.END, log_line)
        log_text.see(tk.END)

        with open(log_file, "a", encoding="utf-8") as f:
            f.write(log_line)

        update_stats()
        time.sleep(interval)


def start_ping():
    global success_count, fail_count, total_count
    success_count = fail_count = total_count = 0
    log_text.delete(1.0, tk.END)
    thread = threading.Thread(target=ping_host, daemon=True)
    thread.start()


def stop_ping():
    global running
    running = False
    time.sleep(0.3)
    generate_summary_and_graph()


def generate_summary_and_graph():
    if total_count == 0 or not log_file:
        return

    uptime = (success_count / total_count) * 100
    downtime = (fail_count / total_count) * 100

    summary = (
        "\n----- SUMMARY -----\n"
        f"Total Pings: {total_count}\n"
        f"Success: {success_count}\n"
        f"Failed: {fail_count}\n"
        f"Uptime: {uptime:.2f}%\n"
        f"Downtime: {downtime:.2f}%\n"
        "-------------------\n"
    )

    log_text.insert(tk.END, summary)
    log_text.see(tk.END)

    with open(log_file, "a", encoding="utf-8") as f:
        f.write(summary)

    # Create graph
    graph_file = log_file.replace(".txt", ".png")
    colors = ["green" if s == 1 else "red" for s in status_points]

    plt.figure(figsize=(12, 4))
    x = list(range(1, len(status_points) + 1))
    plt.scatter(x, status_points, c=colors)
    plt.plot(x, status_points, linewidth=0.7, alpha=0.6)
    plt.title(f"Ping Status Graph ({ip_entry.get().strip()})")
    plt.xlabel("Ping Number")
    plt.ylabel("Status (1 = Success, 0 = Fail)")
    plt.yticks([0, 1], ["Fail", "Success"])
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(graph_file)
    plt.close()

    log_text.insert(tk.END, f"Graph saved: {graph_file}\n")
    log_text.see(tk.END)
    os.startfile(graph_file)


def update_stats():
    if total_count == 0:
        stats_label.config(text="Stats: --")
        return
    uptime = (success_count / total_count) * 100
    packet_loss = (fail_count / total_count) * 100
    stats_label.config(text=f"Uptime: {uptime:.2f}% | Fail: {packet_loss:.2f}%")


# ---------------- GUI ----------------
root = tk.Tk()
root.title("Advanced Ping Logger")
root.geometry("780x560")

tk.Label(root, text="IP / Domain:").pack()
ip_entry = tk.Entry(root, width=55)
ip_entry.pack()
ip_entry.insert(0, "8.8.8.8")

tk.Label(root, text="Ping Interval (seconds):").pack()
interval_entry = tk.Entry(root, width=10)
interval_entry.insert(0, "1")
interval_entry.pack()

tk.Button(root, text="Start Ping", command=start_ping, bg="green", fg="white", width=18).pack(pady=4)
tk.Button(root, text="Stop & Save Summary", command=stop_ping, bg="red", fg="white", width=18).pack(pady=3)

# NEW — Select log save folder
tk.Button(root, text="Select Log Save Folder", command=select_log_folder, bg="purple", fg="white", width=20).pack(pady=3)
folder_label = tk.Label(root, text="Saving To: (Default Folder)", fg="darkblue")
folder_label.pack()

tk.Button(root, text="Open Log Folder", command=lambda: os.startfile(get_log_directory()), bg="blue", fg="white", width=18).pack(pady=4)

stats_label = tk.Label(root, text="Stats: --", font=("Arial", 11), fg="darkblue")
stats_label.pack(pady=5)

log_text = tk.Text(root, height=20, width=95)
log_text.pack()

root.mainloop()
