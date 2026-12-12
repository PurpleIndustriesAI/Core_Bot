"""Diagnostic only. Run in the trusted local Command Core environment."""
import json
from codex_crew.agent_sdk.backends import selectable_backends, backend_to_stored
print(json.dumps({"source":"local process snapshot, not gateway readiness", "backends":sorted(backend_to_stored(x) for x in selectable_backends())},indent=2))
