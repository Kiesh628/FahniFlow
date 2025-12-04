import pystray
from PIL import Image, ImageTk
import tkinter as tk
import threading
import requests
import json
import os
import sys 
import time
import subprocess
import platform
import ctypes
from datetime import datetime

SETTINGS_FILE = "fahniflow_settings.json"
LOGIN_INTERVALS = [5, 10, 15, 30, 45, 60, 120, 180, 360, 480, 720, 1440]
PING_INTERVALS = [1, 2, 5, 10, 15, 20, 30]

DEFAULT_SETTINGS = {
    "username": "",
    "password": "",
    "auto_login": True,
    "login_interval_index": 3, 
    "enable_notifications": True,
    "enable_ping": True,
    "ping_interval_index": 2 
}

settings = DEFAULT_SETTINGS.copy()
app_running = True
ping_consecutive_failures = 0

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS #type: ignore
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

def load_settings():
    global settings
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                loaded = json.load(f)
                settings.update(loaded)
        except:
            pass

def save_settings():
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=4)

def check_ping():
    startupinfo = None
    if platform.system().lower() == 'windows':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    param = '-n' if platform.system().lower() == 'windows' else '-c'
    try:
        output = subprocess.run(
            ['ping', param, '1', '8.8.8.8'], 
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE, 
            timeout=2,
            startupinfo=startupinfo 
        )
        return output.returncode == 0
    except:
        return False

def send_notification(icon, title, message):
    if settings["enable_notifications"] and icon:
        icon.notify(message, title)

def loop_ping_monitor(icon, ui_callback=None):
    global ping_consecutive_failures
    while app_running:
        if settings["enable_ping"]:
            success = check_ping()
            
            if ui_callback:
                ui_callback(success)

            if success:
                ping_consecutive_failures = 0
                interval = PING_INTERVALS[settings["ping_interval_index"]]
            else:
                ping_consecutive_failures += 1
                interval = 1 

            if ping_consecutive_failures == 3:
                send_notification(icon, "Connection Alert", "Internet connection appears to be down (Ping Failed).")
            
            time.sleep(interval)
        else:
            if ui_callback:
                ui_callback(None) 
            time.sleep(5)

def loop_auto_login(icon, update_ui_callback):
    while app_running:
        if settings["username"] and settings["password"]:
            perform_login_logic(settings["username"], settings["password"], icon, update_ui_callback, is_auto=True)
        
        minutes = LOGIN_INTERVALS[settings["login_interval_index"]]
        for _ in range(minutes * 60):
            if not app_running: break
            time.sleep(1)

def perform_login_logic(username, password, icon, update_ui_callback, is_auto=False):
    login_url = "https://netaccess.iitm.ac.in/login"
    approval_url = "https://netaccess.iitm.ac.in/approve"
    
    msg, col = "", ""

    try:
        login_response = requests.post(login_url, data={'username': username, 'password': password})
        auth_cookies = login_response.cookies

        if "dashboard" in login_response.url:
            approval_response = requests.post(approval_url, data={'duration': '2', 'approve': 'Approve'}, cookies=auth_cookies)
            
            if approval_response.status_code == 200:
                msg = f'Login Approved at {datetime.now().strftime("%I:%M:%S %p")}'
                col = 'green'
            else:
                msg = f'Authorization failed at {datetime.now().strftime("%I:%M:%S %p")}. Code: {approval_response.status_code}'
                col = 'orange'
                if not is_auto or settings["enable_notifications"]:
                    send_notification(icon, "Login Error", msg)
        else:
            msg = "Authentication failed. Please check your credentials."
            col = 'red'
            
            ping_status = check_ping()
            if not ping_status:
                send_notification(icon, "CRITICAL ALERT", "College Wifi is DOWN. Login failed and Ping failed.")
            elif not is_auto or settings["enable_notifications"]:
                send_notification(icon, "Login Failed", "Credentials rejected, but internet is reachable.")

    except Exception as e:
        msg = f"Network Error: {str(e)}"
        col = 'red'
        
        ping_status = check_ping()
        if not ping_status:
            send_notification(icon, "CRITICAL ALERT", "College Wifi is DOWN. Network error and Ping failed.")
        elif not is_auto or settings["enable_notifications"]:
            send_notification(icon, "Network Error", str(e))

    if update_ui_callback:
        update_ui_callback(msg, col)

