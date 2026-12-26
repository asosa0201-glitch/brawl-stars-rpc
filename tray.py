"""The little icon next to the Windows clock, and keeping to one running copy."""
import socket
import threading

try:
    import pystray
except Exception as e:  # not installed: the app then behaves like a normal window
    print("No tray icon:", e)
    pystray = None

PORT = 47613  # only reachable from this computer
HELLO, REPLY = b"BrawlStarsRPC:", b"BrawlStarsRPC:ok"


def only_copy(commands, show):
    """False if the app is already running (which is then asked to show itself)."""
    server = socket.socket()
    try:
        server.bind(("127.0.0.1", PORT))
        server.listen()
    except OSError:
        server.close()
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=2) as other:
                other.sendall(HELLO + (b"show" if show else b"ping"))
                return other.recv(64) != REPLY
        except OSError:
            return True  # something else owns the port, so carry on

    def listen():
        while True:
            try:
                other, _ = server.accept()
                with other:
                    other.settimeout(2)
                    message = other.recv(64)
                    if message.startswith(HELLO):
                        other.sendall(REPLY)
                        if message == HELLO + b"show":
                            commands.put("show")
            except OSError:
                pass

    threading.Thread(target=listen, daemon=True).start()
    return True


def start(picture, commands, is_on):
    """Returns the tray icon, or None if there can't be one."""
    if pystray is None:
        return None
    try:
        def send(command):
            return lambda icon, item: commands.put(command)

        menu = pystray.Menu(
            pystray.MenuItem("Open", send("show"), default=True),  # also a left click
            pystray.MenuItem("On", send("toggle"), checked=lambda item: is_on()),
            pystray.MenuItem("Quit", send("quit")))
        icon = pystray.Icon("BrawlStarsRPC", picture, "Brawl Stars Rich Presence", menu)
        icon.run_detached()
        return icon
    except Exception as e:
        print("No tray icon:", e)
        return None
