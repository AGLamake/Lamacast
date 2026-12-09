import sys
import os

# Add src to path
sys.path.append(os.path.join(os.getcwd(), 'src'))

try:
    print("Importing map_viewer...")
    from src.map_viewer import MapViewer
    print("MapViewer imported successfully.")
    
    print("Importing match_recorder...")
    from src.match_recorder import MatchRecorder
    print("MatchRecorder imported successfully.")
    
    print("Importing match_replayer...")
    from src.match_replayer import MatchReplayer
    print("MatchReplayer imported successfully.")
    
    print("Syntax check passed.")
except Exception as e:
    print(f"Verification failed: {e}")
    sys.exit(1)
