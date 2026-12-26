"""Downloads the voice model ahead of time, with progress. Used by the installer."""
from .engine import VoiceTutEngine

if __name__ == "__main__":
    VoiceTutEngine._folder()
    print("The voices are ready.")
