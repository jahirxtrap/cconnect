import os
import shutil
import sys
import tempfile

_DATA = tempfile.mkdtemp(prefix="cconnect-tests-")
os.environ["CCONNECT_DATA_DIR"] = _DATA
os.environ["CCONNECT_CACHE_DIR"] = os.path.join(_DATA, "cache")
os.environ.pop("CCONNECT_SHARED_DIR", None)


def pytest_sessionfinish(session, exitstatus):
    database = sys.modules.get("core.db")
    if database is not None:
        database.engine.dispose()
    shutil.rmtree(_DATA, ignore_errors=True)
