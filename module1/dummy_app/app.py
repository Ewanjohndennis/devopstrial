"""
Dummy web app that exposes Prometheus metrics.
Simulates CPU/memory load for testing alert rules.
"""

import random
import time
from prometheus_client import Counter, Gauge, start_http_server
from http.server import HTTPServer, BaseHTTPRequestHandler


REQUEST_COUNT = Counter("http_requests_total", "Total HTTP requests", ["status"])
CPU_USAGE = Gauge("app_cpu_usage_percent", "Simulated CPU usage percentage")
MEMORY_USAGE = Gauge("app_memory_usage_bytes", "Simulated memory usage in bytes")


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        # Randomly inject errors to trigger alert rules
        if random.random() < 0.05:
            REQUEST_COUNT.labels(status="500").inc()
            self.send_response(500)
        else:
            REQUEST_COUNT.labels(status="200").inc()
            self.send_response(200)

        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, format, *args):
        # Suppress default request logging
        pass


def simulate_metrics():
    """Continuously update simulated CPU and memory gauges."""
    while True:
        CPU_USAGE.set(random.uniform(10, 95))
        MEMORY_USAGE.set(random.uniform(100_000_000, 600_000_000))
        time.sleep(5)


if __name__ == "__main__":
    # Prometheus metrics exposed on port 8080
    start_http_server(8080)

    import threading
    metrics_thread = threading.Thread(target=simulate_metrics, daemon=True)
    metrics_thread.start()

    server = HTTPServer(("0.0.0.0", 8080), AppHandler)
    print("Dummy app running on port 8080")
    server.serve_forever()
