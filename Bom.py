import os
import sys
import gc
import re
import json
import asyncio
import threading
import time
import uuid
import random
import platform
import math

try:
    import requests
    import websockets
except ImportError:
    print("Đang tiến hành tự động cài đặt các thư viện cần thiết...")
    os.system(f"{sys.executable} -m pip install requests websockets")
    print("Cài đặt hoàn tất! Đang khởi động lại script...")
    os.execv(sys.executable, ['python'] + sys.argv)


class Col:
    RED = '\033[91m'
    CYAN = '\033[96m'
    YELLOW = '\033[93m'
    GREEN = '\033[92m'
    BRIGHT = '\033[1m'
    RESET = '\033[0m'

def print_banner_ltool():
    os.system('cls' if os.name == 'nt' else 'clear')
    print(Col.RED + Col.BRIGHT + r"""
██╗      ████████╗ ██████╗  ██████╗ ██╗
██║      ╚══██╔══╝██╔═══██╗██╔═══██╗██║
██║         ██║   ██║   ██║██║   ██║██║
██║         ██║   ██║   ██║██║   ██║██║
███████╗    ██║   ╚██████╔╝╚██████╔╝███████╗
╚══════╝    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝
    """ + Col.RESET)
    print(Col.CYAN + "="*60)
    print(f"{Col.YELLOW} 👤 ADMIN: {Col.BRIGHT}Lương Anh,Vĩ Luân{Col.RESET}")
    print(f"{Col.YELLOW} 📢 ZALO GROUP : {Col.BRIGHT}https://zalo.me/g/ljtglc229{Col.RESET}")
    print(f"{Col.YELLOW} 🛠️ PHIÊN BẢN : {Col.BRIGHT}V4 - TÍCH HỢP TRỐNG GÃY CHUỖI 4-5{Col.RESET}")
    print(Col.CYAN + "="*60 + Col.RESET)
    print("\n")


# ============================================================
#   SO SÁNH THUẬT TOÁN V2 (CŨ) vs V3 vs V4 (MỚI NHẤT)
# ============================================================
#
#  [V2 - CŨ] get_smart_cell:
#    - Tìm khớp CHÍNH XÁC chuỗi lịch sử (exact pattern match)
#    - Nếu không tìm thấy, fallback: chọn ô có "streak" kim cương dài nhất
#    - Nhược điểm:
#      * Exact match rất hiếm xảy ra với board 25 ô ngẫu nhiên
#      * Chỉ xét 1 yếu tố tại một thời điểm (pattern OR streak)
#      * Không tính trọng số thời gian (round cũ = round mới)
#      * Tiebreaker là random.choice() — thiếu tiêu chí phụ
#      * Bỏ qua tần suất xuất hiện mìn theo từng ô riêng lẻ
#
#  [V3] get_smart_cell (Hệ thống chấm điểm 4 nhân tố):
#    - NHÂN TỐ 1: Tần suất mìn toàn cục
#    - NHÂN TỐ 2: Chuỗi kim cương liên tiếp (x0.5/round)
#    - NHÂN TỐ 3: Trọng số thời gian (decay 0.85^i)
#    - NHÂN TỐ 4: Fuzzy pattern Jaccard ≥ 30%
#    - Nhược điểm: streak dài không bị giới hạn → over-weight
#                  chưa phát hiện vùng nguy hiểm streak 4-5
#
#  [V4 - MỚI NHẤT] get_smart_cell (Hệ thống chấm điểm 6 nhân tố):
#    - NHÂN TỐ 1: Tần suất mìn toàn cục          (x3.0)
#    - NHÂN TỐ 2: Streak kim cương, giới hạn 10   (x0.4/round)
#    - NHÂN TỐ 3: Trọng số thời gian decay 0.85   (penalty x2.0)
#    - NHÂN TỐ 4: Fuzzy Jaccard ≥ 30%             (penalty x5.0*sim)
#    - NHÂN TỐ 5: [MỚI] Vùng nguy hiểm streak 4-5 → PENALTY x3.0
#                 Ô đang có streak = 4 hoặc 5 liên tiếp → sắp gãy
#    - NHÂN TỐ 6: [MỚI] Chu kỳ gãy lặp lại 4-5   → PENALTY x4.0
#                 Nếu >60% lịch sử chu kỳ của ô gãy ở 4-5
#                 và đang đúng pha → penalty cực mạnh
#                 + BONUS +2.5 nếu ô vừa thoát mìn (≤2 round)
# ============================================================


