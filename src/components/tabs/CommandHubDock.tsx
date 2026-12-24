import React from 'react';
import {
  Brain,
  Globe,
  Layers,
  RefreshCw,
  Settings,
  Swords,
  Volume2,
  VolumeX,
} from 'lucide-react';

export type HubTab = 'board' | 'overlay' | 'gate' | 'brain';

interface CommandHubDockProps {
  activeTab: HubTab;
  onSelectTab: (tab: HubTab) => void;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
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
  onOpenSettings?: () => void;
}

const HUB_TABS: {
  id: HubTab;
  label: string;
  icon: React.FC<{ className?: string }>;
}[] = [
  { id: 'board', label: 'Bàn cờ', icon: Swords },
  { id: 'overlay', label: 'Overlay', icon: Layers },
  { id: 'gate', label: 'Lichess Gate', icon: Globe },
  { id: 'brain', label: 'Brain', icon: Brain },
];

export const CommandHubDock: React.FC<CommandHubDockProps> = ({
  activeTab,
  onSelectTab,
  lichessGateEnabled,
  autoClickEnabled,
  muted,
  onFlipBoard,
  onToggleMute,
  onOpenSettings,
}) => {
  return (
    <>
      {/* DESKTOP: Thin 52px Vertical Icon Rail (en-croissant + Fluent WinUI 3 Dark Zinc) */}
      <aside
        aria-label="Thanh điều hướng dọc"
        data-testid="command-hub-dock"
        className="hidden md:flex flex-col items-center justify-between w-[52px] shrink-0 bg-[#09090b] border-r border-[#27272a] py-3 sticky top-0 h-screen z-30 select-none"
      >
        <div className="flex flex-col items-center gap-3 w-full">
          {/* Minimal Shiro crest */}
          <button
            type="button"
            onClick={() => onSelectTab('board')}
            aria-label="Shiro — Về bàn cờ"
            title="Shiro"
            className="w-8 h-8 rounded-lg bg-[#18181b] border border-[#27272a] flex items-center justify-center cursor-pointer hover:border-[#3f3f46] transition-colors focus-visible:outline-2 focus-visible:outline-[#6366f1]"
          >
            <span className="w-2.5 h-2.5 rounded-full bg-[#6366f1]" />
          </button>

          <div className="w-6 h-px bg-[#27272a]" />

          {/* Primary tab icons */}
          <nav role="tablist" aria-label="Thanh điều hướng chính" className="flex flex-col items-center gap-1.5 w-full">
            {HUB_TABS.map((tab) => {
              const Icon = tab.icon;
              const selected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  aria-label={tab.label}
                  title={tab.label}
                  data-testid={`hub-tab-${tab.id}`}
                  onClick={() => onSelectTab(tab.id)}
                  className={`relative w-9 h-9 rounded-lg flex items-center justify-center cursor-pointer transition-colors focus-visible:outline-2 focus-visible:outline-[#6366f1] ${
                    selected
                      ? 'bg-[#18181b] text-[#fafafa]'
                      : 'text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#121215]'
                  }`}
                >
                  {selected && (
                    <span
                      aria-hidden="true"
                      className="absolute -left-[7px] top-2 bottom-2 w-[2px] rounded-full bg-[#6366f1]"
                    />
                  )}
                  <Icon className={`w-[18px] h-[18px] ${selected ? 'text-[#818cf8]' : ''}`} />
                  {tab.id === 'gate' && lichessGateEnabled && (
                    <span className="absolute top-1 right-1 w-1.5 h-1.5 rounded-full bg-[#6366f1]" />
                  )}
                  {tab.id === 'overlay' && autoClickEnabled && !lichessGateEnabled && (
                    <span className="absolute top-1 right-1 w-1.5 h-1.5 rounded-full bg-[#6366f1]" />
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Bottom utility icons */}
        <div className="flex flex-col items-center gap-1.5">
          <button
            type="button"
            onClick={onFlipBoard}
            aria-label="Xoay bàn cờ (F)"
            title="Xoay bàn cờ (F)"
            className="w-9 h-9 rounded-lg text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#121215] flex items-center justify-center cursor-pointer transition-colors"
          >
            <RefreshCw className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={onToggleMute}
            aria-label={muted ? 'Bật âm thanh (M)' : 'Tắt âm thanh (M)'}
            title={muted ? 'Bật âm thanh (M)' : 'Tắt âm thanh (M)'}
            className="w-9 h-9 rounded-lg text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#121215] flex items-center justify-center cursor-pointer transition-colors"
          >
            {muted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
          </button>

          {onOpenSettings && (
            <button
              type="button"
              data-testid="open-settings-btn"
              onClick={onOpenSettings}
              aria-label="Cài đặt ván đấu"
              title="Cài đặt"
              className="w-9 h-9 rounded-lg text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#121215] flex items-center justify-center cursor-pointer transition-colors"
            >
              <Settings className="w-4 h-4" />
            </button>
          )}
        </div>
      </aside>

      {/* MOBILE: Compact Top Bar with All 4 Tabs Visible */}
      <header className="md:hidden w-full shrink-0 border-b border-[#27272a] bg-[#09090b] sticky top-0 z-30">
        <div className="px-3 py-2 flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => onSelectTab('board')}
              className="flex items-center gap-2 cursor-pointer"
            >
              <span className="w-2 h-2 rounded-full bg-[#6366f1]" />
              <span className="text-[14px] font-semibold text-[#fafafa]">Shiro</span>
            </button>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={onFlipBoard}
                aria-label="Xoay bàn cờ (F)"
                className="w-8 h-8 rounded-lg text-[#a1a1aa] hover:text-[#fafafa] flex items-center justify-center"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={onToggleMute}
                aria-label={muted ? 'Bật âm thanh (M)' : 'Tắt âm thanh (M)'}
                className="w-8 h-8 rounded-lg text-[#a1a1aa] hover:text-[#fafafa] flex items-center justify-center"
              >
                {muted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
              </button>
              {onOpenSettings && (
                <button
                  type="button"
                  onClick={onOpenSettings}
                  aria-label="Cài đặt ván đấu"
                  className="w-8 h-8 rounded-lg text-[#a1a1aa] hover:text-[#fafafa] flex items-center justify-center"
                >
                  <Settings className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>

          <nav role="tablist" aria-label="Thanh điều hướng chính" className="grid grid-cols-4 gap-1">
            {HUB_TABS.map((tab) => {
              const Icon = tab.icon;
              const selected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => onSelectTab(tab.id)}
                  className={`h-8 px-1.5 rounded-lg text-[11.5px] font-medium inline-flex items-center justify-center gap-1 whitespace-nowrap ${
                    selected
                      ? 'bg-[#18181b] text-[#fafafa] border border-[#27272a]'
                      : 'text-[#a1a1aa]'
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 shrink-0 ${selected ? 'text-[#818cf8]' : ''}`} />
                  <span className="truncate">{tab.label === 'Lichess Gate' ? 'Gate' : tab.label}</span>
                </button>
              );
            })}
          </nav>
        </div>
      </header>
    </>
  );
};
