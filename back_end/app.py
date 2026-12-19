
from flask import Flask, jsonify

app = Flask(__name__)


@app.route("/")
def home():
    return jsonify({
        "message": "Welcome to PolyGuard API",
        "status": "running"
    })


@app.route("/api/health")
def health():
    return jsonify({
        "status": "healthy",
        "project": "PolyGuard"
    })


if __name__ == "__main__":
    app.run(debug=True, port=5001)
