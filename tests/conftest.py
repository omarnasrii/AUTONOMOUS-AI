import os
import tempfile

os.environ.setdefault("AUTONOMOUS_IA_OVERLAY", "0")
os.environ.setdefault("AUTONOMOUS_IA_STATE_DIR", tempfile.mkdtemp(prefix="autonomous-ia-test-"))
