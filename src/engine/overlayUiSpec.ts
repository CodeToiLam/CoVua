import rawSpec from '../../shared_overlay_ui_spec.json';

export interface OverlayUiSpec {
  version: string;
  palette: {
    bgBase: string;
    bgSurface: string;
    bgPanel: string;
    borderSubtle: string;
    textPrimary: string;
    textMuted: string;
    accentIndigo: string;
    accentDanger: string;
    accentSecondary: string;
    accentCandidate: string;
  };
  layout: {
    iconRailWidthPx: number;
    rightPanelWidthPx: number;
    evalBarWidthPx: number;
    overlayFrameRadiusPx: number;
    overlayTitleBarHeightPx: number;
    overlayDrawerWidthPx: number;
    overlayAvatarSizePx: number;
    overlayDefaultOpacity: number;
    overlayMinOpacity: number;
    overlayMaxOpacity: number;
    cardRadiusPx: number;
  };
  arrows: {
    strokePx: number;
    primaryColor: string;
    attackColor: string;
    secondaryColor: string;
    candidateColor: string;
  };
  hotkeys: Array<{ key: string; label: string }>;
  armSafetyLocks: string[];
}

export const SHARED_OVERLAY_UI_SPEC: OverlayUiSpec = rawSpec as OverlayUiSpec;

export function buildOverlayConfigPatch(opts: {
  opacity: number;
  sketchArrowsEnabled: boolean;
  chatLanguage: 'en' | 'vi';
  autoChat: boolean;
  sfxBlip: boolean;
  facet: string;
}) {
  return {
    overlay_opacity: Math.max(
      SHARED_OVERLAY_UI_SPEC.layout.overlayMinOpacity,
      Math.min(SHARED_OVERLAY_UI_SPEC.layout.overlayMaxOpacity, Number(opts.opacity.toFixed(2)))
    ),
    sketch_arrows_enabled: opts.sketchArrowsEnabled,
    chat_language: opts.chatLanguage,
    auto_chat: opts.autoChat,
    sfx_blip: opts.sfxBlip,
    preferred_facet: opts.facet,
    ui_spec_version: SHARED_OVERLAY_UI_SPEC.version,
  };
}
