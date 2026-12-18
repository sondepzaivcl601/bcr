# Cài đặt: pip install flask flask-cors requests

from flask import Flask, jsonify, request
from flask_cors import CORS
import requests
import threading
import time
from datetime import datetime
from collections import defaultdict

app = Flask(__name__)
CORS(app)

PORT = 3999
JSESSIONID = "52D10821775CECE6B106F98E65641161"

# Lịch sử kết quả: history_data[table_key] = [{'round','winner','time'}, ...]
history_data = defaultdict(list)
processed_rounds = defaultdict(set)
MAX_HISTORY = 500

# Danh sách bàn cố định
ALL_TABLES = [{'id': i, 'name': str(i)} for i in range(1, 11)] + \
             [{'id': 1000 + i, 'name': f'C{i:02d}'} for i in range(1, 16)]


def update_history(table_key, winner, round_num):
    """Ghi kết quả 1 phiên (chống trùng)"""
    if not winner or round_num in (None, '?'):
        return
    round_num = str(round_num)
    if round_num in processed_rounds[table_key]:
        return
    processed_rounds[table_key].add(round_num)
    history_data[table_key].append({
        'round': round_num,
        'winner': winner,
        'time': datetime.now().strftime('%H:%M:%S %d/%m/%Y')
    })
    if len(history_data[table_key]) > MAX_HISTORY:
        history_data[table_key].pop(0)
        if len(processed_rounds[table_key]) > MAX_HISTORY * 2:
            processed_rounds[table_key] = set(x['round'] for x in history_data[table_key])


def fetch_table_info(table_id):
    url = f"https://sfcdf.mex777.com/player/query/queryInitTableInfo;jsessionid={JSESSIONID}"
    headers = {
        "accept": "application/json, text/javascript, */*; q=0.01",
        "accept-language": "vi-VN,vi;q=0.9,fr-FR;q=0.8,fr;q=0.7,en-US;q=0.6,en;q=0.5",
        "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
        "cookie": "__cflb=02DiuD2ne6V7m5ZrmxYWvcEpYrRDEquytuya5LamME2LC",
        "origin": "https://sfcdf.mex777.com",
        "referer": f"https://sfcdf.mex777.com/player/baccaratMobile.jsp;jsessionid={JSESSIONID}?dm=1&title=1",
        "user-agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Mobile Safari/537.36"
    }
    r = requests.post(url, headers=headers, data=f"tableID={table_id}", timeout=10)
    r.raise_for_status()
    return r.json()


def parse_winner(raw_data):
    table_item = raw_data.get('tableItem', {})
    if isinstance(table_item, (list, tuple)):
        table_item = dict(table_item) if table_item else {}

    table_info = table_item.get('tableInfo', {})
    if isinstance(table_info, (list, tuple)):
        table_info = dict(table_info) if table_info else {}
    phien = table_info.get('gameRound', '?')

    dealer_event = raw_data.get('dealerEvent', {})
    if isinstance(dealer_event, (list, tuple)):
        dealer_event = dict(dealer_event) if dealer_event else {}

    message = dealer_event.get('message', {})
    if isinstance(message, (list, tuple)):
        message = dict(message) if message else {}

    winner = None
    w = message.get('winner')
    if w == 0:
        winner = "Player"
    elif w == 1:
        winner = "Banker"
    elif w == 2:
        winner = "Tie"
    return phien, winner


def refresh_table(table):
    table_id, table_name = table['id'], table['name']
    try:
        raw = fetch_table_info(table_id)
        phien, winner = parse_winner(raw)
        if winner:
            update_history(f"{table_id}_{table_name}", winner, phien)
        print(f"✅ {datetime.now().strftime('%H:%M:%S')} | {table_name} | Ván {phien} | {winner or 'Đang chơi'}")
    except Exception as e:
        print(f"❌ {datetime.now().strftime('%H:%M:%S')} | {table_name} | Lỗi: {e}")


def background_refresh():
    print(f"📊 Khởi tạo {len(ALL_TABLES)} bàn...")
    for t in ALL_TABLES:
        refresh_table(t)
        time.sleep(0.3)
    print("✅ Xong khởi tạo")

    while True:
        time.sleep(3)
        for t in ALL_TABLES:
            refresh_table(t)


# ====================== API DUY NHẤT ======================

@app.route('/api/bcr', methods=['GET'])
def get_bcr():
    """
    Lấy lịch sử kết quả tất cả bàn.
    Query: ?limit=20 (số phiên gần nhất mỗi bàn, mặc định 20)
    """
    limit = request.args.get('limit', default=20, type=int)
    limit = max(1, min(limit, MAX_HISTORY))

    results = []
    for t in ALL_TABLES:
        table_key = f"{t['id']}_{t['name']}"
        hist = history_data.get(table_key, [])
        ket_qua = [
            {'round': x['round'], 'winner': x['winner']}
            for x in reversed(hist[-limit:])
        ]
        results.append({
            'ban': t['name'],
            'tong_phien': len(hist),
            'ket_qua': ket_qua
        })

    def sort_key(item):
        name = item['ban']
        return (100, int(name[1:])) if name.startswith('C') else (0, int(name))

    results.sort(key=sort_key)
    return jsonify(results)


if __name__ == '__main__':
    threading.Thread(target=background_refresh, daemon=True).start()
    print("""
╔═══════════════════════════════════════════════════════════╗
║      🎰 BACCARAT - LỊCH SỬ KẾT QUẢ - PORT 3999           ║
╠═══════════════════════════════════════════════════════════╣
║  GET /api/bcr?limit=20  - Lịch sử tất cả bàn             ║
╚═══════════════════════════════════════════════════════════╝
    """)
    app.run(host='0.0.0.0', port=PORT, debug=False, threaded=True)