class TurboMinesBot:
    def __init__(self, external_token, visitor_id, settings):
        self.user_id = "termux_user"
        self.settings = settings
        
        self.external_token = external_token
        self.visitor_id = visitor_id
        self.cid = "bitgame"
        self.game_id = "turbomines"
        self.currency = "bld"
        
        self.jwt_token = ""
        self.api_key = ""
        self.balance = 0
        
        self.client_seed = str(uuid.uuid4())
        self.nonce = 1
        
        self.mines_count = int(self.settings.get('mines_count', 1))
        self.target_clicks = int(self.settings.get('target_clicks', 4))
        
        self.history_file = f"history_v4_{self.user_id}_m{self.mines_count}_c{self.target_clicks}.json"
        self.history_rounds = self.load_history()
        
        self.session = requests.Session()
        
        try:
            self.real_ip = requests.get('https://api.ipify.org', timeout=5).text.strip()
        except Exception:
            self.real_ip = "127.0.0.1"
            
        sys_os = platform.system()
        sys_release = platform.release()
        
        if sys_os == "Windows":
            self.user_agent = f"Mozilla/5.0 (Windows NT {sys_release}; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            self.device_type = "desktop"
            sec_platform = "Windows"
        elif sys_os == "Darwin":
            self.user_agent = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            self.device_type = "desktop"
            sec_platform = "macOS"
        elif sys_os == "Linux" and "aarch" in platform.machine().lower():
            self.user_agent = "Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36"
            self.device_type = "mobile"
            sec_platform = "Android"
        else:
            self.user_agent = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            self.device_type = "desktop"
            sec_platform = "Linux"
            
        self.headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "User-Agent": self.user_agent,
            "Sec-Ch-Ua": '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"',
            "Sec-Ch-Ua-Mobile": "?1" if self.device_type == "mobile" else "?0",
            "Sec-Ch-Ua-Platform": f'"{sec_platform}"',
            "X-Forwarded-For": self.real_ip,
            "X-Real-IP": self.real_ip,
            "Client-IP": self.real_ip,
            "Origin": "https://turbomines.turbogg4u.online",
            "Referer": "https://turbomines.turbogg4u.online/"
        }
        
        self.session.headers.update(self.headers)
        self.is_running = False

    def console_send(self, text):
        try:
            clean_text = re.sub(r'<[^>]+>', '', text)
            print(clean_text)
            print("-" * 40)
        except Exception as e:
            print(f"Lỗi in log: {e}")

    def load_history(self):
        try:
            with open(self.history_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return []

    def save_history(self):
        try:
            with open(self.history_file, 'w', encoding='utf-8') as f:
                json.dump(self.history_rounds, f, indent=4)
        except Exception:
            pass

    def login(self):
        self.console_send("🔄 Đang tiến hành đồng bộ thông tin tài khoản...")
        url = "https://turbomines.turbogg4u.online/api/common/profile"
        payload = {
            "token": self.external_token,
            "cid": self.cid,
            "gameId": self.game_id,
            "visitorId": self.visitor_id
        }
        
        try:
            res = self.session.post(url, headers=self.headers, json=payload)
            data = res.json()
            
            if "token" not in data:
                return False

            self.jwt_token = data.get("token")
            self.api_key = data.get("id")
            self.balance = float(data.get("balance", 0))
            
            self.headers["authorization"] = self.jwt_token
            self.headers["apikey"] = self.api_key
            self.session.headers.update({"authorization": self.jwt_token, "apikey": self.api_key})
            
            return True
        except Exception as e:
            return False

    async def _ws_task(self):
        url = "wss://turbomines.turbogg4u.online/connection/websocket"
        payload = {
            "params": {
                "token": self.jwt_token,
                "name": "js"
            },
            "id": 1
        }
        
        extra_headers = {
            "User-Agent": self.user_agent,
            "X-Forwarded-For": self.real_ip,
            "X-Real-IP": self.real_ip
        }
        
        while self.is_running:
            try:
                async with websockets.connect(url, extra_headers=extra_headers) as ws:
                    await ws.send(json.dumps(payload))
                    print(f"[*] Đã kết nối WSS định danh máy chủ thành công.")
                    
                    async def heartbeat():
                        while self.is_running:
                            await asyncio.sleep(10)
                            try:
                                await ws.send("2")
                            except:
                                break
                                
                    heartbeat_task = asyncio.create_task(heartbeat())
                    
                    while self.is_running:
                        try:
                            res = await asyncio.wait_for(ws.recv(), timeout=15)
                        except asyncio.TimeoutError:
                            continue
                        except:
                            break
                    heartbeat_task.cancel()
                            
            except Exception as e:
                if self.is_running:
                    await asyncio.sleep(5)

    def start_wss_thread(self):
        def run_asyncio_loop():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self._ws_task())
            
        t = threading.Thread(target=run_asyncio_loop, daemon=True)
        t.start()
        time.sleep(2)

    def update_mine_history(self, round_id, mines):
        if isinstance(mines, list) and len(mines) > 0:
            diamonds = [c for c in range(25) if c not in mines]
            
            record = {
                "round_id": round_id,
                "mines_count": self.mines_count,
                "mines": mines,
                "diamonds": diamonds
            }
            
            self.history_rounds.append(record)
            if len(self.history_rounds) > 10000:
                self.history_rounds.pop(0)
            self.save_history()

    # ──────────────────────────────────────────────────────────
    #  [V2 - GIỮ LẠI ĐỂ SO SÁNH] Logic cũ - Exact pattern match
    # ──────────────────────────────────────────────────────────
    def get_smart_cell_v2_legacy(self, exclude_cells=None):
        """
        LOGIC CŨ (V2): Tìm khớp chính xác chuỗi lịch sử mìn.
        Nếu không tìm được, fallback sang streak kim cương.
        Nhược điểm: exact match rất hiếm, không tính trọng số thời gian.
        """
        if exclude_cells is None:
            exclude_cells = []
            
        valid_cells = [c for c in range(25) if c not in exclude_cells]
        relevant_history = [h for h in self.history_rounds if h.get("mines_count") == self.mines_count]
        history_len = len(relevant_history)
        
        if history_len < 2:
            return self._get_longest_diamond_streak(relevant_history, valid_cells)

        max_depth = min(5, history_len - 1)
        for depth in range(max_depth, 0, -1):
            recent_pattern = [set(h["mines"]) for h in relevant_history[-depth:]]
            forbidden_cells = set()
            found_exact_match = False
            
            for i in range(history_len - depth):
                past_pattern = [set(h["mines"]) for h in relevant_history[i:i+depth]]
                if past_pattern == recent_pattern:
                    found_exact_match = True
                    next_round_mines = relevant_history[i+depth]["mines"]
                    forbidden_cells.update(next_round_mines)
            
            if found_exact_match:
                strictly_safe_candidates = [c for c in valid_cells if c not in forbidden_cells]
                if strictly_safe_candidates:
                    return self._get_longest_diamond_streak(relevant_history, strictly_safe_candidates)
                    
        return self._get_longest_diamond_streak(relevant_history, valid_cells)

    def _get_longest_diamond_streak(self, relevant_history, candidates):
        """Dùng cho V2 legacy: chọn ô có chuỗi kim cương liên tiếp dài nhất."""
        best_cells = []
        max_streak = -1
        
        for c in candidates:
            streak = 0
            for round_data in reversed(relevant_history):
                if c in round_data.get("diamonds", []):
                    streak += 1
                else:
                    break 
            
            if streak > max_streak:
                max_streak = streak
                best_cells = [c]
            elif streak == max_streak:
                best_cells.append(c)
                
        return random.choice(best_cells) if best_cells else candidates[0]

    # ──────────────────────────────────────────────────────────
    #  [V4 - NÂNG CẤP] Hệ thống chấm điểm 6 nhân tố
    #  Tích hợp Trống Gãy Chuỗi 4-5
    # ──────────────────────────────────────────────────────────
    def _compute_streak_profile(self, cell, relevant_history):
        """
        Tính profile chuỗi cho 1 ô:
          - current_streak : số round kim cương LIÊN TIẾP gần nhất
          - streak_before_break : độ dài chuỗi kim cương trước lần gãy gần nhất
          - rounds_since_break : số round đã trôi qua kể từ lần gãy gần nhất
          - cycle_lengths : danh sách độ dài chuỗi kim cương qua từng chu kỳ
        """
        current_streak = 0
        counting_current = True
        streak_before_break = 0
        rounds_since_break = 0
        found_break = False
        cycle_lengths = []

        temp_streak = 0
        for j, record in enumerate(reversed(relevant_history)):
            is_diamond = cell in record.get("diamonds", [])

            if counting_current:
                if is_diamond:
                    current_streak += 1
                else:
                    counting_current = False
                    rounds_since_break = j + 1
                    found_break = True
            else:
                if is_diamond:
                    if not found_break:
                        pass
                    streak_before_break += 1
                    temp_streak += 1
                else:
                    if temp_streak > 0:
                        cycle_lengths.append(temp_streak)
                    temp_streak = 0
                    found_break = True

        if temp_streak > 0:
            cycle_lengths.append(temp_streak)

        return {
            "current_streak": current_streak,
            "streak_before_break": streak_before_break,
            "rounds_since_break": rounds_since_break,
            "found_break": found_break,
            "cycle_lengths": cycle_lengths
        }

    def get_smart_cell(self, exclude_cells=None):
        """
        LOGIC MỚI (V4): Chấm điểm đa nhân tố – 6 nhân tố cộng dồn.

          1. Tần suất mìn toàn cục         (weight x3.0)
          2. Chuỗi kim cương liên tiếp       (weight x0.4/round, giới hạn 10)
          3. Trọng số thời gian decay 0.85   (penalty x2.0)
          4. Fuzzy pattern Jaccard ≥ 30%     (penalty x5.0 * sim)
          5. [MỚI] Gãy chuỗi nguy hiểm 4-5  (penalty x3.0 nếu streak ∈ [4,5])
          6. [MỚI] Chu kỳ gãy lặp lại 4-5   (penalty x4.0 nếu đúng pha chu kỳ)
                   + Bonus ô vừa thoát mìn   (+2.5 nếu gãy 1-2 round trước)

        Chọn ô điểm CAO NHẤT → dứt khoát, không random.
        """
        if exclude_cells is None:
            exclude_cells = []

        valid_cells = [c for c in range(25) if c not in exclude_cells]
        relevant_history = [h for h in self.history_rounds if h.get("mines_count") == self.mines_count]
        history_len = len(relevant_history)

        if history_len == 0:
            return random.choice(valid_cells)

        scores = {c: 0.0 for c in valid_cells}

        # ── NHÂN TỐ 1: Tần suất mìn toàn cục ──────────────────
        # Ô bị mìn nhiều lần trong lịch sử → điểm thấp
        mine_counts = {c: 0 for c in range(25)}
        for record in relevant_history:
            for m in record.get("mines", []):
                mine_counts[m] = mine_counts.get(m, 0) + 1

        for c in valid_cells:
            mine_rate = mine_counts[c] / history_len
            scores[c] += (1.0 - mine_rate) * 3.0

        # ── NHÂN TỐ 2: Chuỗi kim cương liên tiếp ──────────────
        # Tính streak nhưng giới hạn tối đa 10 để tránh over-weight
        for c in valid_cells:
            streak = 0
            for record in reversed(relevant_history):
                if c in record.get("diamonds", []):
                    streak += 1
                else:
                    break
            capped_streak = min(streak, 10)
            scores[c] += capped_streak * 0.4

        # ── NHÂN TỐ 3: Trọng số thời gian (exponential decay) ──
        decay = 0.85
        for i, record in enumerate(reversed(relevant_history)):
            weight = decay ** i
            for m in record.get("mines", []):
                if m in scores:
                    scores[m] -= weight * 2.0

        # ── NHÂN TỐ 4: Fuzzy pattern matching (Jaccard) ────────
        SIMILARITY_THRESHOLD = 0.30
        max_depth = min(5, history_len - 1)
        best_sim_overall = 0.0
        best_predicted_mines = set()

        for depth in range(max_depth, 0, -1):
            recent_mines = [set(h["mines"]) for h in relevant_history[-depth:]]
            for i in range(history_len - depth):
                past_mines = [set(h["mines"]) for h in relevant_history[i:i+depth]]
                sims = []
                for r, p in zip(recent_mines, past_mines):
                    union = r | p
                    inter = r & p
                    sims.append(len(inter) / len(union) if union else 1.0)
                avg_sim = sum(sims) / len(sims)
                if avg_sim >= SIMILARITY_THRESHOLD and avg_sim > best_sim_overall:
                    best_sim_overall = avg_sim
                    best_predicted_mines = set(relevant_history[i + depth]["mines"])

        if best_predicted_mines:
            for m in best_predicted_mines:
                if m in scores:
                    scores[m] -= best_sim_overall * 5.0

        # ── NHÂN TỐ 5 & 6: TRỐNG GÃY CHUỖI 4-5 [MỚI] ─────────
        #
        #  Phân tích 3 tình huống gãy chuỗi cho từng ô:
        #
        #  [A] Streak hiện tại ∈ [4, 5] → "VÙNG NGUY HIỂM"
        #      Xác suất gãy chuỗi tăng vọt → PENALTY x3.0
        #
        #  [B] Ô vừa gãy chuỗi (mìn 1-2 round gần nhất) và chuỗi
        #      trước khi gãy đúng 4-5 → "VỪA THOÁT HIỂM"
        #      Ít có khả năng bị mìn liên tiếp → BONUS +2.5
        #
        #  [C] Ô có CHU KỲ GÃY LẶP LẠI đều đặn mỗi 4-5 round
        #      (từ lịch sử cycle_lengths) VÀ đang ở round [4,5]
        #      của chu kỳ mới → "ĐÚNG PHA GÃY" → PENALTY x4.0
        # ────────────────────────────────────────────────────────
        STREAK_DANGER_MIN = 4
        STREAK_DANGER_MAX = 5

        for c in valid_cells:
            prof = self._compute_streak_profile(c, relevant_history)
            cur  = prof["current_streak"]
            sbr  = prof["streak_before_break"]
            rsb  = prof["rounds_since_break"]
            cycs = prof["cycle_lengths"]

            # [A] Vùng nguy hiểm: streak hiện tại = 4 hoặc 5
            if STREAK_DANGER_MIN <= cur <= STREAK_DANGER_MAX:
                # Penalty tỉ lệ thuận với độ sâu (4 nhẹ hơn 5)
                danger_weight = 1.0 + (cur - STREAK_DANGER_MIN) * 0.5
                scores[c] -= danger_weight * 3.0

            # [B] Vừa thoát hiểm: gãy ≤ 2 round trước, chuỗi trước gãy = 4-5
            if prof["found_break"] and rsb <= 2 and STREAK_DANGER_MIN <= sbr <= STREAK_DANGER_MAX:
                scores[c] += 2.5

            # [C] Chu kỳ lặp lại: phần lớn cycle trong lịch sử đều ∈ [4,5]
            if len(cycs) >= 2:
                danger_cycles = [l for l in cycs if STREAK_DANGER_MIN <= l <= STREAK_DANGER_MAX]
                cycle_ratio = len(danger_cycles) / len(cycs)

                # Nếu >60% lịch sử chu kỳ của ô này đều gãy ở 4-5
                if cycle_ratio > 0.60:
                    avg_cycle = sum(cycs) / len(cycs)
                    # Kiểm tra ô đang ở đúng pha gãy dự đoán
                    if abs(cur - avg_cycle) <= 1:
                        scores[c] -= cycle_ratio * 4.0

        # ── QUYẾT ĐỊNH: ô điểm cao nhất ────────────────────────
        best_cell = max(valid_cells, key=lambda c: scores[c])
        return best_cell

    # ──────────────────────────────────────────────────────────
    #  Các hàm API (giữ nguyên)
    # ──────────────────────────────────────────────────────────
    def create_game(self, amount, mines_count):
        url = "https://turbomines.turbogg4u.online/api/games/create"
        payload = {
            "clientSeed": self.client_seed,
            "nonce": self.nonce,
            "size": mines_count,
            "deskSize": 25,
            "theme": self.game_id
        }
        res = self.session.post(url, headers=self.headers, json=payload)
        try:
            data = res.json()
            if "roundId" in data:
                self.nonce += 1
                return data["roundId"]
            return None
        except ValueError:
            return None

    def click_cell(self, round_id, index, amount):
        url = "https://turbomines.turbogg4u.online/api/bets/place"
        click_headers = self.headers.copy()
        click_headers["metadata"] = '{"device":"mobile","manual":true}'
        
        payload = {
            "theme": self.game_id,
            "roundId": round_id,
            "index": index,
            "clientSeed": self.client_seed,
            "nonce": self.nonce - 1,
            "amount": amount,
            "currency": self.currency
        }
            
        res = self.session.post(url, headers=click_headers, json=payload)
        try:
            data = res.json()
            if data.get("status") == 1:
                return "safe", data
            elif data.get("status") == 0 or data.get("result") == "lost":
                return "lost", data
            else:
                return "error", data
        except ValueError:
            return "error", {"error": "Lỗi định dạng JSON từ Server"}

    def cashout(self, round_id):
        url = "https://turbomines.turbogg4u.online/api/bets/cashout"
        payload = {"gameId": round_id}
        res = self.session.post(url, headers=self.headers, json=payload)
        try:
            data = res.json()
            if data.get("result") == "won":
                payout = data.get('payout', 0)
                mines = data.get('mines', [])
                return True, mines, payout
            return False, [], 0
        except ValueError:
            return False, [], 0

    def fetch_real_balance(self):
        url = "https://turbomines.turbogg4u.online/api/common/profile"
        payload = {
            "token": self.external_token,
            "cid": self.cid,
            "gameId": self.game_id,
            "visitorId": self.visitor_id
        }
        try:
            res = self.session.post(url, headers=self.headers, json=payload, timeout=10)
            data = res.json()
            if "balance" in data:
                return float(data["balance"])
        except Exception as e:
            pass
        return None

    def start_bot_loop(self):
        self.is_running = True
        
        s = self.settings
        initial_bet = s['initial_bet']
        loss_multiplier = s['loss_multiplier']
        wait_min, wait_max = s['wait_min'], s['wait_max']
        wait_loss_min, wait_loss_max = s['wait_loss_min'], s['wait_loss_max']
        max_capital = s.get('max_capital', self.balance)
        
        target_clicks = self.target_clicks
        mines_count = self.mines_count
        
        total_wins = 0
        total_losses = 0
        current_win_streak = 0
        current_loss_streak = 0
        max_win_streak = 0
        max_loss_streak = 0
        
        current_bet_amount = initial_bet
        round_number = 1
        
        initial_balance = float(self.balance)
        current_balance = float(self.balance)
        
        self.console_send(
            f"🚀 Bot V4 đã bắt đầu chạy!\n"
            f"⚙️ Chế độ: {mines_count} Bom - Mở {target_clicks} Ô\n"
            f"🧠 Thuật toán: V4 – 6 Nhân Tố + Trống Gãy Chuỗi 4-5\n"
            f"💰 Vốn tham gia: {max_capital:.2f}\n"
            f"🍀 Chúc bạn may mắn."
        )

        while self.is_running:
            try:
                played_bet_amount = current_bet_amount
                
                virtual_loss = (initial_balance - current_balance) + played_bet_amount
                if virtual_loss > max_capital + 0.1: 
                    self.console_send(
                        f"🛑 CẢNH BÁO: Ván tiếp theo cần cược {played_bet_amount:.2f}, "
                        f"nhưng bạn chỉ còn {max_capital - (initial_balance - current_balance):.2f} "
                        f"trong mức vốn cấp phép. TỰ ĐỘNG DỪNG BẢO TOÀN VỐN!"
                    )
                    self.is_running = False
                    break

                formatted_bet_amount = int(played_bet_amount)
                
                round_id = self.create_game(formatted_bet_amount, mines_count)
                if not round_id:
                    self.console_send("❌ Lỗi tạo ván mới. Đang thử lại...")
                    time.sleep(5)
                    continue
                    
                time.sleep(1)
                
                round_won = False
                cells_clicked = 0
                safe_cells = []
                status = "safe"
                last_result_data = None
                error_occurred = False
                error_data = {}
                
                for i in range(target_clicks):
                    if not self.is_running: break
                    
                    delay_between = random.randint(4, 6) if i > 0 else 0
                    if i > 0:
                        time.sleep(delay_between)
                    
                    cell = self.get_smart_cell(exclude_cells=safe_cells)
                    
                    status, result_data = self.click_cell(round_id, index=cell, amount=formatted_bet_amount)
                    last_result_data = result_data
                    
                    if status == "safe":
                        safe_cells.append(cell)
                        cells_clicked += 1
                    elif status == "lost":
                        break
                    else: 
                        error_occurred = True
                        error_data = result_data
                        break
                
                if not self.is_running: break

                if error_occurred:
                    self.console_send(
                        f"⚠️ MÁY CHỦ TỪ CHỐI LỆNH CƯỢC (Báo lỗi: {error_data})\n"
                        f"🔄 Hủy ván này và tự động bắt đầu lại..."
                    )
                    time.sleep(4)
                    continue
                
                past_mines = []
                payout = 0
                
                if status == "safe" and cells_clicked == target_clicks:
                    time.sleep(1)
                    success, past_mines, payout = self.cashout(round_id)
                    if success and past_mines:
                        self.update_mine_history(round_id, past_mines)
                        round_won = True
                    else:
                        self.console_send("⚠️ LỖI CASHOUT! Bỏ qua ván lỗi...")
                        time.sleep(4)
                        continue
                elif status == "lost":
                    past_mines = last_result_data.get('mines', [])
                    if past_mines:
                        self.update_mine_history(round_id, past_mines)
                
                wait_for_server = random.randint(8, 15)
                time.sleep(wait_for_server)
                
                real_balance = self.fetch_real_balance()
                if real_balance is not None:
                    current_balance = real_balance
                else:
                    time.sleep(2)
                    retry_balance = self.fetch_real_balance()
                    if retry_balance is not None:
                        current_balance = retry_balance

                if round_won:
                    total_wins += 1
                    current_win_streak += 1
                    current_loss_streak = 0
                    if current_win_streak > max_win_streak: max_win_streak = current_win_streak
                    current_bet_amount = initial_bet
                    delay_time = random.randint(wait_min, wait_max)
                    status_text = "🟢 THẮNG"
                else:
                    total_losses += 1
                    current_loss_streak += 1
                    current_win_streak = 0
                    if current_loss_streak > max_loss_streak: max_loss_streak = current_loss_streak
                    current_bet_amount = played_bet_amount * loss_multiplier
                    delay_time = random.randint(wait_loss_min, wait_loss_max)
                    status_text = "🔴 THUA"

                profit_loss = current_balance - initial_balance
                pl_icon = "💵" if profit_loss >= 0 else "📉"
                
                report = (
                    f"🎲 Ván {round_number} | {status_text}\n"
                    f"💵 Cược gốc: {int(initial_bet)}\n"
                    f"💵 Cược ván này: {formatted_bet_amount}\n"
                    f"🔍 Ô đã mở: {safe_cells}\n"
                    f"💣 Mìn: {past_mines}\n\n"
                    f"📊 THỐNG KÊ:\n"
                    f"Số dư gốc: {initial_balance:.4f}\n"
                    f"Số dư hiện tại: {current_balance:.4f}\n"
                    f"Lãi/Lỗ: {pl_icon} {profit_loss:.4f}\n"
                    f"Win: {total_wins} | Lose: {total_losses}\n"
                    f"Max Win: {max_win_streak} | Max Lose: {max_loss_streak}\n\n"
                    f"⏳ Đang nghỉ {delay_time}s..."
                )
                self.console_send(report)
                
                gc.collect() 
                time.sleep(delay_time)
                round_number += 1
                
            except Exception as e:
                self.console_send(f"⚠️ Lỗi Vòng Lặp: {e}. Đang thử lại sau 5s...")
                time.sleep(5)


