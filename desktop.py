import os
import sys
import threading
import time
import webview
import uvicorn
import shutil
import ctypes

# Enable High DPI awareness for Windows 10/11
# This ensures that "alignment remain same" on high-resolution displays
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

# This ensures that relative paths work when bundled as an .exe
def resolve_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path).replace("\\", "/")
    return os.path.join(os.path.abspath("."), relative_path).replace("\\", "/")

def start_server():
    """Starts the FastAPI server in a separate thread."""
    from main import app as fastapi_app
    uvicorn.run(fastapi_app, host="127.0.0.1", port=8000, log_level="error")

def main():
    # 1. Create Splash Window (Frameless & Centered)
    splash = webview.create_window(
        'SolarBridge Loading', 
        resolve_path('splash.html'), 
        width=500, 
        height=400, 
        frameless=True, 
        on_top=True,
        background_color='#0f172a'
    )

    def load_main():
        # Start Backend Server
        server_thread = threading.Thread(target=start_server, daemon=True)
        server_thread.start()
        
        # Poll the server until it's ready (better than sleep)
        import socket
        timeout = 10
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                with socket.create_connection(("127.0.0.1", 8000), timeout=1):
                    break
            except (OSError, ConnectionRefusedError):
                time.sleep(0.5)
        
        # 2. Create Main Application Window
        main_window = webview.create_window(
            'SolarBridge — India',
            'http://127.0.0.1:8000/login.html',
            width=1280,
            height=850,
            min_size=(1024, 768),
            background_color='#0f172a'
        )
        
        # Destroy Splash once main is ready
        splash.destroy()

    # Start the loading logic as soon as webview starts
    webview.start(load_main)

if __name__ == '__main__':
    main()
