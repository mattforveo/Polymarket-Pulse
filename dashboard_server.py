from flask import Flask, jsonify, render_template
import json
import os
import time

app = Flask(__name__)
STATE_FILE = "dashboard_state.json"

@app.route('/')
def home():
    if not os.path.exists(os.path.join(app.template_folder, 'index.html')):
        return "Dashboard template not found. Please ensure 'templates/index.html' exists.", 404
    return render_template('index.html')

@app.route('/api/state')
def get_state():
    if not os.path.exists(STATE_FILE):
        return jsonify({
            "status": "waiting",
            "message": "Monitor has not started yet or hasn't completed a cycle.",
            "last_updated": 0,
            "markets_count": 0,
            "tokens_tracked": 0,
            "scanned_markets": [],
            "recent_alerts": []
        })
    
    try:
        mtime = os.path.getmtime(STATE_FILE)
        is_stale = (time.time() - mtime) > 120
        
        with open(STATE_FILE, 'r') as f:
            data = json.load(f)
            
        data["status"] = "stale" if is_stale else data.get("status", "running")
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    import logging
    logging.basicConfig(level=logging.INFO)
    print("🚀 Dashboard running on http://127.0.0.1:5000")
    app.run(debug=False, port=5000, host='127.0.0.1')
