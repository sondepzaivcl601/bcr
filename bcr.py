# Cài đặt: pip install flask flask-cors requests

from flask import Flask, jsonify, request
from flask_cors import CORS
import requests
import re
import threading
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from collections import Counter, defaultdict
import random

app = Flask(__name__)
CORS(app)

PORT = 3999

# Map mã loại cược sang tên hiển thị
bet_type_names = {
    0: "Banker",
    1: "Player",
    2: "Tie",
    3: "Player Pair",
    4: "Banker Pair",
    5: "Big",
    6: "Small",
    7: "Banker Bonus",
    8: "Player Bonus",
    9: "Super Six",
    10: "Super Six",
    11: "Phoenix",
    12: "Turtle",
    13: "Lucky 6",
    14: "Lucky 6",
    15: "Super Six",
    16: "Any Pair"
}

# Cache lưu trữ dữ liệu
cache = {}
intervals = {}
executor = ThreadPoolExecutor(max_workers=10)

# JSESSIONID mới
JSESSIONID = "52D10821775CECE6B106F98E65641161"

# ====================== LOGIC DỰ ĐOÁN ======================
# Lưu lịch sử cho từng bàn
history_data = {}

# Cache lưu kết quả random theo phiên
random_cache = {}

def update_history(table_key, winner, round_num):
    """Cập nhật lịch sử cho bàn"""
    if not winner or winner == 'Đang chơi':
        return
    
    if table_key not in history_data:
        history_data[table_key] = []
    
    history_data[table_key].append({
        'winner': winner,
        'round': round_num,
        'time': datetime.now().isoformat()
    })
    
    # Giữ 100 phiên gần nhất
    if len(history_data[table_key]) > 100:
        history_data[table_key].pop(0)

def parse_table_id(input_str):
    """Map tên bàn -> ID"""
    if input_str.isdigit():
        num = int(input_str)
        if 1 <= num <= 10:
            return num
    
    match = re.match(r'^C0?(\d+)$', input_str, re.IGNORECASE)
    if match:
        num = int(match.group(1))
        if 1 <= num <= 15:
            return 1000 + num
    
    if input_str.isdigit():
        num = int(input_str)
        if 1001 <= num <= 1015:
            return num
        if 1 <= num <= 10:
            return num
    
    return None

