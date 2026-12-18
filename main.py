"""Entry point: python main.py"""
from scppms.app import build_app


def main():
    app = build_app()
    try:
        app.controller.run()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye.")


if __name__ == "__main__":
    main()
