import os
import sys

# Ensure src directory is in sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from main import Main
from stockfish_manager import shutdown_shared_stockfish_manager

if __name__ == '__main__':
    app = Main()
    try:
        app.mainloop()
    finally:
        shutdown_shared_stockfish_manager()
