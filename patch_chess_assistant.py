# -*- coding: utf-8 -*-
"""
patch_chess_assistant.py — Trinh tu dong nang cap chess_assistant.py (v3.0 Idempotent)
Giu nguyen 100% Overlay kinh, Camera OpenCV, Bang 3 tab & Auto-Click Win32 goc,
nhung bo sung:
  1. Che do "HUMILIATE" (Humiliate 2300) tren GlassFrameWindow
  2. Tu dong nhan dien stockfish-windows-x86-64-universal.exe & UofTCSSLab__Maia3-23M offline
  3. Truyen sai lam doi thu (opp_sym / opp_acc) vao HumanLogicEngine v3.0 de kich hoat Predator Mode + Taunt HUD
  4. Nang cap chuot Win32 HumanAutoPlayer: Overshoot nhe + Fitts Law + Blunder Double-Take Hover
"""

import os
import sys

MARKER = "# [PHANTOM_V3_UPGRADE_APPLIED]"
TARGET_FILE = "chess_assistant.py"


def apply_patch_once(src: str, old: str, new: str, label: str, applied: list) -> str:
    if new in src:
        applied.append(f"[SKIP] {label} (da nang cap truoc do)")
        return src
    if old not in src:
        applied.append(f"[WARN] Khong tim thay moc cho: {label} (bo qua an toan)")
        return src
    applied.append(f"[OK]   {label}")
    return src.replace(old, new, 1)


