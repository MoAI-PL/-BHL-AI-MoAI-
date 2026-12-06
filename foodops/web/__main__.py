"""Start panelu operatora: python -m foodops.web [--port 8765] [--bez-przegladarki]"""
import argparse
import logging
import sys
import webbrowser

from foodops.db.connection import ROOT, database_path, setting
from foodops.web.server import make_server


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Panel operatora Offline FoodOps (lokalnie, bez internetu)")
    parser.add_argument("--port", type=int, default=int(setting("FOODOPS_WEB_PORT", "8765") or 8765))
    parser.add_argument("--bez-przegladarki", action="store_true", help="nie otwieraj przeglądarki")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if not database_path().is_file():
        from foodops.data_import.loader import reset_demo
        reset_demo(ROOT / "data/demo", database_path())
        print(f"Brak bazy: wczytano dane DEMO do {database_path()}")
    server = None
    for port in range(args.port, args.port + 10):  # zajęty port: bierzemy następny
        try:
            server = make_server(port)
            break
        except OSError:
            continue
    if server is None:
        print(f"Porty {args.port}–{args.port + 9} są zajęte. Podaj inny: --port 9000", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Panel Offline FoodOps: {url}\nZatrzymanie: Ctrl+C")
    if not args.bez_przegladarki:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nZatrzymano panel.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
