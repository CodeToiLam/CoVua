import React, { useRef } from 'react';
import { Flag, Flame, ImagePlus, RotateCcw, X } from 'lucide-react';
import { Color } from 'chess.js';
import { PERSONA_ARCHETYPES } from '../../engine/humanMimicry';
import type { ChatLanguage } from '../../engine/humiliationEngine';

interface SettingsDrawerProps {
  open: boolean;
  onClose: () => void;
  playerColor: Color;
  onChangeColor: (color: Color) => void;
  botElo: number;
  onChangeElo: (elo: number) => void;
  timeControlMins: number;
  onChangeTimeControl: (mins: number) => void;
  selectedArchetype: string;
  onChangeArchetype: (arch: string) => void;
  chatLang: ChatLanguage;
  onToggleChatLang: () => void;
  aiChatEnabled: boolean;
  onToggleAiChat: () => void;
  sketchArrowsEnabled: boolean;
  onToggleSketchArrows: () => void;
  customPortraitUrl: string | null;
  onUploadCustomPortrait: (file: File) => void;
  onResetCustomPortrait: () => void;
  onBlunderDemo: () => void;
  onResign: () => void;
  onPause: () => void;
}

export const SettingsDrawer: React.FC<SettingsDrawerProps> = ({
  open,
  onClose,
  playerColor,
  onChangeColor,
  botElo,
  onChangeElo,
  timeControlMins,
  onChangeTimeControl,
  selectedArchetype,
  onChangeArchetype,
  chatLang,
  onToggleChatLang,
  aiChatEnabled,
  onToggleAiChat,
  sketchArrowsEnabled,
  onToggleSketchArrows,
  customPortraitUrl,
  onUploadCustomPortrait,
  onResetCustomPortrait,
  onBlunderDemo,
  onResign,
  onPause,
}) => {
  const fileRef = useRef<HTMLInputElement | null>(null);
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/65"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Cài đặt ván đấu"
      data-testid="settings-drawer"
    >
      <div
        className="w-full max-w-[360px] h-full bg-[#18181b] border-l border-[#27272a] flex flex-col overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 h-14 border-b border-[#27272a] flex items-center justify-between shrink-0">
          <h2 className="text-[15px] font-semibold text-[#fafafa]">Cài đặt</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng cài đặt"
            className="w-8 h-8 rounded-lg text-[#9ca3af] hover:text-[#f4f4f5] hover:bg-[#1f2430] flex items-center justify-center cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-6 text-[13px]">
          {/* Side */}
          <div className="space-y-2">
            <label className="block text-[12px] font-medium text-[#9ca3af]">Màu quân của bạn</label>
            <div className="grid grid-cols-2 gap-2">
              {(['w', 'b'] as Color[]).map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => onChangeColor(c)}
                  className={`h-9 rounded-lg border font-medium cursor-pointer transition-colors ${
                    playerColor === c
                      ? 'bg-[#6366f1]/15 border-[#6366f1]/60 text-[#f4f4f5]'
                      : 'bg-[#0f1115] border-[#272a35] text-[#9ca3af] hover:text-[#f4f4f5]'
                  }`}
                >
                  {c === 'w' ? 'Trắng' : 'Đen'}
                </button>
              ))}
            </div>
          </div>

          {/* Elo */}
          <div className="space-y-2">
            <label htmlFor="settings-elo" className="block text-[12px] font-medium text-[#9ca3af]">
              Elo của Shiro
            </label>
            <select
              id="settings-elo"
              value={botElo}
              onChange={(e) => onChangeElo(Number(e.target.value))}
              className="w-full h-9 px-3 rounded-lg bg-[#0f1115] border border-[#272a35] text-[#f4f4f5] font-mono-num cursor-pointer"
            >
              {[1500, 1850, 2150, 2350].map((elo) => (
                <option key={elo} value={elo}>
                  {elo} Elo
                </option>
              ))}
            </select>
          </div>

          {/* Time Control */}
          <div className="space-y-2">
            <label htmlFor="settings-tc" className="block text-[12px] font-medium text-[#9ca3af]">
              Thời gian ván đấu
            </label>
            <select
              id="settings-tc"
              value={timeControlMins}
              onChange={(e) => onChangeTimeControl(Number(e.target.value))}
              className="w-full h-9 px-3 rounded-lg bg-[#0f1115] border border-[#272a35] text-[#f4f4f5] cursor-pointer"
            >
              <option value={3}>3+2 Blitz (Chuẩn)</option>
              <option value={5}>5 phút Blitz</option>
              <option value={10}>10 phút Rapid</option>
              <option value={1}>1 phút Bullet</option>
            </select>
          </div>

          {/* Archetype */}
          <div className="space-y-2">
            <label htmlFor="settings-arch" className="block text-[12px] font-medium text-[#9ca3af]">
              Phong cách chơi
            </label>
            <select
              id="settings-arch"
              value={selectedArchetype}
              onChange={(e) => onChangeArchetype(e.target.value)}
              className="w-full h-9 px-3 rounded-lg bg-[#0f1115] border border-[#272a35] text-[#f4f4f5] cursor-pointer"
            >
              {PERSONA_ARCHETYPES.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.archetypeVi}
                </option>
              ))}
            </select>
          </div>

          {/* Companion & Visual Toggles */}
          <div className="space-y-2.5 pt-2 border-t border-[#272a35]">
            <div className="flex items-center justify-between">
              <span className="text-[#e4e4e7]">Ngôn ngữ thoại Shiro</span>
              <button
                type="button"
                onClick={onToggleChatLang}
                className="px-3 h-8 rounded-lg bg-[#0f1115] border border-[#272a35] text-[12px] font-medium text-[#f4f4f5] cursor-pointer hover:bg-[#1f2430]"
              >
                {chatLang === 'vi' ? 'Tiếng Việt' : 'English'}
              </button>
            </div>

            <div className="flex items-center justify-between">
              <span className="text-[#e4e4e7]">Thoại AI trực tuyến</span>
              <button
                type="button"
                onClick={onToggleAiChat}
                className={`px-3 h-8 rounded-lg border text-[12px] font-medium cursor-pointer transition-colors ${
                  aiChatEnabled
                    ? 'bg-[#6366f1]/15 border-[#6366f1]/60 text-[#f4f4f5]'
                    : 'bg-[#0f1115] border-[#272a35] text-[#9ca3af]'
                }`}
              >
                {aiChatEnabled ? 'Bật' : 'Tắt'}
              </button>
            </div>

            <div className="flex items-center justify-between">
              <span className="text-[#e4e4e7]">Ý đồ &amp; chuột streamer</span>
              <button
                type="button"
                onClick={onToggleSketchArrows}
                className={`px-3 h-8 rounded-lg border text-[12px] font-medium cursor-pointer transition-colors ${
                  sketchArrowsEnabled
                    ? 'bg-[#6366f1]/15 border-[#6366f1]/60 text-[#f4f4f5]'
                    : 'bg-[#0f1115] border-[#272a35] text-[#9ca3af]'
                }`}
              >
                {sketchArrowsEnabled ? 'Bật' : 'Tắt'}
              </button>
            </div>
          </div>

          {/* Custom Portrait */}
          <div className="space-y-2 pt-2 border-t border-[#272a35]">
            <label className="block text-[12px] font-medium text-[#9ca3af]">
              Ảnh / clip Shiro tùy chỉnh
            </label>
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) onUploadCustomPortrait(f);
                e.target.value = '';
              }}
            />
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => fileRef.current?.click()}
                className="flex-1 h-9 px-3 rounded-lg bg-[#0f1115] hover:bg-[#1f2430] border border-[#272a35] text-[#f4f4f5] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <ImagePlus className="w-3.5 h-3.5" />
                <span>Đổi ảnh/clip Shiro tùy chỉnh</span>
              </button>
              {customPortraitUrl && (
                <button
                  type="button"
                  onClick={onResetCustomPortrait}
                  title="Về bộ ảnh mặc định"
                  className="h-9 px-2.5 rounded-lg bg-[#0f1115] hover:bg-[#1f2430] border border-[#272a35] text-[#9ca3af] hover:text-[#f4f4f5] cursor-pointer"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          {/* Secondary actions */}
          <div className="space-y-2 pt-2 border-t border-[#272a35]">
            <button
              type="button"
              onClick={() => {
                onClose();
                onBlunderDemo();
              }}
              className="w-full h-9 px-3 rounded-lg bg-[#0f1115] hover:bg-[#1f2430] border border-[#272a35] text-[#e4e4e7] font-medium inline-flex items-center justify-center gap-2 cursor-pointer"
            >
              <Flame className="w-3.5 h-3.5 text-[#9ca3af]" />
              <span>Thử thế cờ treo quân</span>
            </button>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onPause();
                }}
                className="h-9 px-3 rounded-lg bg-[#0f1115] hover:bg-[#1f2430] border border-[#272a35] text-[#e4e4e7] font-medium cursor-pointer"
              >
                Tạm dừng
              </button>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onResign();
                }}
                className="h-9 px-3 rounded-lg bg-[#0f1115] hover:bg-[#23181a] border border-[#272a35] text-[#fca5a5] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Flag className="w-3.5 h-3.5" />
                <span>Đầu hàng</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
