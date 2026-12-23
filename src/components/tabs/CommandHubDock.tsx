import React from 'react';
import {
  Brain,
  ChevronDown,
  ChevronUp,
  Flag,
  Flame,
  Globe,
  Layers,
  Pause,
  RotateCcw,
  Swords,
  Undo2,
  Volume2,
  VolumeX,
  RefreshCw,
} from 'lucide-react';
import { PhantomCrestSvg } from '../board/ChessPieces';

export type HubTab = 'board' | 'overlay' | 'gate' | 'brain';

interface CommandHubDockProps {
  activeTab: HubTab;
  onSelectTab: (tab: HubTab) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  lichessGateEnabled: boolean;
  autoClickEnabled: boolean;
  canUndo: boolean;
  muted: boolean;
  onUndo: () => void;
  onFlipBoard: () => void;
  onToggleMute: () => void;
  onPause: () => void;
  onRestart: () => void;
  onResign: () => void;
  onBlunderDemo: () => void;
}

const HUB_TABS: {
  id: HubTab;
  label: string;
  shortLabel: string;
  icon: React.FC<{ className?: string }>;
  activeClass: string;
}[] = [
  {
    id: 'board',
    label: 'Board',
    shortLabel: 'Board',
    icon: Swords,
    activeClass: 'bg-[#C89B54] text-[#0B0D11] shadow-sm',
  },
  {
    id: 'overlay',
    label: 'Overlay',
    shortLabel: 'Overlay',
    icon: Layers,
    activeClass: 'bg-[#0E7490] text-white shadow-sm',
  },
  {
    id: 'gate',
    label: 'Gate & API',
    shortLabel: 'Gate',
    icon: Globe,
    activeClass: 'bg-[#059669] text-white shadow-sm',
  },
  {
    id: 'brain',
    label: 'Brain & Suite',
    shortLabel: 'Brain',
    icon: Brain,
    activeClass: 'bg-[#9D174D] text-white shadow-sm',
  },
];

