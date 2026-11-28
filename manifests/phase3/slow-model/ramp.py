"""Send N requests at the same moment, for growing N, and report how long they took."""
import json, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

def one(_):
    req = urllib.request.Request("http://backend-slow/chat", data=json.dumps({"question": "hi"}).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    try:
        urllib.request.urlopen(req, timeout=60).read()
        return time.time() - t, True
    except Exception:
        return time.time() - t, False

for n in (1, 20, 40, 80, 120, 160):
    with ThreadPoolExecutor(n) as pool:
        results = list(pool.map(one, range(n)))
    times = sorted(r[0] for r in results)
    print("at once=%3d  median=%5.1fs  slowest=%5.1fs  failed=%d" % (n, times[len(times) // 2], times[-1], sum(not r[1] for r in results)), flush=True)
    time.sleep(8)