def create_window(icon_ref):
    root = tk.Tk()
    root.title("FahniFlow")
    root.geometry("350x480")

    # USE RESOURCE_PATH HERE
    try:
        img_path = resource_path("heheheha.png")
        app_icon = tk.PhotoImage(file=img_path)
        root.iconphoto(True, app_icon)
        icon_image_ref = app_icon 
    except Exception:
        pass

    login_frame = tk.Frame(root)
    settings_frame = tk.Frame(root)

    var_username = tk.StringVar(value=settings["username"])
    var_password = tk.StringVar(value=settings["password"])
    var_auto_login = tk.BooleanVar(value=settings["auto_login"])
    var_notifications = tk.BooleanVar(value=settings["enable_notifications"])
    var_ping_enabled = tk.BooleanVar(value=settings["enable_ping"])
    
    var_login_index = tk.IntVar(value=settings["login_interval_index"])
    var_ping_index = tk.IntVar(value=settings["ping_interval_index"])

    label_login_val = tk.StringVar()
    label_ping_val = tk.StringVar()

    def update_slider_labels():
        mins = LOGIN_INTERVALS[var_login_index.get()]
        if mins < 60:
            label_login_val.set(f"{mins} Mins")
        else:
            label_login_val.set(f"{mins/60:.1f} Hours")
        
        secs = PING_INTERVALS[var_ping_index.get()]
        label_ping_val.set(f"{secs} Seconds")

    def toggle_ping_slider():
        state = "normal" if var_ping_enabled.get() else "disabled"
        scale_ping.config(state=state)

    def show_frame(frame):
        login_frame.pack_forget()
        settings_frame.pack_forget()
        frame.pack(fill="both", expand=True)

    def save_and_back():
        settings["username"] = var_username.get()
        settings["password"] = var_password.get()
        settings["auto_login"] = var_auto_login.get()
        settings["enable_notifications"] = var_notifications.get()
        settings["enable_ping"] = var_ping_enabled.get()
        settings["login_interval_index"] = var_login_index.get()
        settings["ping_interval_index"] = var_ping_index.get()
        save_settings()
        show_frame(login_frame)

    def update_ui_result(message, color):
        submit_btn.config(state="normal")
        result_label.config(text=message, fg=color)

    def update_ping_status_ui(is_online):
        if is_online is None:
            status_label.config(text="Ping Monitor: Disabled", fg="grey")
        elif is_online:
            status_label.config(text="WiFi Status: Online", fg="green")
        else:
            status_label.config(text="WiFi Status: Offline", fg="red")

    ping_status_ui_callback = update_ping_status_ui

    def connect_manual():
        settings["username"] = var_username.get()
        settings["password"] = var_password.get()
        save_settings()
        
        result_label.config(text="Connecting...", fg="blue")
        submit_btn.config(state="disabled")

        t = threading.Thread(
            target=perform_login_logic, 
            args=(settings["username"], settings["password"], icon_ref, 
                  lambda m, c: root.after(0, update_ui_result, m, c)), 
            daemon=True
        )
        t.start()

    tk.Label(login_frame, text="Enter Netacess credentials:", font=("Arial", 10)).pack(pady=(20, 5))
    
    status_label = tk.Label(login_frame, text="WiFi Status: Checking...", font=("Arial", 9, "bold"), fg="grey")
    status_label.pack(pady=(0, 10))

    tk.Entry(login_frame, textvariable=var_username, width=30).pack(pady=5)
    tk.Entry(login_frame, textvariable=var_password, width=30).pack(pady=5)

    submit_btn = tk.Button(login_frame, text="Connect Now", command=connect_manual)
    submit_btn.pack(pady=5)

    result_label = tk.Label(login_frame, font=("Arial", 10, "bold"))
    result_label.pack(pady=10)

    tk.Button(login_frame, text="⚙ Settings", command=lambda: show_frame(settings_frame)).pack(side="bottom", pady=20)

    tk.Label(settings_frame, text="Settings", font=("Arial", 14, "bold")).pack(pady=10)
    
    tk.Checkbutton(settings_frame, text="Auto-connect on startup", variable=var_auto_login).pack(pady=2, anchor="w", padx=20)
    tk.Checkbutton(settings_frame, text="Enable Notifications", variable=var_notifications).pack(pady=2, anchor="w", padx=20)
    
    tk.Label(settings_frame, text="Auto-Login Interval:", font=("Arial", 10, "bold")).pack(pady=(15,0))
    tk.Label(settings_frame, textvariable=label_login_val, fg="blue").pack()
    tk.Scale(settings_frame, from_=0, to=len(LOGIN_INTERVALS)-1, orient="horizontal", variable=var_login_index, command=lambda x: update_slider_labels(), length=250, showvalue=False).pack()

    tk.Checkbutton(settings_frame, text="Enable Ping Check", variable=var_ping_enabled, command=toggle_ping_slider).pack(pady=(15, 2), anchor="w", padx=20)
    
    tk.Label(settings_frame, text="Ping Interval:", font=("Arial", 10, "bold")).pack()
    tk.Label(settings_frame, textvariable=label_ping_val, fg="blue").pack()
    scale_ping = tk.Scale(settings_frame, from_=0, to=len(PING_INTERVALS)-1, orient="horizontal", variable=var_ping_index, command=lambda x: update_slider_labels(), length=250, showvalue=False)
    scale_ping.pack()

    tk.Button(settings_frame, text="< Save & Back", command=save_and_back).pack(pady=20)

    update_slider_labels()
    toggle_ping_slider()
    show_frame(login_frame)
    
    root.protocol('WM_DELETE_WINDOW', lambda: root.withdraw())
    return root, ping_status_ui_callback