export const CommandHubDock: React.FC<CommandHubDockProps> = ({
  activeTab,
  onSelectTab,
  collapsed,
  onToggleCollapse,
  lichessGateEnabled,
  autoClickEnabled,
  canUndo,
  muted,
  onUndo,
  onFlipBoard,
  onToggleMute,
  onPause,
  onRestart,
  onResign,
  onBlunderDemo,
}) => {
  if (collapsed) {
    return (
      <div className="fixed top-2.5 left-1/2 -translate-x-1/2 z-30">
        <button
          type="button"
          data-testid="hub-expand-btn"
          onClick={onToggleCollapse}
          aria-label="Mở thanh điều hướng trung tâm"
          title="Mở thanh điều hướng (Phím H)"
          className="inline-flex items-center gap-2 px-3.5 h-9 rounded-full bg-[#0F131D]/92 backdrop-blur-md border border-[#EDEAE4]/16 text-xs font-semibold text-[#F6F2EA] shadow-[0_8px_28px_rgba(0,0,0,0.5)] hover:border-[#C89B54]/60 cursor-pointer whitespace-nowrap transition-colors"
        >
          <PhantomCrestSvg className="w-4 h-4 shrink-0" />
          <span>{HUB_TABS.find((t) => t.id === activeTab)?.label ?? 'Hub'}</span>
          {lichessGateEnabled && (
            <span className="text-[10px] font-mono-num text-[#6EE7B7]">Gate ON</span>
          )}
          <ChevronDown className="w-3.5 h-3.5 text-[#C89B54]" />
        </button>
      </div>
    );
  }

  return (
    <header className="sticky top-0 z-30 w-full px-3 sm:px-5 pt-2.5 pb-2 shrink-0">
      <div className="w-full max-w-[1360px] mx-auto flex flex-wrap md:flex-nowrap items-center justify-between gap-2 rounded-2xl bg-[#0F131D]/92 backdrop-blur-md border border-[#EDEAE4]/12 px-2.5 sm:px-3 py-1.5 shadow-[0_12px_36px_rgba(0,0,0,0.45)]">
        {/* Brand mark */}
        <button
          type="button"
          onClick={() => onSelectTab('board')}
          className="flex items-center gap-2 text-left cursor-pointer shrink-0 group focus-visible:outline-2 focus-visible:outline-[#C89B54] rounded-lg px-1 py-0.5"
          aria-label="Về bàn cờ chính"
          title="Phantom Chess Command Hub"
        >
          <PhantomCrestSvg className="w-6 h-6 shrink-0" />
          <span className="hidden lg:inline font-display font-bold text-sm tracking-tight text-[#F6F2EA] group-hover:text-[#E6C384] transition-colors whitespace-nowrap">
            Phantom Chess
          </span>
        </button>

        {/* Unified Centered 4-Section Floating Segmented Pill Bar */}
        <nav
          role="tablist"
          aria-label="Thanh điều hướng trung tâm"
          data-testid="command-hub-dock"
          className="order-3 md:order-2 w-full md:w-auto flex items-center justify-center p-0.5 rounded-xl bg-[#090C12] border border-[#EDEAE4]/10 overflow-x-auto"
        >
          {HUB_TABS.map((tab) => {
            const Icon = tab.icon;
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                data-testid={`hub-tab-${tab.id}`}
                onClick={() => onSelectTab(tab.id)}
                className={`flex-1 md:flex-initial inline-flex items-center justify-center gap-1.5 px-2.5 sm:px-3.5 h-8 rounded-[10px] text-xs font-bold transition-colors cursor-pointer whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-[#C89B54] ${
                  selected
                    ? tab.activeClass
                    : 'text-[#A39E93] hover:text-[#F6F2EA] hover:bg-[#171C28]'
                }`}
              >
                <Icon className="w-3.5 h-3.5 shrink-0" />
                <span className="hidden sm:inline">{tab.label}</span>
                <span className="sm:hidden">{tab.shortLabel}</span>
                {tab.id === 'gate' && lichessGateEnabled && (
                  <span
                    className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                      selected ? 'bg-white' : 'bg-[#34D399]'
                    }`}
                    aria-label="Lichess Gate đang bật"
                  />
                )}
                {tab.id === 'overlay' && autoClickEnabled && !lichessGateEnabled && (
                  <span
                    className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                      selected ? 'bg-[#FDE68A]' : 'bg-[#A78BFA]'
                    }`}
                    aria-label="Auto-Click đang bật"
                  />
                )}
              </button>
            );
          })}
        </nav>

        {/* Compact Utility Controls + Collapse Toggle */}
        <div className="order-2 md:order-3 flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={onBlunderDemo}
            className="inline-flex items-center gap-1 px-2 h-8 rounded-lg bg-[#261418] hover:bg-[#351A20] border border-[#DC2626]/40 text-[11px] font-semibold text-[#FCA5A5] cursor-pointer whitespace-nowrap"
            title="Tải thế cờ treo Hậu để thử phản ứng Shiro"
          >
            <Flame className="w-3.5 h-3.5 shrink-0" />
            <span className="hidden xl:inline">Thế sai lầm</span>
          </button>

          <button
            type="button"
            onClick={onUndo}
            disabled={!canUndo}
            aria-label="Đi lại nước trước"
            title="Đi lại nước trước"
            className="w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] disabled:opacity-35 text-[#D6D0C4] flex items-center justify-center cursor-pointer"
          >
            <Undo2 className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={onFlipBoard}
            aria-label="Xoay bàn cờ (F)"
            title="Xoay bàn cờ (F)"
            className="hidden sm:flex w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] text-[#D6D0C4] items-center justify-center cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={onToggleMute}
            aria-label={muted ? 'Bật âm thanh (M)' : 'Tắt âm thanh (M)'}
            title={muted ? 'Bật âm thanh (M)' : 'Tắt âm thanh (M)'}
            className="hidden sm:flex w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] text-[#D6D0C4] items-center justify-center cursor-pointer"
          >
            {muted ? <VolumeX className="w-3.5 h-3.5 text-[#7D786F]" /> : <Volume2 className="w-3.5 h-3.5" />}
          </button>

          <button
            type="button"
            onClick={onPause}
            aria-label="Tạm dừng (P)"
            title="Tạm dừng (P)"
            className="w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] text-[#D6D0C4] flex items-center justify-center cursor-pointer"
          >
            <Pause className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={onRestart}
            aria-label="Đánh lại ván mới"
            title="Đánh lại ván mới"
            className="hidden sm:flex w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] text-[#D6D0C4] items-center justify-center cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={onResign}
            aria-label="Đầu hàng"
            title="Đầu hàng"
            className="w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#2A161A] text-[#A39E93] hover:text-[#FCA5A5] flex items-center justify-center cursor-pointer"
          >
            <Flag className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            data-testid="hub-collapse-btn"
            onClick={onToggleCollapse}
            aria-label="Thu gọn thanh điều hướng"
            title="Thu gọn thanh menu (Phím H)"
            className="w-8 h-8 rounded-lg bg-[#1A2030] hover:bg-[#252E44] border border-[#EDEAE4]/12 text-[#C89B54] flex items-center justify-center cursor-pointer"
          >
            <ChevronUp className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
};
