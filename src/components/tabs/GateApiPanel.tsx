import React, { useState } from 'react';
import {
  Cloud,
  Code2,
  Globe,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Swords,
  Trash2,
} from 'lucide-react';
import { ChatLanguage } from '../../engine/humiliationEngine';

export interface CloudHealthSnapshot {
  configured: boolean;
  totalNodes: number;
  healthyNodes: number;
  cooldownCount: number;
  timeoutMs: number;
  ttftTimeoutMs: number;
  checkedAt: string | null;
}

export type LlmProviderMode = 'local' | 'offline';

interface GateApiPanelProps {
  lichessGateEnabled: boolean;
  onToggleLichessGate: () => void;
  lichessAutoMatch: boolean;
  onToggleAutoMatch: () => void;
  lichessTc: '3+2' | '5+3';
  onChangeLichessTc: (tc: '3+2' | '5+3') => void;
  onChallengeUsername: (username: string) => { ok: boolean; message: string };
  gateLogs: string[];
  onClearGateLogs: () => void;
  cloudStatus: CloudHealthSnapshot;
  isCheckingCloud: boolean;
  onRefreshCloudStatus: () => void;
  llmProvider: LlmProviderMode;
  onChangeLlmProvider: (mode: LlmProviderMode) => void;
  pingSummary: { activeRoute: 'local' | 'offline'; latencyMs: number } | null;
  onTestPing: () => void;
  aiChatEnabled: boolean;
  onToggleAiChat: () => void;
  chatLang: ChatLanguage;
  onToggleChatLang: () => void;
  onOpenLocalExport: () => void;
}

