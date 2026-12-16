import os
import tempfile

# Keep tests off the desktop and away from the real status folder.
os.environ.setdefault("AUTONOMOUS_IA_OVERLAY", "0")
os.environ.setdefault("AUTONOMOUS_IA_STATE_DIR", tempfile.mkdtemp(prefix="autonomous-ia-test-"))
