import React, { useEffect, useRef, useState } from 'react';
import { MoveClassification, PositionAnalysis } from '../engine/chessCore';
import { ChatLanguage, HumiliationLevel } from '../engine/humiliationEngine';
import { EmotionState, HumanLikenessAudit, HumanPersona } from '../engine/humanMimicry';
import { BulletTelemetrySnapshot } from '../engine/bulletPredictor';
import { ShiroCognitiveMeta } from '../engine/shiroTalkEngine';
import { FacetState } from '../engine/shiroFacetsPlan';
import { PlayerReactionAction } from '../engine/brainSoulArm';
import { Flame, MessageSquareWarning, ShieldCheck, Activity, Sparkles, Clock, Zap, Cloud, Globe, Send } from 'lucide-react';

export interface ChatEntry {
  id: string;
  sender: 'bot' | 'system' | 'user';
  senderLabel?: string;
  text: string;
  moveNum: number;
  severity: 'smirk' | 'bite' | 'brutal' | 'info';
  cognitive?: ShiroCognitiveMeta;
}

export interface MoveRecord {
  ply: number;
  moveNumber: number;
  color: 'w' | 'b';
  san: string;
  uci: string;
  classification: MoveClassification;
  thinkSec?: number;
  motifs?: string[];
  disrespectLabel?: string | null;
}

interface HumiliationPanelProps {
  persona: HumanPersona;
  emotion: EmotionState;
  humiliationLevel: HumiliationLevel;
  onChangeHumiliationLevel: (lvl: HumiliationLevel) => void;
  chatLang: ChatLanguage;
  onChangeChatLang: (lang: ChatLanguage) => void;
  crueltyMeter: number; // 0..100
  chatMessages: ChatEntry[];
  isBotTypingChat: boolean;
  isBotThinking: boolean;
  thinkingLabel: string;
  activeOpeningLine?: string | null;
  lastDecisionMeta: {
    pacingTagVi: string;
    delayFactors: string[];
    isBlunderDoubleTake: boolean;
    isPredatorMode: boolean;
    isManicMode?: boolean;
    isEarlyShieldActive?: boolean;
    isTacticalShieldActive?: boolean;
    tacticalShieldSource?: '!!' | '!' | null;
    tacticalShieldMovesRemaining?: number;
    disrespectLabel: string | null;
    openingLineVi?: string | null;
  } | null;
  analysis: PositionAnalysis | null;
  moveHistory: MoveRecord[];
  thinkHistorySec: number[];
  audit: HumanLikenessAudit;
  showHints: boolean;
  onToggleHints: () => void;
  timeControlMins?: number;
  bulletTelemetry?: BulletTelemetrySnapshot | null;
  cuteMoodLabel?: string;
  cuteMoodTone?: 'sweet' | 'hunt' | 'oops' | 'yandere';
  isAutopilot?: boolean;
  aiChatEnabled?: boolean;
  cloudShiroConfigured?: boolean;
  onToggleAiChat?: () => void;
  onToggleChatLang?: () => void;
  onSendShiroChat?: (message: string) => void;
  onPlayerReaction?: (action: PlayerReactionAction) => void;
  streamingThought?: string | null;
  facetState?: FacetState;
}