export const GateApiPanel: React.FC<GateApiPanelProps> = ({
  lichessGateEnabled,
  onToggleLichessGate,
  lichessAutoMatch,
  onToggleAutoMatch,
  lichessTc,
  onChangeLichessTc,
  onChallengeUsername,
  gateLogs,
  onClearGateLogs,
  cloudStatus,
  isCheckingCloud,
  onRefreshCloudStatus,
  llmProvider,
  onChangeLlmProvider,
  pingSummary,
  onTestPing,
  aiChatEnabled,
  onToggleAiChat,
  chatLang,
  onToggleChatLang,
  onOpenLocalExport,
}) => {
  const [targetUser, setTargetUser] = useState<string>('');
  const [formError, setFormError] = useState<string>('');

  const handleSubmitChallenge = (e: React.FormEvent) => {
    e.preventDefault();
    const res = onChallengeUsername(targetUser.trim());
    if (!res.ok) {
      setFormError(res.message);
      return;
    }
    setFormError('');
    setTargetUser('');
  };

  const localStateLabel = !aiChatEnabled || llmProvider === 'offline'
    ? 'Đang dùng Offline Bank (0ms)'
    : cloudStatus.configured || pingSummary?.activeRoute === 'local'
      ? 'Local GPU · Sẵn sàng'
      : 'Chưa thấy Ollama · Tự chuyển Offline';

  const localToneClass = !aiChatEnabled || llmProvider === 'offline'
    ? 'text-[#FCD34D]'
    : cloudStatus.configured || pingSummary?.activeRoute === 'local'
      ? 'text-[#6EE7B7]'
      : 'text-[#FBBF24]';

  return (
    <main
      className="flex-1 w-full max-w-[1140px] mx-auto px-3 sm:px-5 py-4 grid grid-cols-1 lg:grid-cols-12 gap-5 items-start"
      data-testid="gate-api-panel"
    >
      {/* Left: Lichess Bot Gate & Matchmaking */}
      <section className="lg:col-span-7 rounded-2xl bg-[#131720] border border-[#EDEAE4]/10 p-5 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="font-display text-xl font-bold text-[#F6F2EA] flex items-center gap-2">
              <Globe className="w-5 h-5 text-[#34D399]" />
              <span>Lichess Bot Gate &amp; Matchmaking</span>
            </h1>
            <p className="text-xs text-[#A39E93] mt-1 leading-relaxed">
              Quản lý trạng thái cổng Bot chính thức. Khi bật Gate, Auto-Click màn hình trong tab Overlay sẽ bị khóa cứng ở OFF để đảm bảo an toàn 4 lớp.
            </p>
          </div>

          <button
            type="button"
            data-testid="gate-toggle-btn"
            onClick={onToggleLichessGate}
            className={`inline-flex items-center gap-2 px-4 h-10 rounded-xl text-xs font-bold border cursor-pointer whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-[#C89B54] ${
              lichessGateEnabled
                ? 'bg-[#065F46] border-[#34D399]/70 text-[#ECFDF5] hover:bg-[#047857]'
                : 'bg-[#1B2230] border-[#EDEAE4]/16 text-[#E2E8F0] hover:bg-[#252E42]'
            }`}
          >
            {lichessGateEnabled ? <Lock className="w-3.5 h-3.5" /> : <ShieldCheck className="w-3.5 h-3.5 text-[#34D399]" />}
            <span>{lichessGateEnabled ? 'Gate: ON' : 'Gate: OFF'}</span>
          </button>
        </div>

        {/* Hard-Lock Status Strip */}
        <div
          data-testid="gate-lock-status"
          className={`rounded-xl px-3.5 py-2.5 border text-xs flex items-center gap-2.5 ${
            lichessGateEnabled
              ? 'bg-[#292012] border-[#F59E0B]/50 text-[#FDE68A]'
              : 'bg-[#0D111A] border-[#EDEAE4]/8 text-[#A39E93]'
          }`}
        >
          {lichessGateEnabled ? (
            <ShieldAlert className="w-4 h-4 shrink-0 text-[#FBBF24]" />
          ) : (
            <ShieldCheck className="w-4 h-4 shrink-0 text-[#6EE7B7]" />
          )}
          <span>
            {lichessGateEnabled
              ? 'Auto-Click đã khóa cứng OFF khi Lichess Bot Gate đang hoạt động. Bàn cờ chính sẽ chuyển sang chế độ Live Spectator khi kết nối daemon Python.'
              : 'Gate đang tắt — Auto-Click trong tab Overlay hoạt động độc lập dưới cơ chế Khóa An Toàn 4 Lớp (ESC / F12).'}
          </span>
        </div>

        {/* Auto-Matchmaking & Time Control */}
        <div className="rounded-xl bg-[#0D111A] border border-[#EDEAE4]/8 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-bold text-[#F6F2EA]">Tự động tìm BOT (Matchmaking lịch sự)</div>
            <div className="flex items-center gap-2">
              <label htmlFor="gate-tc-select" className="sr-only">Chọn thể thức thời gian</label>
              <select
                id="gate-tc-select"
                data-testid="gate-tc-select"
                value={lichessTc}
                onChange={(e) => onChangeLichessTc(e.target.value as '3+2' | '5+3')}
                className="h-9 px-2.5 rounded-lg bg-[#151B27] border border-[#EDEAE4]/14 text-xs font-mono-num font-bold text-[#E6C384] cursor-pointer focus-visible:outline-2 focus-visible:outline-[#C89B54]"
              >
                <option value="3+2">3+2 Blitz</option>
                <option value="5+3">5+3 Blitz</option>
              </select>

              <button
                type="button"
                data-testid="gate-automatch-btn"
                onClick={onToggleAutoMatch}
                className={`inline-flex items-center gap-1.5 px-3.5 h-9 rounded-lg border text-xs font-bold cursor-pointer whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-[#C89B54] ${
                  lichessAutoMatch
                    ? 'bg-[#1D4ED8] border-[#60A5FA]/70 text-white'
                    : 'bg-[#192131] border-[#EDEAE4]/14 text-[#CBD5E1] hover:bg-[#232D42]'
                }`}
              >
                <span>{lichessAutoMatch ? 'Auto-Match: ON' : 'Auto-Match: OFF'}</span>
              </button>
            </div>
          </div>
          <p className="text-[11px] text-[#8E99AD] leading-relaxed">
            Trên bản Desktop Python, daemon tự đọc luồng BOT online (±350 Elo, blacklist tạm khi từ chối/đầy quota, cooldown lịch sự). Giao diện web chỉ ghi nhận hàng đợi điều khiển — không giả lập trận đấu ảo.
          </p>
        </div>

        {/* Manual Challenge Form */}
        <form onSubmit={handleSubmitChallenge} className="space-y-2">
          <label htmlFor="gate-challenge-input" className="block text-xs font-semibold text-[#D6D0C4]">
            Thách đấu trực tiếp tài khoản (@username)
          </label>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              id="gate-challenge-input"
              data-testid="gate-challenge-input"
              type="text"
              value={targetUser}
              onChange={(e) => {
                setTargetUser(e.target.value);
                if (formError) setFormError('');
              }}
              placeholder="Ví dụ: maia1 hoặc tên BOT Lichess..."
              maxLength={40}
              className="flex-1 min-w-0 h-10 px-3 rounded-xl bg-[#090C12] border border-[#EDEAE4]/14 text-xs text-[#F6F2EA] placeholder-[#64748B] focus:outline-none focus:border-[#34D399]/70"
            />
            <button
              type="submit"
              data-testid="gate-challenge-btn"
              className="inline-flex items-center justify-center gap-1.5 px-4 h-10 rounded-xl bg-[#92400E] hover:bg-[#B45309] border border-[#FBBF24]/50 text-xs font-bold text-[#FEF3C7] cursor-pointer whitespace-nowrap transition-colors"
            >
              <Swords className="w-3.5 h-3.5" />
              <span>Thách đấu ({lichessTc})</span>
            </button>
          </div>
          {formError && (
            <p className="text-[11px] text-[#FCA5A5]" role="alert">
              {formError}
            </p>
          )}
        </form>

        {/* Live Matchmaking Log */}
        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="font-semibold text-[#D6D0C4]">Nhật ký Gate &amp; Tìm trận</span>
            <button
              type="button"
              onClick={onClearGateLogs}
              aria-label="Xóa nhật ký Gate"
              className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-[#191F2C] hover:bg-[#2A181F] text-[11px] text-[#A39E93] hover:text-[#FCA5A5] cursor-pointer"
            >
              <Trash2 className="w-3 h-3" />
              <span>Xóa</span>
            </button>
          </div>
          <div
            data-testid="gate-log-feed"
            className="h-44 rounded-xl bg-[#070A12] border border-[#EDEAE4]/10 p-3 overflow-y-auto font-mono-num text-[11px] space-y-1.5 text-[#CBD5E1]"
          >
            {gateLogs.length === 0 ? (
              <div className="text-[#64748B]">Chưa có sự kiện Gate nào. Bật Gate hoặc gửi lệnh thách đấu để theo dõi.</div>
            ) : (
              gateLogs.map((line, i) => (
                <div
                  key={i}
                  className={
                    line.includes('[LOCK]')
                      ? 'text-[#FDE68A]'
                      : line.includes('[CHALLENGE]')
                        ? 'text-[#6EE7B7]'
                        : line.includes('[WARN]')
                          ? 'text-[#FCA5A5]'
                          : 'text-[#CBD5E1]'
                  }
                >
                  {line}
                </div>
              ))
            )}
          </div>
        </div>
      </section>

        {/* Right: Pure Local GPU & Suite Bridge */}
      <section className="lg:col-span-5 rounded-2xl bg-[#131720] border border-[#EDEAE4]/10 p-5 space-y-5">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="font-display text-lg font-bold text-[#F6F2EA] flex items-center gap-2">
              <Cloud className="w-5 h-5 text-[#34D399]" />
              <span>Nguồn AI Nội bộ (Local GPU)</span>
            </h2>
            <p className="text-xs text-[#A39E93] mt-0.5">
              100% nội bộ qua Ollama / LM Studio — không tốn quota, tự lùi Offline Bank.
            </p>
          </div>
          <button
            type="button"
            data-testid="cloud-status-refresh-btn"
            onClick={onTestPing}
            disabled={isCheckingCloud}
            aria-label="Test Ping Local GPU"
            className="inline-flex items-center gap-1.5 px-3 h-8 rounded-lg bg-[#19202E] hover:bg-[#232C40] border border-[#EDEAE4]/12 text-[11px] font-semibold text-[#CBD5E1] disabled:opacity-50 cursor-pointer shrink-0"
          >
            <span
              className={`w-2 h-2 rounded-full ${
                pingSummary?.activeRoute === 'local' || (cloudStatus.configured && llmProvider === 'local' && aiChatEnabled)
                  ? 'bg-[#34D399]'
                  : 'bg-[#FBBF24]'
              }`}
            />
            <RefreshCw className={`w-3 h-3 ${isCheckingCloud ? 'animate-spin' : ''}`} />
            <span>Test Ping</span>
          </button>
        </div>

        {/* Clean 2-Option Segmented Provider Selector (Pure Local vs Offline Bank, NO raw model IDs) */}
        <div
          role="radiogroup"
          aria-label="Chọn nguồn hội thoại AI"
          data-testid="llm-provider-selector"
          className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-[#090C12] border border-[#EDEAE4]/10"
        >
          {(
            [
              { id: 'local' as const, label: '⚡ Local GPU', title: 'Ollama / LM Studio cục bộ (127.0.0.1)' },
              { id: 'offline' as const, label: '📦 Offline Bank', title: 'Thoại cục bộ tức thì (0ms)' },
            ]
          ).map((opt) => {
            const active = llmProvider === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                role="radio"
                aria-checked={active}
                title={opt.title}
                data-testid={`llm-provider-${opt.id}`}
                onClick={() => {
                  onChangeLlmProvider(opt.id);
                  void onRefreshCloudStatus();
                }}
                className={`h-9 px-3 rounded-lg text-xs font-bold transition-colors cursor-pointer whitespace-nowrap ${
                  active
                    ? 'bg-[#132C25] text-[#F6F2EA] border border-[#34D399]/55'
                    : 'text-[#8E99AD] hover:text-[#E2E8F0] border border-transparent'
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>

        {pingSummary && (
          <div className="flex items-center justify-between text-[11px] font-mono-num px-3 py-1.5 rounded-lg bg-[#0D111A] border border-[#EDEAE4]/8 text-[#CBD5E1]" data-testid="ping-summary-strip">
            <span>
              Tuyến hoạt động:{' '}
              <strong className={pingSummary.activeRoute === 'local' ? 'text-[#6EE7B7]' : 'text-[#FDE68A]'}>
                {pingSummary.activeRoute === 'local' ? 'Local GPU' : 'Offline Bank'}
              </strong>
            </span>
            <span className="text-[#94A3B8]">{pingSummary.latencyMs}ms</span>
          </div>
        )}

        {/* Local GPU Health Summary (NO raw vendor model IDs displayed!) */}
        <div className="rounded-xl bg-[#0D111A] border border-[#EDEAE4]/10 divide-y divide-[#EDEAE4]/6 text-xs" data-testid="cloud-ai-status-card">
          <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
            <span className="text-[#A39E93]">Trạng thái Local GPU</span>
            <span className={`font-semibold ${localToneClass}`} data-testid="cloud-ai-state-text">
              {localStateLabel}
            </span>
          </div>
          <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
            <span className="text-[#A39E93]">Cổng mặc định</span>
            <span className="font-mono-num font-bold text-[#F6F2EA]">127.0.0.1:11434</span>
          </div>
          <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
            <span className="text-[#A39E93]">Ngưỡng dò / timeout</span>
            <span className="font-mono-num text-[#CBD5E1]">
              0.25s / {(cloudStatus.timeoutMs / 1000).toFixed(1)}s
            </span>
          </div>
          <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
            <span className="text-[#A39E93]">Lichess chat guard</span>
            <span className="font-mono-num text-[#CBD5E1]">≥ 6.0s</span>
          </div>
          {cloudStatus.checkedAt && (
            <div className="px-3.5 py-2 flex items-center justify-between gap-2 text-[11px]">
              <span className="text-[#7D786F]">Cập nhật lần cuối</span>
              <span className="font-mono-num text-[#8E99AD]">{cloudStatus.checkedAt}</span>
            </div>
          )}
        </div>

        {/* AI & Language Quick Switches */}
        <div className="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            data-testid="gate-ai-toggle-btn"
            onClick={onToggleAiChat}
            className={`h-10 rounded-xl border text-xs font-bold cursor-pointer transition-colors ${
              aiChatEnabled
                ? 'bg-[#0E2E26] border-[#34D399]/60 text-[#A7F3D0]'
                : 'bg-[#171C26] border-[#EDEAE4]/14 text-[#94A3B8]'
            }`}
          >
            {aiChatEnabled ? 'Thoại Local: ON' : 'Thoại Local: OFF'}
          </button>

          <button
            type="button"
            data-testid="gate-lang-toggle-btn"
            onClick={onToggleChatLang}
            className={`h-10 rounded-xl border text-xs font-bold cursor-pointer transition-colors ${
              chatLang === 'vi'
                ? 'bg-[#3B2507] border-[#FBBF24]/55 text-[#FEF3C7]'
                : 'bg-[#3B0D25] border-[#F472B6]/55 text-[#FCE7F3]'
            }`}
          >
            Ngôn ngữ: {chatLang === 'vi' ? 'Tiếng Việt' : 'English'}
          </button>
        </div>

        {/* Desktop Daemon Bridge Callout */}
        <div className="rounded-xl bg-[#0D111A] border border-[#C89B54]/22 p-4 space-y-2.5">
          <div className="text-xs font-bold text-[#E6C384]">Kết nối Python Daemon cục bộ</div>
          <p className="text-[11px] text-[#A39E93] leading-relaxed">
            Để chạy luồng BOT Lichess thật qua ND-JSON (bot:play, challenge:write) và cấu hình biến môi trường API an toàn, hãy mở bộ mã Python Suite.
          </p>
          <button
            type="button"
            onClick={onOpenLocalExport}
            className="w-full inline-flex items-center justify-center gap-2 h-10 rounded-xl bg-[#1D2433] hover:bg-[#273046] border border-[#C89B54]/40 text-xs font-bold text-[#F6F2EA] cursor-pointer transition-colors"
          >
            <Code2 className="w-4 h-4 text-[#C89B54]" />
            <span>Mở bộ mã Python Local</span>
          </button>
        </div>
      </section>
    </main>
  );
};
