"""Windows entry point for the packaged build."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench.__main__ import main

main()