export const HumiliationPanel: React.FC<HumiliationPanelProps> = ({
  persona,
  emotion,
  humiliationLevel,
  onChangeHumiliationLevel,
  chatLang,
  onChangeChatLang,
  crueltyMeter,
  chatMessages,
  isBotTypingChat,
  isBotThinking,
  thinkingLabel,
  activeOpeningLine,
  lastDecisionMeta,
  analysis,
  moveHistory,
  thinkHistorySec,
  audit,
  showHints,
  onToggleHints,
  timeControlMins = 5,
  bulletTelemetry,
  cuteMoodLabel,
  cuteMoodTone = 'sweet',
  isAutopilot = false,
  aiChatEnabled = true,
  cloudShiroConfigured = false,
  onToggleAiChat,
  onToggleChatLang,
  onSendShiroChat,
  onPlayerReaction,
  streamingThought = null,
  facetState,
}) => {
  const [activeTab, setActiveTab] = useState<'humiliate' | 'analysis' | 'mimicry'>('humiliate');
  const [chatDraft, setChatDraft] = useState<string>('');
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (activeTab === 'humiliate') {
      chatEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [activeTab, chatMessages.length, isBotTypingChat, streamingThought]);

  const submitChatDraft = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = chatDraft.trim();
    if (!cleaned || !onSendShiroChat) return;
    setChatDraft('');
    onSendShiroChat(cleaned);
  };

  const movePairs: { num: number; white?: MoveRecord; black?: MoveRecord }[] = [];
  for (const rec of moveHistory) {
    if (rec.color === 'w') {
      movePairs.push({ num: rec.moveNumber, white: rec });
    } else {
      const last = movePairs[movePairs.length - 1];
      if (last && last.num === rec.moveNumber && !last.black) {
        last.black = rec;
      } else {
        movePairs.push({ num: rec.moveNumber, black: rec });
      }
    }
  }

  return (
    <aside className="w-full lg:w-[410px] xl:w-[440px] shrink-0 flex flex-col rounded-2xl bg-[#131720] border border-[#EDEAE4]/10 overflow-hidden h-[640px] lg:h-[calc(100vh-116px)] max-h-[760px]">
      {/* Tab Switcher */}
      <div className="p-2 border-b border-[#EDEAE4]/8 flex items-center gap-1 bg-[#0F1219]" role="tablist" aria-label="Bảng phân tích và sỉ nhục">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'humiliate'}
          onClick={() => setActiveTab('humiliate')}
          className={`flex-1 min-w-0 flex items-center justify-center gap-1 py-2 px-1.5 sm:px-2.5 rounded-lg text-[11px] sm:text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap ${
            activeTab === 'humiliate'
              ? 'bg-[#261418] text-[#FCA5A5] border border-[#DC2626]/40'
              : 'text-[#A39E93] hover:text-[#EDEAE4]'
          }`}
        >
          <Flame className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">Sỉ nhục &amp; Chat</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'analysis'}
          onClick={() => setActiveTab('analysis')}
          className={`flex-1 min-w-0 flex items-center justify-center gap-1 py-2 px-1.5 sm:px-2.5 rounded-lg text-[11px] sm:text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap ${
            activeTab === 'analysis'
              ? 'bg-[#1D222E] text-[#E6C384] border border-[#C89B54]/40'
              : 'text-[#A39E93] hover:text-[#EDEAE4]'
          }`}
        >
          <Activity className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">Thế cờ &amp; Nước</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'mimicry'}
          data-testid="tab-mimicry-btn"
          onClick={() => setActiveTab('mimicry')}
          className={`flex-1 min-w-0 flex items-center justify-center gap-1 py-2 px-1.5 sm:px-2.5 rounded-lg text-[11px] sm:text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap ${
            activeTab === 'mimicry'
              ? 'bg-[#152421] text-[#6EE7B7] border border-[#10B981]/35'
              : 'text-[#A39E93] hover:text-[#EDEAE4]'
          }`}
        >
          <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">Giả lập người</span>
        </button>
      </div>

      {/* TAB 1: HUMILIATION & PSYCHOLOGICAL CHAT */}
      {activeTab === 'humiliate' && (
        <div className="flex-1 flex flex-col min-h-0">
          {/* Intensity, Language & Cruelty Header */}
          <div className="px-4 py-3.5 border-b border-[#EDEAE4]/8 flex flex-col gap-3">
            <div className="flex items-center justify-between text-xs gap-2">
              <span className="text-[#A39E93]">Chế độ trừng phạt</span>
              <div className="flex items-center gap-2">
                <select
                  aria-label="Ngôn ngữ chat cà khịa"
                  data-testid="arena-chat-lang-select"
                  value={chatLang}
                  onChange={(e) => onChangeChatLang(e.target.value as ChatLanguage)}
                  className="h-6 px-2 rounded-md bg-[#0F1219] border border-[#EDEAE4]/14 text-[11px] font-semibold text-[#E6C384] cursor-pointer"
                >
                  <option value="en">EN Gen-Z</option>
                  <option value="vi">Tiếng Việt</option>
                  <option value="mix">Song ngữ</option>
                </select>
                <span className="font-mono-num font-semibold text-[#FCA5A5]">
                  {crueltyMeter}/100
                </span>
              </div>
            </div>

            {/* Cruelty progress bar */}
            <div className="w-full h-1.5 rounded-full bg-[#0B0D11] overflow-hidden">
              <div
                className="h-full transition-all duration-300"
                style={{
                  width: `${Math.max(6, crueltyMeter)}%`,
                  backgroundColor: crueltyMeter >= 65 ? '#DC2626' : crueltyMeter >= 30 ? '#D97706' : '#C89B54',
                }}
              />
            </div>

            <div className="grid grid-cols-3 gap-1.5">
              {(
                [
                  { id: 'subtle', label: 'Mỉa mai' },
                  { id: 'ruthless', label: 'Tàn nhẫn' },
                  { id: 'humiliate', label: 'Sỉ nhục' },
                ] as { id: HumiliationLevel; label: string }[]
              ).map((lvl) => (
                <button
                  key={lvl.id}
                  type="button"
                  onClick={() => onChangeHumiliationLevel(lvl.id)}
                  className={`py-1.5 px-2 rounded-lg text-xs font-semibold border transition-colors cursor-pointer whitespace-nowrap ${
                    humiliationLevel === lvl.id
                      ? lvl.id === 'humiliate'
                        ? 'bg-[#2A1417] border-[#DC2626]/70 text-[#FEF2F2]'
                        : 'bg-[#1D222E] border-[#C89B54]/70 text-[#F6F2EA]'
                      : 'bg-[#0F1219] border-[#EDEAE4]/8 text-[#A39E93] hover:text-[#EDEAE4]'
                  }`}
                >
                  {lvl.label}
                </button>
              ))}
            </div>

            {/* Live Cute Anime Mood / Predator / Opening readout */}
            <div className="text-xs text-[#A39E93] flex flex-wrap items-center gap-x-2 gap-y-1">
              <span
                data-testid="arena-cute-mood-badge"
                className={`font-semibold ${
                  cuteMoodTone === 'yandere'
                    ? 'text-[#FCA5A5]'
                    : cuteMoodTone === 'hunt'
                      ? 'text-[#FDE68A]'
                      : cuteMoodTone === 'oops'
                        ? 'text-[#93C5FD]'
                        : 'text-[#FBCFE8]'
                }`}
              >
                {cuteMoodLabel || emotion.moodLabelVi}
              </span>
              {facetState && (
                <span
                  data-testid="arena-facet-badge"
                  className="font-mono-num text-[9.5px] font-bold px-1.5 py-0.5 rounded border border-[#38BDF8]/40 bg-[#0F172A] text-[#7DD3FC]"
                >
                  {facetState.badgeLabel}
                </span>
              )}
              {isAutopilot && (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="text-[#F9A8D4] font-medium">Autopilot</span>
                </>
              )}
              <span aria-hidden="true">·</span>
              <span>Hưng phấn {Math.round(emotion.smugness)}%</span>
              {activeOpeningLine && (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="text-[#E6C384] font-medium" data-testid="arena-opening-indicator">
                    📖 {activeOpeningLine}
                  </span>
                </>
              )}
              {lastDecisionMeta?.isManicMode &&
                (!lastDecisionMeta?.disrespectLabel || lastDecisionMeta.disrespectLabel === activeOpeningLine) && (
                  <>
                    <span aria-hidden="true">·</span>
                    <span className="text-[#FCA5A5] font-medium">Cuồng sát</span>
                  </>
                )}
              {lastDecisionMeta?.isEarlyShieldActive && (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="text-[#6EE7B7] font-medium" data-testid="arena-shield-indicator">
                    Khiên ≤20 nước
                  </span>
                </>
              )}
              {lastDecisionMeta?.isTacticalShieldActive && lastDecisionMeta.tacticalShieldSource && (
                <>
                  <span aria-hidden="true">·</span>
                  <span
                    className={`font-medium ${lastDecisionMeta.tacticalShieldSource === '!!' ? 'text-[#22D3EE]' : 'text-[#60A5FA]'}`}
                    data-testid="arena-tactical-shield-indicator"
                  >
                    Khiên {lastDecisionMeta.tacticalShieldSource} ({lastDecisionMeta.tacticalShieldMovesRemaining} nước)
                  </span>
                </>
              )}
              {lastDecisionMeta?.isBlunderDoubleTake && (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="text-[#F59E0B] font-medium">Blunder Double-Take</span>
                </>
              )}
              {lastDecisionMeta?.disrespectLabel && lastDecisionMeta.disrespectLabel !== activeOpeningLine && (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="text-[#FCA5A5] font-medium">{lastDecisionMeta.disrespectLabel}</span>
                </>
              )}
            </div>

            {timeControlMins <= 1 && bulletTelemetry && (
              <div
                data-testid="arena-bullet-chain"
                className="rounded-lg bg-[#161026] border border-[#A855F7]/35 px-2.5 py-2 flex flex-col gap-1.5"
              >
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="font-bold text-[#E9D5FF] inline-flex items-center gap-1">
                    <Zap className="w-3 h-3 text-[#C084FC] shrink-0" />
                    <span>Bullet 1p · Dự đoán {bulletTelemetry.steps.length || 1} nước</span>
                  </span>
                  <span className="font-mono-num text-[10px] text-[#C4B5FD]">
                    Khớp {bulletTelemetry.hits} · Đổi {bulletTelemetry.replans} · Ẩn bot {bulletTelemetry.stealthScore}%
                  </span>
                </div>
                {bulletTelemetry.steps.length > 0 ? (
                  <div className="flex flex-wrap items-center gap-1 text-[10px] font-mono-num">
                    {bulletTelemetry.steps.map((st, idx) => {
                      const isDone = idx < bulletTelemetry.cursor;
                      const isNext = idx === bulletTelemetry.cursor;
                      return (
                        <span
                          key={`${bulletTelemetry.batchId}-${st.stepIndex}`}
                          className={`px-1.5 py-0.5 rounded border ${
                            isNext
                              ? 'bg-[#3B1764] border-[#C084FC]/70 text-[#FAF5FF] font-bold'
                              : isDone
                                ? 'bg-[#0F1B1A] border-[#10B981]/35 text-[#6EE7B7] line-through opacity-75'
                                : 'bg-[#0E111B] border-[#EDEAE4]/10 text-[#A39E93]'
                          }`}
                        >
                          {st.stepIndex}.{st.expectedOppSan}→{st.myPremoveSan}
                        </span>
                      );
                    })}
                  </div>
                ) : (
                  <div className="text-[10px] text-[#C4B5FD]/80 truncate">{bulletTelemetry.lastEventVi}</div>
                )}
              </div>
            )}
          </div>

          {/* Chat Feed */}
          <div className="flex-1 overflow-y-auto px-4 py-3.5 space-y-3" data-testid="humiliation-chat">
            {chatMessages.length === 0 && !isBotTypingChat && (
              <div className="text-xs text-[#7D786F] py-6 text-center leading-relaxed">
                {persona.name} đang giữ im lặng quan sát ván cờ. Hãy thử đi một nước sai lầm hoặc treo quân để xem cơ chế Săn mồi &amp; Sỉ nhục kích hoạt.
              </div>
            )}

            {chatMessages.map((msg) => (
              <div key={msg.id} className={`flex flex-col gap-1 ${msg.sender === 'user' ? 'items-end' : ''}`}>
                <div
                  className={`flex items-center gap-2 text-[11px] text-[#7D786F] ${
                    msg.sender === 'user' ? 'justify-end' : 'justify-between w-full'
                  }`}
                >
                  <span
                    className={
                      msg.sender === 'bot'
                        ? msg.senderLabel
                          ? 'text-[#F9A8D4] font-semibold'
                          : 'text-[#E6C384] font-semibold'
                        : msg.sender === 'user'
                          ? 'text-[#F9A8D4] font-semibold'
                          : 'text-[#A39E93]'
                    }
                  >
                    {msg.sender === 'bot'
                      ? msg.senderLabel || `${persona.name} (@${persona.handle})`
                      : msg.sender === 'user'
                        ? 'Anh'
                        : 'Phân tích đòn trừng phạt'}
                  </span>
                  <span className="font-mono-num">Nước {msg.moveNum}</span>
                </div>
                <div
                  className={`rounded-xl px-3.5 py-2.5 text-sm leading-relaxed border ${
                    msg.sender === 'user'
                      ? 'bg-[#2A1727] border-[#F472B6]/45 text-[#FCE7F3] max-w-[88%]'
                      : msg.sender === 'system'
                        ? 'bg-[#0F1219] border-[#EDEAE4]/8 text-[#C4BFB5] text-xs'
                        : msg.severity === 'brutal'
                          ? 'bg-[#221216] border-[#DC2626]/45 text-[#FEF2F2]'
                          : 'bg-[#191E2A] border-[#EDEAE4]/10 text-[#EDEAE4]'
                  }`}
                >
                  <div>{msg.text}</div>
                  {msg.cognitive &&
                    (msg.cognitive.sweetTrapBadge ||
                      msg.cognitive.memoryBadge ||
                      msg.cognitive.milestoneTag ||
                      msg.cognitive.flavorLabelVi ||
                      msg.cognitive.tempoLabelVi ||
                      msg.cognitive.boardFactLine) && (
                      <div
                        className="mt-1.5 pt-1.5 border-t border-[#EDEAE4]/10 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[10px] font-mono-num"
                        data-testid="shiro-cognitive-chips"
                      >
                        {msg.cognitive.sweetTrapBadge && (
                          <span className="text-[#FDA4AF] font-semibold">
                            {msg.cognitive.sweetTrapBadge}
                          </span>
                        )}
                        {msg.cognitive.memoryBadge && (
                          <span
                            className={`font-semibold ${
                              msg.cognitive.memoryTier === 'CLEAR_MEMORY'
                                ? 'text-[#6EE7B7]'
                                : 'text-[#FCD34D]'
                            }`}
                          >
                            {msg.cognitive.memoryBadge}
                            {msg.cognitive.hasHesitate ? ' · khựng nhịp' : ''}
                          </span>
                        )}
                        {msg.cognitive.milestoneTag && (
                          <span className="text-[#E6C384] font-semibold">
                            {msg.cognitive.milestoneTag}
                          </span>
                        )}
                        {msg.cognitive.flavorLabelVi && (
                          <span className="text-[#C4B5FD] font-semibold">
                            {msg.cognitive.flavorLabelVi}
                          </span>
                        )}
                        {msg.cognitive.tempoLabelVi && (
                          <span className="text-[#67E8F9] font-semibold">
                            {msg.cognitive.tempoLabelVi}
                          </span>
                        )}
                        {msg.cognitive.boardFactLine && (
                          <span
                            className="text-[#94A3B8] truncate max-w-full"
                            title={`Caïssa-Lite: ${msg.cognitive.boardFactLine}`}
                          >
                            Fact: {msg.cognitive.boardFactLine}
                          </span>
                        )}
                      </div>
                    )}
                </div>
              </div>
            ))}

            {streamingThought !== null && streamingThought.length > 0 && (
              <div className="flex flex-col gap-1" data-testid="shiro-streaming-thought">
                <div className="flex items-center justify-between text-[11px] text-[#67E8F9]">
                  <span className="font-semibold">Kurogane Shiro đang lẩm bẩm...</span>
                  <span className="font-mono-num text-[10px]">Talk-Then-Move</span>
                </div>
                <div className="rounded-xl px-3.5 py-2.5 text-sm leading-relaxed border bg-[#0E1E2B] border-[#38BDF8]/50 text-[#E0F2FE]">
                  {streamingThought}▍
                </div>
              </div>
            )}

            {isBotTypingChat && (
              <div className="text-xs text-[#C89B54] flex items-center gap-2 py-1">
                <MessageSquareWarning className="w-3.5 h-3.5" />
                <span>{persona.name} đang gõ tin nhắn theo nhịp WPM người thật...</span>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Shiro Quick Interaction Bar + 2-Way Chat Input */}
          {(onPlayerReaction || onSendShiroChat) && (
            <div className="border-t border-[#EDEAE4]/10 bg-[#0C1018] px-3 py-2 space-y-1.5">
              {onPlayerReaction && (
                <div className="flex items-center gap-1.5 overflow-x-auto" data-testid="soul-reaction-bar">
                  <button
                    type="button"
                    data-testid="react-pat-btn"
                    onClick={() => onPlayerReaction('pat')}
                    title="Xoa đầu khen bé (-2.0 Cay cú, +2.2 Tự tin → Autopilot)"
                    className="inline-flex items-center gap-1 px-2 h-6 rounded-md bg-[#221824] hover:bg-[#312035] border border-[#F472B6]/40 text-[11px] font-semibold text-[#FBCFE8] cursor-pointer whitespace-nowrap shrink-0 transition-colors focus-visible:outline-2 focus-visible:outline-[#C89B54]"
                  >
                    <span aria-hidden="true">🍬</span>
                    <span>Xoa đầu khen</span>
                  </button>
                  <button
                    type="button"
                    data-testid="react-tease-btn"
                    onClick={() => onPlayerReaction('tease')}
                    title="Chọc quê bé (+2.0 Cay cú → Yandere khô máu)"
                    className="inline-flex items-center gap-1 px-2 h-6 rounded-md bg-[#26191B] hover:bg-[#3B1E24] border border-[#F87171]/40 text-[11px] font-semibold text-[#FECACA] cursor-pointer whitespace-nowrap shrink-0 transition-colors focus-visible:outline-2 focus-visible:outline-[#C89B54]"
                  >
                    <span aria-hidden="true">😜</span>
                    <span>Chọc quê bé</span>
                  </button>
                  <button
                    type="button"
                    data-testid="react-draw-btn"
                    onClick={() => onPlayerReaction('offer_draw')}
                    title="Xin bé tha (Hòa)"
                    className="inline-flex items-center gap-1 px-2 h-6 rounded-md bg-[#1C1F2B] hover:bg-[#172826] border border-[#10B981]/35 text-[11px] font-semibold text-[#A7F3D0] cursor-pointer whitespace-nowrap shrink-0 transition-colors focus-visible:outline-2 focus-visible:outline-[#C89B54]"
                  >
                    <span aria-hidden="true">🏳️</span>
                    <span>Xin bé tha (Hòa)</span>
                  </button>
                </div>
              )}

              {onSendShiroChat && (
                <form
                  onSubmit={submitChatDraft}
                  className="flex items-center gap-1.5"
                  data-testid="arena-shiro-chat-form"
                >
                  <input
                    type="text"
                    data-testid="shiro-chat-input"
                    value={chatDraft}
                    onChange={(e) => setChatDraft(e.target.value)}
                    placeholder="Nhắn cho Shiro..."
                    maxLength={240}
                    className="flex-1 min-w-0 h-8 px-2.5 rounded-lg bg-[#131823] border border-[#EDEAE4]/14 text-xs text-[#EDEAE4] placeholder-[#64748B] focus:outline-none focus:border-[#F472B6]/70 focus-visible:outline-2 focus-visible:outline-[#C89B54]"
                  />
                  <button
                    type="submit"
                    data-testid="shiro-chat-send-btn"
                    className="inline-flex items-center justify-center gap-1 px-2.5 h-8 rounded-lg bg-[#BE185D] hover:bg-[#DB2777] text-white text-xs font-semibold cursor-pointer whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-[#C89B54]"
                  >
                    <Send className="w-3 h-3" />
                    <span>Gửi</span>
                  </button>
                  {onToggleAiChat && (
                    <button
                      type="button"
                      data-testid="ai-chat-toggle-btn"
                      onClick={onToggleAiChat}
                      title={
                        cloudShiroConfigured
                          ? 'Bật/Tắt cloud Qwen4-35B-A3B (NVIDIA NIM)'
                          : 'Chưa cấu hình NVIDIA_API_KEY trên server — đang dùng Offline v4.1'
                      }
                      className={`inline-flex items-center gap-1 px-2 h-8 rounded-lg border text-[11px] font-bold cursor-pointer whitespace-nowrap shrink-0 transition-colors focus-visible:outline-2 focus-visible:outline-[#C89B54] ${
                        aiChatEnabled
                          ? 'bg-[#0C2D3E] border-[#38BDF8]/65 text-[#BAE6FD]'
                          : 'bg-[#171C26] border-[#EDEAE4]/14 text-[#94A3B8]'
                      }`}
                    >
                      <Cloud className="w-3 h-3" />
                      <span>{aiChatEnabled ? 'AI ON' : 'AI OFF'}</span>
                    </button>
                  )}
                  <button
                    type="button"
                    data-testid="chat-lang-toggle"
                    onClick={() => (onToggleChatLang ? onToggleChatLang() : onChangeChatLang(chatLang === 'vi' ? 'en' : 'vi'))}
                    title="Switch Shiro chat language (EN default / VI backup)"
                    className={`inline-flex items-center gap-1 px-2 h-8 rounded-lg border text-[11px] font-bold cursor-pointer whitespace-nowrap shrink-0 transition-colors focus-visible:outline-2 focus-visible:outline-[#C89B54] ${
                      chatLang === 'vi'
                        ? 'bg-[#3B2507] border-[#FBBF24]/60 text-[#FEF3C7]'
                        : 'bg-[#3B0D25] border-[#F472B6]/60 text-[#FCE7F3]'
                    }`}
                  >
                    <Globe className="w-3 h-3" />
                    <span>{chatLang === 'vi' ? 'VI' : 'EN'}</span>
                  </button>
                </form>
              )}
            </div>
          )}

          {/* Compact Live Move Strip at bottom of Tab 1 */}
          <div className="px-4 py-2 border-t border-[#EDEAE4]/8 bg-[#0F1219] flex items-center justify-between text-xs">
            <span className="text-[#A39E93] truncate">
              {isBotThinking ? thinkingLabel : lastDecisionMeta ? lastDecisionMeta.pacingTagVi : 'Sẵn sàng đối đầu'}
            </span>
            <button
              type="button"
              onClick={onToggleHints}
              className="text-xs font-semibold text-[#C89B54] hover:text-[#E6C384] cursor-pointer whitespace-nowrap ml-2"
            >
              {showHints ? 'Ẩn mũi tên gợi ý' : 'Hiện mũi tên gợi ý'}
            </button>
          </div>
        </div>
      )}

      {/* TAB 2: TACTICAL ANALYSIS & MOVE REVIEW */}
      {activeTab === 'analysis' && (
        <div className="flex-1 flex flex-col min-h-0">
          <div className="px-4 py-3.5 border-b border-[#EDEAE4]/8 space-y-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="text-[#A39E93]">
                Giai đoạn: <strong className="text-[#EDEAE4]">{analysis?.phase === 'OPENING' ? 'Khai cuộc' : analysis?.phase === 'ENDGAME' ? 'Tàn cuộc' : 'Trung cuộc'}</strong>
              </span>
              <span className="font-mono-num text-[#A39E93]">
                Độ căng: {Math.round((analysis?.tension ?? 0) * 100)}%
              </span>
            </div>

            {analysis?.threatMoveSan && (
              <div className="px-3 py-2 rounded-lg bg-[#261418] border border-[#DC2626]/40 text-xs text-[#FCA5A5]">
                Đe dọa trực tiếp: <strong className="font-mono-num text-white">{analysis.threatMoveSan}</strong>
              </div>
            )}

            {analysis && analysis.hangingSquares.length > 0 && (
              <div className="text-xs text-[#F59E0B]">
                Quân đang bị treo:{' '}
                <span className="font-mono-num font-semibold">
                  {analysis.hangingSquares.slice(0, 3).map((h) => `${h.piece.toUpperCase()}@${h.square}`).join(' · ')}
                </span>
              </div>
            )}

            <div className="space-y-1.5 pt-1">
              <div className="text-[11px] font-semibold text-[#A39E93]">Top nhánh tính toán (MultiPV)</div>
              {(analysis?.candidates || []).slice(0, 3).map((cand, i) => (
                <div
                  key={`${cand.uci}-${i}`}
                  className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-[#0F1219] border border-[#EDEAE4]/8 text-xs"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-mono-num font-bold text-[#E6C384] w-12 shrink-0">{cand.san}</span>
                    <span className="text-[#A39E93] truncate">
                      {cand.motifs.length > 0 ? cand.motifs[0].labelVi : cand.pv.slice(0, 3).join(' ')}
                    </span>
                  </div>
                  <span className="font-mono-num font-semibold text-[#EDEAE4] shrink-0">
                    {cand.mate !== null ? `M${Math.abs(cand.mate)}` : `${cand.evalWhite >= 0 ? '+' : ''}${cand.evalWhite.toFixed(1)}`}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto px-4 py-3">
            {movePairs.length === 0 ? (
              <div className="text-xs text-[#7D786F] text-center py-8">Chưa có nước đi nào.</div>
            ) : (
              <div className="space-y-1">
                {movePairs.map((pair) => (
                  <div
                    key={pair.num}
                    className="grid grid-cols-12 items-center px-2 py-1.5 rounded-lg hover:bg-[#191E2A] text-xs font-mono-num"
                  >
                    <span className="col-span-2 text-[#7D786F]">{pair.num}.</span>
                    <div className="col-span-5 flex items-center gap-1.5">
                      {pair.white && (
                        <>
                          <span className="text-[#F6F2EA] font-semibold">{pair.white.san}</span>
                          <span
                            className="text-[11px] font-bold"
                            style={{ color: pair.white.classification.color }}
                            title={pair.white.classification.labelVi}
                          >
                            {pair.white.classification.sym}
                          </span>
                        </>
                      )}
                    </div>
                    <div className="col-span-5 flex items-center gap-1.5">
                      {pair.black && (
                        <>
                          <span className="text-[#D6D0C4] font-semibold">{pair.black.san}</span>
                          <span
                            className="text-[11px] font-bold"
                            style={{ color: pair.black.classification.color }}
                            title={pair.black.classification.labelVi}
                          >
                            {pair.black.classification.sym}
                          </span>
                          {pair.black.thinkSec !== undefined && (
                            <span className="text-[10px] text-[#7D786F] ml-auto">{pair.black.thinkSec.toFixed(1)}s</span>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: ANTI-DETECTION HUMAN MIMICRY TELEMETRY */}
      {activeTab === 'mimicry' && (
        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-5">
          {/* Turing Human-Likeness Score */}
          <div className="p-4 rounded-xl bg-[#0F1219] border border-[#EDEAE4]/10 space-y-3">
            <div className="flex items-baseline justify-between">
              <div>
                <div className="text-xs text-[#A39E93]">Chỉ số giống người thật (Turing Audit)</div>
                <div className="text-sm font-semibold text-[#6EE7B7] mt-0.5">{audit.antiDetectionGrade}</div>
              </div>
              <div className="font-mono-num text-3xl font-bold text-[#F6F2EA]">{audit.overallScore}%</div>
            </div>
            <p className="text-xs text-[#A39E93] leading-relaxed">{audit.summaryVi}</p>

            <div className="grid grid-cols-3 gap-2 pt-2 border-t border-[#EDEAE4]/8 text-xs">
              <div>
                <div className="text-[#7D786F]">Nhịp thời gian</div>
                <div className="font-mono-num font-bold text-[#EDEAE4] mt-0.5">{audit.timingRealism}%</div>
              </div>
              <div>
                <div className="text-[#7D786F]">Nước tự nhiên</div>
                <div className="font-mono-num font-bold text-[#EDEAE4] mt-0.5">{audit.moveNaturalness}%</div>
              </div>
              <div>
                <div className="text-[#7D786F]">Độ lệch ACPL</div>
                <div className="font-mono-num font-bold text-[#EDEAE4] mt-0.5">{audit.acplVariance}%</div>
              </div>
            </div>
          </div>

          {/* Cognitive Delay v3.1 Factors Readout */}
          <div className="p-3.5 rounded-xl bg-[#0F1219] border border-[#EDEAE4]/10 space-y-2" data-testid="delay-factors-panel">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#D6D0C4] inline-flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-[#C89B54]" />
                <span>Bộ điều chế Delay nhận thức v3.1</span>
              </span>
              <span className="font-mono-num text-[11px] text-[#A39E93]">
                {lastDecisionMeta ? lastDecisionMeta.pacingTagVi : 'Đang chờ mẫu'}
              </span>
            </div>
            <p className="text-[11px] text-[#8E99AD] leading-relaxed">
              Kết hợp Out-of-Book Cliff, Wake-Up Latency (trễ định thần khi đối thủ nghĩ lâu), đồng bộ nhịp Tempo, quét khoảng cách quân &amp; kiểm tra chống hòa Pat.
            </p>
            <div className="text-xs font-mono-num text-[#E6C384]">
              {lastDecisionMeta && lastDecisionMeta.delayFactors.length > 0
                ? lastDecisionMeta.delayFactors.join(' · ')
                : 'BookFlow · Ex-Gauss + Lognormal · JitterFloor'}
            </div>
          </div>

          {/* Think-Time Distribution Chart */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#D6D0C4]">Biểu đồ thời gian suy nghĩ (Ex-Gauss + Lognormal)</span>
              <span className="font-mono-num text-[#7D786F]">{thinkHistorySec.length} nước</span>
            </div>
            <div className="h-24 rounded-xl bg-[#0F1219] border border-[#EDEAE4]/8 p-3 flex items-end gap-1.5">
              {thinkHistorySec.length === 0 ? (
                <div className="w-full h-full flex items-center justify-center text-xs text-[#7D786F]">
                  Chưa có mẫu thời gian — biểu đồ tự vẽ sau mỗi nước bot đi
                </div>
              ) : (
                thinkHistorySec.slice(-18).map((sec, idx) => {
                  const pct = Math.max(12, Math.min(100, (sec / 4.5) * 100));
                  const isTank = sec >= 2.3;
                  return (
                    <div key={idx} className="flex-1 flex flex-col items-center justify-end h-full gap-1" title={`${sec.toFixed(1)}s`}>
                      <div
                        className="w-full rounded-t transition-all duration-300"
                        style={{
                          height: `${pct}%`,
                          backgroundColor: isTank ? '#DC2626' : '#C89B54',
                          opacity: 0.85,
                        }}
                      />
                    </div>
                  );
                })
              )}
            </div>
            <div className="text-[11px] text-[#7D786F] flex justify-between">
              <span>Cột vàng: Phản xạ / Tính nhanh</span>
              <span>Cột đỏ: Blunder Double-Take / Thoát sách / Ngâm sâu</span>
            </div>
          </div>

          {/* Continuous Persona DNA */}
          <div className="space-y-2 text-xs">
            <div className="font-semibold text-[#D6D0C4] flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-[#C89B54]" />
              <span>Hồ sơ tâm lý ván hiện tại</span>
            </div>
            <div className="rounded-xl bg-[#0F1219] border border-[#EDEAE4]/8 divide-y divide-[#EDEAE4]/6">
              <div className="px-3.5 py-2 flex justify-between">
                <span className="text-[#A39E93]">Nhân cách</span>
                <span className="text-[#EDEAE4] font-medium">{persona.name} · {persona.archetypeVi}</span>
              </div>
              <div className="px-3.5 py-2 flex justify-between">
                <span className="text-[#A39E93]">Hệ số tốc độ (Continuous)</span>
                <span className="font-mono-num text-[#EDEAE4]">{persona.speedFactor.toFixed(2)}x</span>
              </div>
              <div className="px-3.5 py-2 flex justify-between">
                <span className="text-[#A39E93]">Đỉnh trung cuộc (U-Curve)</span>
                <span className="font-mono-num text-[#EDEAE4]">Nước {persona.peakMove.toFixed(1)}</span>
              </div>
              <div className="px-3.5 py-2 flex justify-between">
                <span className="text-[#A39E93]">Mức độ mệt mỏi / Cáu</span>
                <span className="font-mono-num text-[#EDEAE4]">
                  {emotion.fatigue}% / {Math.round(emotion.tilt)}%
                </span>
              </div>
            </div>
          </div>
        </div>
      )}
    </aside>
  );
};
