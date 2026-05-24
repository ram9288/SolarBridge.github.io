import os
import subprocess
import sys
import shutil

# Define files to include in the bundle
# Syntax: (source, destination)
includes = [
    ("assets", "assets"),
    ("css", "css"),
    ("js", "js"),
    ("*.html", "."),
    ("solar_app.db", "."),
    ("manifest.json", "."),
]

def build():
    # Ensure dependencies are installed
    try:
        import webview
        import fastapi
        import sqlalchemy
    except ImportError as e:
        print(f"Missing dependency: {e}. Installing...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pywebview", "fastapi", "uvicorn[standard]", "sqlalchemy", "opencv-python"])

    print("--- Starting SolarBridge Build Process ---")
    
    # 1. Skip manual cleaning to avoid PermissionErrors on Windows
    print("Proceeding with build (cleaning deferred to PyInstaller)...")

    # 2. PyInstaller Command (Renamed to avoid locks)
    cmd = [
        "pyinstaller",
        "--noconfirm",
        "--onefile",
        "--windowed", # No console window for a clean app look
        "--name", "SolarBridge_App",
        "--icon", "assets/icon.ico" if os.path.exists("assets/icon.ico") else "NONE",
    ]

    # Add all data files
    for src, dst in includes:
        cmd.extend(["--add-data", f"{src};{dst}"])

    # Target entry point
    cmd.append("desktop.py")

    print(f"Executing: {' '.join(cmd)}")
    result = subprocess.run(cmd)

    if result.returncode == 0:
        print("\nSUCCESS: SolarBridge executable created in the 'dist' folder.")
        print("You can now distribute 'SolarBridge_India.exe' to Windows users.")
    else:
        print("\nERROR: Build failed. Check the logs above.")

if __name__ == "__main__":
    # Check if pyinstaller is installed
    try:
        import PyInstaller
    except ImportError:
        print("PyInstaller not found. Installing...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"])
    
    build()
