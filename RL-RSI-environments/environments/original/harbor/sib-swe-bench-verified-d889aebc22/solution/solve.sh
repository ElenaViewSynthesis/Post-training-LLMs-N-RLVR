#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index 99961da..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -303,7 +303,7 @@ def pytest_runtest_makereport(item: Item, call: CallInfo[None]):
         _, _, reason = rep.longrepr
         filename, line = item.reportinfo()[:2]
         assert line is not None
+        rep.longrepr = str(filename), line + 1, reason
-        rep.longrepr = str(filename), line - 1, reason
 
 
 def pytest_report_teststatus(report: BaseReport) -> Optional[Tuple[str, str, str]]:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