def fetch_table_info(table_id):
    """Hàm lấy thông tin bàn từ API gốc"""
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
    
    data = f"tableID={table_id}"
    
    try:
        response = requests.post(url, headers=headers, data=data, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        raise Exception(f"Lỗi fetch API: {str(e)}")

def calculate_recommended_bet(phien):
    """Random 1 lần duy nhất cho mỗi phiên"""
    global random_cache
    
    # Nếu đã có kết quả cho phiên này thì dùng lại
    if phien in random_cache:
        return random_cache[phien]
    
    # Chưa có -> random mới
    choices = ['BANKER', 'PLAYER', 'TIE']
    result = random.choice(choices)
    confidence = random.randint(50, 95)
    value = f"{result} {confidence}%"
    
    # Lưu lại cho phiên này
    random_cache[phien] = value
    
    # Giới hạn cache 200 phiên
    if len(random_cache) > 200:
        oldest_key = next(iter(random_cache))
        del random_cache[oldest_key]
    
    return value

def format_response(raw_data, table_id, table_name):
    """Format dữ liệu trả về"""
    # Xử lý raw_data nếu là list/tuple
    if isinstance(raw_data, (list, tuple)):
        raw_data = dict(raw_data) if raw_data else {}
    
    table_item = raw_data.get('tableItem', {})
    if isinstance(table_item, (list, tuple)):
        table_item = dict(table_item) if table_item else {}
    
    table_info = table_item.get('tableInfo', {})
    if isinstance(table_info, (list, tuple)):
        table_info = dict(table_info) if table_info else {}
    
    road_info = table_item.get('roadInfo', {})
    if isinstance(road_info, (list, tuple)):
        road_info = dict(road_info) if road_info else {}
    
    bet_info = table_item.get('betInfo', [])
    if not isinstance(bet_info, list):
        bet_info = []
    
    bet_limit = raw_data.get('betLimit', {})
    if isinstance(bet_limit, (list, tuple)):
        bet_limit = dict(bet_limit) if bet_limit else {}
    
    dealer_event = raw_data.get('dealerEvent', {})
    if isinstance(dealer_event, (list, tuple)):
        dealer_event = dict(dealer_event) if dealer_event else {}
    
    # Xác định trạng thái ván bài
    game_status = "Đang chờ"
    current_winner = None
    phien = table_info.get('gameRound', '?')
    
    message = dealer_event.get('message', {})
    if isinstance(message, (list, tuple)):
        message = dict(message) if message else {}
    
    if message:
        winner = message.get('winner')
        if winner == -1:
            game_status = "ĐANG CHIA"
        elif winner == 0:
            game_status = "PLAYER THẮNG"
            current_winner = "Player"
        elif winner == 1:
            game_status = "BANKER THẮNG"
            current_winner = "Banker"
        elif winner == 2:
            game_status = "HÒA"
            current_winner = "Tie"
    
    # Thống kê
    win_counts = road_info.get('winCounts', [])
    if not isinstance(win_counts, list):
        win_counts = []
    
    stats = {}
    if len(win_counts) > 17:
        total = win_counts[17] or 0
        stats = {
            'total': total,
            'player': win_counts[0] if len(win_counts) > 0 else 0,
            'banker': win_counts[1] if len(win_counts) > 1 else 0,
            'tie': win_counts[4] if len(win_counts) > 4 else 0
        }
    
    # 5 ván gần nhất
    recent_rounds = []
    big_eyes = road_info.get('bigEyes', [])
    if not isinstance(big_eyes, list):
        big_eyes = []
    
    if big_eyes:
        last_5 = big_eyes[-5:] if len(big_eyes) >= 5 else big_eyes
        for round_data in reversed(last_5):
            if isinstance(round_data, dict):
                result = round_data.get('resultDownRoad')
                winner = "Player" if result == "player" else ("Banker" if result == "banker" else "Tie")
                recent_rounds.append({'winner': winner})
    
    # Cập nhật lịch sử cho dự đoán
    table_key = f"{table_id}_{table_name}"
    if current_winner:
        update_history(table_key, current_winner, phien)
    
    # Thông tin cược
    bet_info_list = []
    if bet_info:
        for bet in bet_info:
            if isinstance(bet, dict) and bet.get('betCount', 0) > 0:
                bet_info_list.append({
                    'type': bet_type_names.get(bet.get('typeCode'), f"Loai{bet.get('typeCode')}"),
                    'count': bet.get('betCount'),
                    'amount': round(bet.get('currentBet', 0))
                })
    
    # Tổng cược
    total_bets = sum(bet.get('betCount', 0) for bet in bet_info) if bet_info else 0
    total_money = round(sum(bet.get('currentBet', 0) for bet in bet_info)) if bet_info else 0
    
    # Tính recommended_bet - random theo phiên
    recommended_bet = calculate_recommended_bet(phien) if phien != '?' else "Đang cập nhật"
    
    return {
        'table': table_name,
        'phien': phien,
        'status': game_status,
        'current_winner': current_winner or 'Đang chơi',
        'recommended_bet': recommended_bet,
        'bet_info': bet_info_list,
        'summary': {
            'shoe': table_info.get('gameShoe', '?'),
            'dealer': table_info.get('dealerName', '?'),
            'total_bets': total_bets,
            'total_amount': total_money,
            'min_bet': bet_limit.get('playerMinBet', 0),
            'max_bet': bet_limit.get('playerMaxBet', 0)
        },
        'stats_55': stats,
        'last_5': recent_rounds,
        'history_count': len(history_data.get(table_key, []))
    }

def refresh_table_data(table_id, table_name):
    """Hàm refresh dữ liệu cho một bàn"""
    try:
        raw_data = fetch_table_info(table_id)
        formatted_data = format_response(raw_data, table_id, table_name)
        cache[table_id] = {
            'data': formatted_data,
            'last_update': time.time()
        }
        print(f"✅ {datetime.now().strftime('%H:%M:%S')} | {table_name} | Ván: {formatted_data['phien']} | {formatted_data['status']}")
        return formatted_data
    except Exception as e:
        print(f"❌ {datetime.now().strftime('%H:%M:%S')} | {table_name} | Lỗi: {str(e)}")
        return None

def start_background_refresh():
    """Chạy background refresh cho TẤT CẢ bàn: 1-10 và C01-C15"""
    
    # Tạo danh sách tất cả bàn
    all_tables = []
    for i in range(1, 11):
        all_tables.append({'id': i, 'name': str(i)})
    for i in range(1, 16):
        all_tables.append({'id': 1000 + i, 'name': f'C{i:02d}'})
    
    print(f"📊 Khởi tạo {len(all_tables)} bàn...")
    
    # Refresh lần đầu
    for table in all_tables:
        refresh_table_data(table['id'], table['name'])
        time.sleep(0.3)  # Giảm delay để nhanh hơn
    
    print(f"✅ Đã khởi tạo xong {len(all_tables)} bàn")
    
    # Chạy refresh mỗi 3 giây cho TẤT CẢ bàn
    def refresh_loop():
        while True:
            time.sleep(3)
            for table in all_tables:
                refresh_table_data(table['id'], table['name'])
    
    refresh_thread = threading.Thread(target=refresh_loop, daemon=True)
    refresh_thread.start()

# API Endpoints
@app.route('/api/bcr/<id>', methods=['GET'])
def get_bcr(id):
    """Endpoint: /api/bcr/:id"""
    table_id = parse_table_id(id)
    if table_id is None:
        return jsonify({'error': f'ID không hợp lệ: {id}. Dùng: 1-10, C01-C15, 1001-1015'}), 400
    
    # Xác định tên bàn
    if table_id <= 10:
        table_name = str(table_id)
    elif 1001 <= table_id <= 1015:
        table_name = f"C{table_id - 1000}"
    else:
        table_name = str(table_id)
    
    # Kiểm tra cache
    cached = cache.get(table_id)
    if cached and (time.time() - cached['last_update']) < 3:
        return jsonify(cached['data'])
    
    # Fetch mới
    try:
        result = refresh_table_data(table_id, table_name)
        if result:
            return jsonify(result)
        else:
            return jsonify({'error': 'Không lấy được dữ liệu bàn'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/bcr/all', methods=['GET'])
def get_all_tables():
    """Endpoint lấy dữ liệu tất cả bàn: 1-10 và C01-C15"""
    
    all_tables = []
    for i in range(1, 11):
        all_tables.append({'id': i, 'name': str(i)})
    for i in range(1, 16):
        all_tables.append({'id': 1000 + i, 'name': f'C{i:02d}'})
    
    results = []
    
    for table in all_tables:
        table_id = table['id']
        table_name = table['name']
        
        cached = cache.get(table_id)
        if cached and (time.time() - cached['last_update']) < 5:
            data = cached['data']
        else:
            try:
                data = refresh_table_data(table_id, table_name)
                if not data:
                    continue
            except Exception as e:
                print(f"Lỗi bàn {table_name}: {str(e)}")
                continue
        
        last_round = data.get('last_5', [])
        ket_qua_truoc = last_round[0]['winner'] if last_round else "Chưa có"
        ket_qua_du_doan = data.get('recommended_bet', "Đang cập nhật")
        
        from datetime import timedelta
        utc_plus_7 = datetime.utcnow() + timedelta(hours=7)
        
        results.append({
            'ban': table_name,
            'phien': data.get('phien', '?'),
            'ket_qua_truoc': ket_qua_truoc,
            'ket_qua_du_doan': ket_qua_du_doan,
            'history_count': data.get('history_count', 0),
            'update_at': utc_plus_7.strftime('%Y-%m-%d %H:%M:%S')
        })
    
    def sort_key(item):
        name = item['ban']
        if name.startswith('C'):
            return (100, int(name[1:]))
        return (0, int(name))
    
    results.sort(key=sort_key)
    
    return jsonify(results)

@app.route('/api/tables', methods=['GET'])
def get_tables():
    """Endpoint lấy danh sách bàn đang theo dõi"""
    tables = []
    for table_id, value in cache.items():
        tables.append({
            'id': table_id,
            'name': value['data']['table'],
            'phien': value['data']['phien'],
            'status': value['data']['status'],
            'lastUpdate': datetime.fromtimestamp(value['last_update']).strftime('%H:%M:%S')
        })
    return jsonify({'tables': tables})

@app.route('/api/health', methods=['GET'])
def health_check():
    """Endpoint kiểm tra sức khỏe"""
    return jsonify({
        'status': 'running',
        'timestamp': datetime.now().isoformat(),
        'cached_tables': len(cache),
        'random_cache_size': len(random_cache)
    })

if __name__ == '__main__':
    # Khởi động background refresh cho TẤT CẢ bàn
    start_background_refresh()
    
    print("""
╔═══════════════════════════════════════════════════════════════╗
║           🎰 BACCARAT API - PORT 3999                         ║
╠═══════════════════════════════════════════════════════════════╣
║  🎲 RANDOM THEO PHIÊN - MỖI PHIÊN 1 KẾT QUẢ CỐ ĐỊNH          ║
║  📊 TẤT CẢ 25 BÀN: 1-10 và C01-C15                          ║
╠═══════════════════════════════════════════════════════════════╣
║  📌 API:                                                      ║
║   GET /api/bcr/C05      - Dự đoán bàn C05                    ║
║   GET /api/bcr/all      - Dự đoán tất cả bàn                 ║
║   GET /api/tables       - Danh sách bàn                      ║
║   GET /api/health       - Kiểm tra trạng thái                ║
╠═══════════════════════════════════════════════════════════════╣
║  🔄 Tự động refresh 25 bàn mỗi 3 giây                        ║
╚═══════════════════════════════════════════════════════════════╝
    """)
    
    app.run(host='0.0.0.0', port=PORT, debug=False, threaded=True)
