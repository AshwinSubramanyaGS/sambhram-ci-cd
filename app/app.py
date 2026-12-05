import os
import socket
from flask import Flask, Response, jsonify, request
from prometheus_client import Counter, generate_latest, CONTENT_TYPE_LATEST

app = Flask(__name__)

REQUESTS = Counter(
    "demo_http_requests_total",
    "Total HTTP requests handled by the demo application",
    ["method", "endpoint", "status"],
)

@app.after_request
def count_request(response):
    if request.path != "/metrics":
        REQUESTS.labels(
            method=request.method,
            endpoint=request.path,
            status=str(response.status_code),
        ).inc()
    return response

@app.get("/")
def home():
    return jsonify(
        message=os.getenv("WELCOME_MESSAGE", "Hello DevOps Students!"),
        hostname=socket.gethostname(),
        version=os.getenv("APP_VERSION", "local"),
    )

@app.get("/health")
def health():
    return jsonify(status="healthy"), 200

@app.get("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
