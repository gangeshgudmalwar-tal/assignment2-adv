import time
import os
import httpx

APP_URL = os.getenv('APP_URL', 'http://app:8000/health')
INTERVAL = int(os.getenv('SIM_INTERVAL', '5'))

print(f"simulator: pinging {APP_URL} every {INTERVAL}s")
while True:
    try:
        r = httpx.get(APP_URL, timeout=5.0)
        print("simulator: status", r.status_code)
    except Exception as e:
        print("simulator error", e)
    time.sleep(INTERVAL)