def show_window(icon, item):
    root.after(0, root.deiconify)

def quit_app(icon, item):
    global app_running
    app_running = False
    icon.stop()
    root.quit()
    root.destroy()

if __name__ == "__main__":
    try:
        myappid = 'fahni.flow.app.1.0'
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except:
        pass

    load_settings()

    try:
        img_path = resource_path('heheheha.png')
        image = Image.open(img_path)
    except Exception:
        from PIL import ImageDraw
        image = Image.new('RGB', (64, 64), color='red')
        d = ImageDraw.Draw(image)
        d.ellipse((20, 20, 40, 40), fill='white')

    menu = pystray.Menu(
        pystray.MenuItem("Open UI", show_window, default=True),
        pystray.MenuItem("Exit", quit_app)
    )

    icon = pystray.Icon("FahniFlow", image, "FahniFlow", menu)
    
    root, ping_status_ui_callback = create_window(icon)
    root.withdraw()

    threading.Thread(target=icon.run, daemon=True).start()

    if settings["auto_login"]:
        threading.Thread(target=loop_auto_login, args=(icon, None), daemon=True).start()

    threading.Thread(
        target=loop_ping_monitor, 
        args=(icon, lambda status: root.after(0, ping_status_ui_callback, status)), 
        daemon=True
    ).start()

    def delayed_startup_notification():
        time.sleep(2) 
        send_notification(icon, "FahniFlow", "Fahni Flow set up successfully")
    
    threading.Thread(target=delayed_startup_notification, daemon=True).start()
    
    root.mainloop()