def main():
    if not os.path.isfile(TARGET_FILE):
        print(f"[LOI] Khong tim thay {TARGET_FILE}!")
        sys.exit(1)

    with open(TARGET_FILE, "r", encoding="utf-8") as f:
        src = f.read()

    if MARKER in src:
        print("[OK] chess_assistant.py da duoc nang cap len Phantom v3.0 tu truoc!")
        return

    applied = []

    # 1. Import local_upgrade_bridge ngay sau human_logic
    src = apply_patch_once(
        src,
        "from human_logic import HumanLogicEngine",
        "from human_logic import HumanLogicEngine\n"
        "try:\n"
        "    import local_upgrade_bridge as _phantom_bridge\n"
        "except Exception:\n"
        "    _phantom_bridge = None",
        "Nap module local_upgrade_bridge",
        applied,
    )

    # 2. Them che do HUMILIATE vao ELO_PRESETS
    src = apply_patch_once(
        src,
        'ELO_PRESETS = ["HUMAN", "BOT"]',
        'ELO_PRESETS = ["HUMILIATE", "HUMAN", "BOT"]',
        "Them preset HUMILIATE vao ELO_PRESETS",
        applied,
    )

    # 3. Uu tien Stockfish Universal local trong find_stockfish
    src = apply_patch_once(
        src,
        'def find_stockfish(saved_path: str = "") -> str:',
        'def find_stockfish(saved_path: str = "") -> str:\n'
        '    if _phantom_bridge is not None:\n'
        '        _sf_uni = _phantom_bridge.find_stockfish_universal(saved_path)\n'
        '        if _sf_uni:\n'
        '            return _sf_uni',
        "Tu dong uu tien stockfish-windows-x86-64-universal.exe",
        applied,
    )

    # 4. Tu dong tim UofTCSSLab__Maia3-23M offline trong MaiaPolicy
    src = apply_patch_once(
        src,
        '        self.model_dir = os.path.join(BASE_DIR, "maia3_models")',
        '        self.model_dir = _phantom_bridge.resolve_local_maia3_23m_dir() if _phantom_bridge is not None else os.path.join(BASE_DIR, "maia3_models")',
        "Tu dong nhan thu muc UofTCSSLab__Maia3-23M offline",
        applied,
    )

    # 5. Giu che do HUMILIATE trong ChessBrain + luu trang thai sai lam doi thu & Blunder Double-Take
    src = apply_patch_once(
        src,
        '        self.elo_limit = "HUMAN"',
        '        self.elo_limit = "HUMILIATE"\n'
        '        self._last_opp_sym = ""\n'
        '        self._last_opp_ep_loss = 0.0\n'
        '        self.last_blunder_double_take = False\n'
        '        self.last_taunt_text = ""',
        "Khoi tao trang thai HUMILIATE & Double-Take trong ChessBrain",
        applied,
    )

    src = apply_patch_once(
        src,
        '    def set_strength(self, mode_val):\n        self.elo_limit = "BOT" if str(mode_val).upper() == "BOT" else "HUMAN"',
        '    def set_last_opp_review(self, opp_sym: str = "", opp_acc: float = 100.0):\n'
        '        self._last_opp_sym = str(opp_sym or "")\n'
        '        self._last_opp_ep_loss = max(0.0, min(0.65, (100.0 - float(opp_acc)) / 260.0))\n\n'
        '    def set_strength(self, mode_val):\n'
        '        _mv = str(mode_val).upper()\n'
        '        self.elo_limit = _mv if _mv in ("BOT", "HUMILIATE", "HUMAN") else "HUMAN"',
        "Ho tro set_strength('HUMILIATE') & set_last_opp_review",
        applied,
    )

    # 6. Truyen sf_eval_map + opp_ep_loss + opp_move_sym + humiliation_level vao HumanLogicEngine v3.0
    src = apply_patch_once(
        src,
        '            h_dec = self.human_logic.choose_move(\n'
        '                board, maia_logits, maia_ev_white=maia_ev, elo=eff_elo,\n'
        '                secs_left=secs_left, match_total_secs=match_total_secs,\n'
        '                book_ucis=bk_ucis, top_p=0.90,\n'
        '                opp_move_prob=opp_prob, opp_think_s=opp_think_s\n'
        '            )',
        '            _sign_h = 1.0 if board.turn == chess.WHITE else -1.0\n'
        '            _sf_map_h = {c.move.uci(): (float(c.eval_white) * _sign_h, None if c.mate is None else int(c.mate * _sign_h)) for c in sorted_true}\n'
        '            _hum_lvl = "humiliate" if str(self.elo_limit).upper() == "HUMILIATE" else "subtle"\n'
        '            h_dec = self.human_logic.choose_move(\n'
        '                board, maia_logits, maia_ev_white=maia_ev, elo=eff_elo,\n'
        '                secs_left=secs_left, match_total_secs=match_total_secs,\n'
        '                book_ucis=bk_ucis, top_p=0.90,\n'
        '                opp_move_prob=opp_prob, opp_think_s=opp_think_s,\n'
        '                sf_eval_map=_sf_map_h,\n'
        '                opp_ep_loss=getattr(self, "_last_opp_ep_loss", 0.0),\n'
        '                opp_move_sym=getattr(self, "_last_opp_sym", ""),\n'
        '                humiliation_level=_hum_lvl\n'
        '            )\n'
        '            self.last_blunder_double_take = bool(getattr(h_dec, "is_blunder_double_take", False)) if h_dec else False\n'
        '            self.last_taunt_text = str(getattr(h_dec, "taunt_text", "")) if h_dec else ""',
        "Ket noi Stockfish MultiPV + Sai lam doi thu vao HumanLogicEngine v3.0",
        applied,
    )

    src = apply_patch_once(
        src,
        '                HumanMoveSelector.last_move_meta = {"sym": sym, "tag": tag_vi, "color": hex_col}',
        '                _t_txt = getattr(h_dec, "taunt_text", "")\n'
        '                _c_tag = getattr(h_dec, "cruelty_tag", "")\n'
        '                if _c_tag:\n'
        '                    tag_vi = f"{tag_vi} • {_c_tag}"\n'
        '                if _t_txt:\n'
        '                    tag_vi = f"{tag_vi} | {_t_txt}"\n'
        '                HumanMoveSelector.last_move_meta = {"sym": sym, "tag": tag_vi, "color": hex_col}',
        "Hien thi Predator Tag & Cau ca khia len thanh HUD Overlay",
        applied,
    )

    # 7. Them muc "🔥 Humiliate 2300" vao ComboBox GlassFrameWindow & trang thai Mode
    src = apply_patch_once(
        src,
        '            if ev == "HUMAN":\n'
        '                self.cmb_elo.addItem("👤 Human 2300")',
        '            if ev == "HUMILIATE":\n'
        '                self.cmb_elo.addItem("🔥 Humiliate 2300")\n'
        '            elif ev == "HUMAN":\n'
        '                self.cmb_elo.addItem("👤 Human 2300")',
        "Them muc Humiliate 2300 tren GlassFrameWindow",
        applied,
    )

    src = apply_patch_once(
        src,
        '            if mode_val == "BOT":\n'
        '                msg = "🤖 Chế độ BOT: Thuần Stockfish + Giả lập con người tự làm (Tắt Maia3)"\n'
        '            else:',
        '            if mode_val == "BOT":\n'
        '                msg = "🤖 Chế độ BOT: Thuần Stockfish + Giả lập con người tự làm (Tắt Maia3)"\n'
        '            elif mode_val == "HUMILIATE":\n'
        '                msg = "🔥 Chế độ HUMILIATE: Giả lập Người Thật + Săn Sai Lầm Tàn Nhẫn + Blunder Double-Take"\n'
        '            else:',
        "Cap nhat thong bao che do HUMILIATE trong AssistantController",
        applied,
    )

    # 8. Noi ket qua evaluate_opponent_last_move vao analyzer.set_last_opp_review
    src = apply_patch_once(
        src,
        '                opp_tag, opp_mv_obj, opp_sym, opp_col, opp_acc = HumanMoveSelector.evaluate_opponent_last_move(\n'
        '                    b_an, prev_info, true_white_ev, mate_in\n'
        '                )',
        '                opp_tag, opp_mv_obj, opp_sym, opp_col, opp_acc = HumanMoveSelector.evaluate_opponent_last_move(\n'
        '                    b_an, prev_info, true_white_ev, mate_in\n'
        '                )\n'
        '                if hasattr(self.analyzer, "set_last_opp_review"):\n'
        '                    self.analyzer.set_last_opp_review(opp_sym, opp_acc)',
        "Truyen phan loai sai lam doi thu vao Predator Engine",
        applied,
    )

    # 9. Nang cap HumanAutoPlayer: them Overshoot nhe tren duong keo xa + Blunder Double-Take Hover truoc khi an quan treo
    src = apply_patch_once(
        src,
        '        if not pts or pts[-1] != (int(tx), int(ty)):\n'
        '            pts.append((int(tx), int(ty)))\n'
        '        return pts',
        '        if dist > 220.0 and cls._rng.random() < 0.42:\n'
        '            _ov = cls._rng.uniform(4.0, 10.5)\n'
        '            _ox = int(round(tx + ux * _ov + nx * cls._rng.gauss(0.0, 3.0)))\n'
        '            _oy = int(round(ty + uy * _ov + ny * cls._rng.gauss(0.0, 3.0)))\n'
        '            pts.append((_ox, _oy))\n'
        '            for _k in range(1, 5):\n'
        '                _f = _k / 4.0\n'
        '                pts.append((int(round(_ox + (tx - _ox) * _f)), int(round(_oy + (ty - _oy) * _f))))\n'
        '        if not pts or pts[-1] != (int(tx), int(ty)):\n'
        '            pts.append((int(tx), int(ty)))\n'
        '        return pts',
        "Nang cap quy dao chuot SigmaDrift voi Overshoot & Micro-Correction",
        applied,
    )

    src = apply_patch_once(
        src,
        '                                ok_mv = HumanAutoPlayer.execute_human_move(',
        '                                if _phantom_bridge is not None and getattr(self.analyzer, "last_blunder_double_take", False):\n'
        '                                    _phantom_bridge.execute_blunder_double_take_hover(\n'
        '                                        HumanAutoPlayer, m, roi_now, self.flipped,\n'
        '                                        lambda: not self.running or not self.auto_play or self.analysis_version != v or self.game_finished_reported\n'
        '                                    )\n'
        '                                ok_mv = HumanAutoPlayer.execute_human_move(',
        "Kich hoat pha re chuot Blunder Double-Take truoc khi an quan treo",
        applied,
    )

    src = f"{MARKER}\n{src}"
    with open(TARGET_FILE, "w", encoding="utf-8") as f:
        f.write(src)

    print("=== KET QUA TU DONG NANG CAP chess_assistant.py ===")
    for line in applied:
        print(" ", line)


if __name__ == "__main__":
    main()
