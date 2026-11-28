"""Keep 160 requests in flight for 90 seconds, then report what happened to them."""
import collections, json, threading, time, urllib.error, urllib.request

WORKERS, SECONDS = 160, 90
results = collections.Counter()
ok_times = []
lock = threading.Lock()
end = time.time() + SECONDS

def worker():
    while time.time() < end:
        req = urllib.request.Request("http://backend-slow/chat", data=json.dumps({"question": "hi"}).encode(),
                                     headers={"Content-Type": "application/json"})
        started = time.time()
        try:
            urllib.request.urlopen(req, timeout=30).read()
            kind = "ok"
            ok_times.append(time.time() - started)
        except urllib.error.HTTPError as e:
            kind = "http %d" % e.code
        except Exception as e:
            reason = str(getattr(e, "reason", e))
            kind = "refused" if "refused" in reason else "timeout" if "timed out" in reason else "connection dropped"
            time.sleep(1)  # do not spin when nothing is listening
        with lock:
            results[kind] += 1

threads = [threading.Thread(target=worker) for _ in range(WORKERS)]
for t in threads: t.start()
for t in threads: t.join()
print("requests finished:", sum(results.values()))
for kind, n in results.most_common(): print("  %-20s %d" % (kind, n))
ok_times.sort()
if ok_times: print("wait for successful requests: median %.1fs, slowest %.1fs" % (ok_times[len(ok_times) // 2], ok_times[-1]))
