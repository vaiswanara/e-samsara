import os
import subprocess
import threading
import webbrowser

from server import create_server

def find_browser():
    # Look for Microsoft Edge or Chrome to run in standalone app window mode
    candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None

def main():
    print("=" * 60)
    print("  e-Samsara | Tally 7.2 Household Accounts")
    print("=" * 60)

    with create_server() as service:
        server_thread = threading.Thread(target=service.serve_forever, daemon=True)
        server_thread.start()
        try:
            browser_exe = find_browser()
            if browser_exe:
                print(f"Launching standalone Desktop window using: {os.path.basename(browser_exe)}")
                user_data_dir = os.path.join(os.environ.get("TEMP", os.getcwd()), "e-samsara-profile")
                app_process = subprocess.Popen([
                    browser_exe,
                    f"--app={service.launch_url}",
                    "--window-size=1280,850",
                    "--app-id=e-Samsara",
                    f"--user-data-dir={user_data_dir}"
                ])
                print("e-Samsara is running. Close the window to exit.")
                app_process.wait()
            else:
                webbrowser.open(service.launch_url)
                print("e-Samsara is running. Press Ctrl+C to exit.")
                while server_thread.is_alive():
                    server_thread.join(timeout=1)
        except KeyboardInterrupt:
            pass
        finally:
            service.shutdown()
            server_thread.join()

    print("e-Samsara closed. Goodbye!")

if __name__ == "__main__":
    main()