def get_input_float(prompt):
    while True:
        try:
            val = float(input(prompt))
            return val
        except ValueError:
            print("❌ Lỗi: Bạn phải nhập một số. Vui lòng thử lại!")

def get_input_int(prompt, min_val=None, max_val=None):
    while True:
        try:
            val = int(input(prompt))
            if min_val is not None and val < min_val:
                print(f"❌ Lỗi: Số phải lớn hơn hoặc bằng {min_val}. Vui lòng thử lại!")
                continue
            if max_val is not None and val > max_val:
                print(f"❌ Lỗi: Số phải nhỏ hơn hoặc bằng {max_val}. Vui lòng thử lại!")
                continue
            return val
        except ValueError:
            print("❌ Lỗi: Bạn phải nhập một số nguyên. Vui lòng thử lại!")

def main_setup():
    print_banner_ltool()
    
    token = ""
    visitor_id = ""
    while True:
        try:
            print("📝 Bước 1: Vui lòng dán thông tin JSON tài khoản (chứa token, visitorId...):")
            json_text = input(">> ")
            parsed_data = json.loads(json_text.strip())
            token = parsed_data.get("token", "")
            visitor_id = parsed_data.get("visitorId", "")
            if token and visitor_id:
                break
            else:
                print("❌ JSON thiếu 'token' hoặc 'visitorId'. Vui lòng dán lại.\n")
        except Exception:
            print("❌ Định dạng JSON không hợp lệ! Vui lòng copy chuẩn xác và dán lại.\n")

    print("\n🔄 Đang kết nối server để kiểm tra số dư ...")
    temp_bot = TurboMinesBot(token, visitor_id, {})
    if not temp_bot.login():
        print("❌ Kết nối thất bại hoặc Token chết. Vui lòng lấy lại JSON mới và chạy lại.")
        sys.exit(0)
    
    real_balance = temp_bot.balance
    print(f"✅ TÀI KHOẢN HỢP LỆ. SỐ DƯ HIỆN TẠI: {real_balance} BLD\n")

    print("LỰA CHỌN PHƯƠNG THỨC CƯỢC")
    print("1. Cài đặt cược thủ công")
    print("2. Tự động chia tay cược")
    mode = get_input_int(">> Lựa chọn của bạn (1 hoặc 2): ", 1, 2)
    
    initial_bet = 0
    loss_multiplier = 0.0
    max_capital = real_balance

    if mode == 1:
        initial_bet = get_input_int("\n📝 Nhập số tiền cược ban đầu (tối thiểu 100): ")
        if initial_bet < 100:
            print("⚠️ Cảnh báo: Game yêu cầu mức cược tối thiểu 100 BLD.")
        loss_multiplier = get_input_float("📝 Nhập hệ số nhân sau khi THUA (ví dụ: 2.0): ")
    else:
        print("\n⚙️ CÀI ĐẶT CHIA VỐN TỰ ĐỘNG ⚙️")
        max_capital = get_input_float(f"📝 Nhập số vốn bạn cho phép bot sử dụng (Tối đa {real_balance}): ")
        if max_capital > real_balance:
            print(f"⚠️ Số vốn vượt quá số dư thực! Tự động điều chỉnh về: {real_balance}")
            max_capital = real_balance
            
        hands = get_input_int("📝 Bạn muốn chia vốn này làm bao nhiêu tay (ván thua liên tiếp): ", 1)
        loss_multiplier = get_input_float("📝 Nhập hệ số nhân sau khi thua (x sau thua): ")
        
        if loss_multiplier == 1:
            initial_bet = max_capital / hands
        else:
            initial_bet = max_capital * (loss_multiplier - 1) / ((loss_multiplier ** hands) - 1)
            
        initial_bet = int(initial_bet)
        print(f"\n✅ KẾT QUẢ TÍNH TOÁN: Bot sẽ đánh tay đầu là {initial_bet} BLD")
        
        if initial_bet < 100:
            print("❌ LỖI NGHIÊM TRỌNG: Mức cược tay đầu tính ra nhỏ hơn 100 BLD!")
            print("💡 Hãy tăng số vốn, giảm số tay, hoặc giảm hệ số nhân.")
            sys.exit(0)

    wait_min = get_input_int("\n📝 Nhập thời gian nghỉ TỐI THIỂU sau ván THẮNG (giây): ", min_val=0)
    wait_max = get_input_int("📝 Nhập thời gian nghỉ TỐI ĐA sau ván THẮNG (giây): ", min_val=wait_min)
    wait_loss_min = get_input_int("📝 Nhập thời gian nghỉ TỐI THIỂU sau ván THUA (giây): ", min_val=0)
    wait_loss_max = get_input_int("📝 Nhập thời gian nghỉ TỐI ĐA sau ván THUA (giây): ", min_val=wait_loss_min)
    mines_count = get_input_int("📝 Bạn muốn chơi map bao nhiêu QUẢ BOM? (Nhập từ 1 đến 6): ", min_val=1, max_val=6)
    target_clicks = get_input_int("📝 Mỗi ván muốn MỞ BAO NHIÊU Ô? (Nhập từ 1 đến 6): ", min_val=1, max_val=6)

    settings = {
        'token': token,
        'visitorId': visitor_id,
        'initial_bet': initial_bet,
        'loss_multiplier': loss_multiplier,
        'wait_min': wait_min,
        'wait_max': wait_max,
        'wait_loss_min': wait_loss_min,
        'wait_loss_max': wait_loss_max,
        'mines_count': mines_count,
        'target_clicks': target_clicks,
        'max_capital': max_capital
    }
    
    print("\n⚙️ HỆ THỐNG ĐANG KHỞI TẠO VÀ ÁP DỤNG THUẬT TOÁN V4...")
    
    bot = TurboMinesBot(
        external_token=settings['token'],
        visitor_id=settings['visitorId'],
        settings=settings
    )
    
    if bot.login():
        bot.start_wss_thread()
        bot.start_bot_loop()
    else:
        print("\n❌ Khởi tạo thất bại do lỗi đăng nhập. Vui lòng chạy lại script.")

if __name__ == "__main__":
    try:
        main_setup()
    except KeyboardInterrupt:
        print("\n🛑 Đã nhận lệnh dừng (Ctrl+C). Thoát chương trình...")
        sys.exit(0)
