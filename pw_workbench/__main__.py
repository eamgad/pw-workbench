"""Start PW Workbench."""
import sys


def main():
    try:
        from .app_qt import run
    except Exception as exc:                      # PySide6 missing
        sys.exit("PW Workbench needs Qt for Python (PySide6) and matplotlib.\n"
                 "    ./setup.sh          # once, makes a private environment\n"
                 "    ./pw-workbench      # after that\n"
                 "(%s)" % exc)
    sys.exit(run())


if __name__ == "__main__":
    main()
