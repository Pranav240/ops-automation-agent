#!/usr/bin/env bash
# CI test runner. On a failure or a hang it copies the key lines into GitHub annotations, which the
# public API shows without signing in (the job log needs a login), so the cause can be read from
# outside. The step hung twice with no output; faulthandler_timeout (pyproject) prints the stuck
# stack after 2 minutes, and `timeout` stops pytest after 10 so the lines below still run.
set -uo pipefail
timeout 600 uv run pytest -q -p no:cacheprovider "$@" 2>&1 | tee pytest.log
status=${PIPESTATUS[0]}
if [ "$status" -ne 0 ]; then
  grep -E "^(FAILED|ERROR) " pytest.log | head -20 | while read -r line; do echo "::error title=pytest::$line"; done
  if grep -q "^Timeout (0:" pytest.log; then
    stack=$(grep -A60 "^Timeout (0:" pytest.log | grep -E 'Timeout|Thread|File "' | head -40 | sed ':a;N;$!ba;s/\n/%0A/g')
    echo "::error title=hung test (stack)::$stack"
  fi
  if [ "$status" -eq 124 ]; then echo "::error title=pytest::stopped after 10 minutes (hang)"; fi
fi
exit "$status"
