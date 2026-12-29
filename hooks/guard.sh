#!/bin/bash
# The guard of the Ethical Genealogy Agent Kit (tools/guard.py). If its file is gone, it says nothing, so your work goes on.
if [ -f "${CLAUDE_PLUGIN_ROOT}/tools/guard.py" ]; then
  exec python3 "${CLAUDE_PLUGIN_ROOT}/tools/guard.py"
fi
