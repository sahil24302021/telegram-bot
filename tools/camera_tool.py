"""
JARVIS 2.0 — Camera Tool
Capture photos from Mac's FaceTime/iSight camera using imagesnap.
Can take selfies, security photos, or photos of whoever is using the Mac.
"""

import subprocess
import datetime
from pathlib import Path

TEMP_DIR = Path(__file__).resolve().parent.parent / "temp"
TEMP_DIR.mkdir(exist_ok=True)


def take_photo(filename: str = "") -> tuple[bool, str]:
    """
    Capture a photo from the Mac's FaceTime camera.
    Returns (success, file_path_or_error).
    """
    if not filename:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"jarvis_photo_{ts}.jpg"

    photo_path = TEMP_DIR / filename

    try:
        # Check if imagesnap is installed
        check = subprocess.run(["which", "imagesnap"], capture_output=True, text=True)
        if check.returncode != 0:
            return False, "❌ imagesnap not installed. Run: brew install imagesnap"

        # Capture photo with a 1-second warmup (camera needs time to adjust)
        result = subprocess.run(
            ["imagesnap", "-w", "1.0", str(photo_path)],
            capture_output=True,
            text=True,
            timeout=15
        )

        if photo_path.exists() and photo_path.stat().st_size > 0:
            return True, str(photo_path)
        else:
            return False, f"❌ Photo capture failed: {result.stderr.strip() or 'No output file created'}"

    except subprocess.TimeoutExpired:
        return False, "❌ Camera timed out. Make sure camera permissions are granted."
    except FileNotFoundError:
        return False, "❌ imagesnap not found. Run: brew install imagesnap"
    except Exception as e:
        return False, f"❌ Camera error: {str(e)[:150]}"


def take_security_photo() -> tuple[bool, str]:
    """
    Take a security photo — used for intruder detection or identity verification.
    Saves with a 'security_' prefix.
    """
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return take_photo(f"security_{ts}.jpg")


def list_camera_devices() -> str:
    """List available camera devices on this Mac."""
    try:
        result = subprocess.run(
            ["imagesnap", "-l"],
            capture_output=True, text=True, timeout=5
        )
        return result.stdout.strip() or "No cameras found."
    except Exception as e:
        return f"❌ Error listing cameras: {e}"
