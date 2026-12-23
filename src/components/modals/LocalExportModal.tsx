import React, { useEffect, useState } from 'react';
import { LocalPythonFile, loadUpgradedPythonSuite } from '../../engine/pythonSuiteGenerator';
import { HumiliationLevel } from '../../engine/humiliationEngine';
import { PhantomCrestSvg } from '../board/ChessPieces';
import { Check, Copy, Download, X, Terminal, ShieldAlert } from 'lucide-react';

interface LocalExportModalProps {
  open: boolean;
  onClose: () => void;
  humiliationLevel: HumiliationLevel;
  defaultElo: number;
}

export const LocalExportModal: React.FC<LocalExportModalProps> = ({
  open,
  onClose,
  humiliationLevel,
  defaultElo,
}) => {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [copiedFile, setCopiedFile] = useState<string | null>(null);
  const [downloadedFile, setDownloadedFile] = useState<string | null>(null);
  const [files, setFiles] = useState<LocalPythonFile[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    let active = true;
    setLoading(true);
    loadUpgradedPythonSuite({
      stockfishName: 'stockfish-windows-x86-64-universal.exe',
      maiaModelDir: 'UofTCSSLab__Maia3-79M',
      defaultHumiliation: humiliationLevel,
      defaultElo,
    })
      .then((loaded) => {
        if (active) setFiles(loaded);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, humiliationLevel, defaultElo]);

  if (!open) return null;

  const current = files[selectedIdx] || files[0];

  const handleCopy = async () => {
    if (!current) return;
    try {
      await navigator.clipboard.writeText(current.code);
      setCopiedFile(current.filename);
      setTimeout(() => setCopiedFile(null), 2200);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = current.code;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      setCopiedFile(current.filename);
      setTimeout(() => setCopiedFile(null), 2200);
    }
  };

  const handleDownload = (filename: string, code: string) => {
    const blob = new Blob([code], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    setDownloadedFile(filename);
    setTimeout(() => setDownloadedFile(null), 2200);
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-[#07090D]/85 flex items-center justify-center p-4 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label="Xuất mã Python Local v4.1 cho Stockfish Universal và Maia3-79M"
      data-testid="local-export-modal"
    >
      <div className="w-full max-w-5xl max-h-[90vh] rounded-2xl bg-[#131720] border border-[#EDEAE4]/14 shadow-2xl flex flex-col overflow-hidden">
        {/* Modal Header */}
        <div className="px-6 py-4 border-b border-[#EDEAE4]/10 flex items-center justify-between gap-4 bg-[#0F1219]">
          <div className="flex items-center gap-3 min-w-0">
            <Terminal className="w-5 h-5 text-[#C89B54] shrink-0" />
            <div className="min-w-0">
              <h2 className="font-display text-xl font-bold text-[#F6F2EA] truncate">
                Bộ Mã Nâng Cấp Local v4.1 (Brain · Soul · Arm · Khóa An Toàn 4 Lớp)
              </h2>
              <p className="text-xs text-[#A39E93] mt-0.5 truncate">
                Cấu hình sẵn cho stockfish-windows-x86-64-universal.exe · UofTCSSLab__Maia3-79M · Chế độ {humiliationLevel.toUpperCase()}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng cửa sổ xuất mã Python"
            className="w-9 h-9 rounded-lg bg-[#1A202D] hover:bg-[#252D3F] text-[#D6D0C4] flex items-center justify-center cursor-pointer shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* .EXE Icon Fix Banner + Direct .ICO Download */}
        <div className="px-6 py-2.5 border-b border-[#EDEAE4]/8 bg-[#18140F] flex flex-wrap sm:flex-nowrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0 flex-1">
            <PhantomCrestSvg className="w-7 h-7 shrink-0" />
            <div className="text-xs text-[#E6D6B8] leading-snug">
              <strong className="text-[#F6D693]">Vì sao build .EXE giữ nguyên siêu nhẹ?</strong>{' '}
              <code className="font-mono-num text-[#FDE68A]">build.bat v4.1</code> loại trừ{' '}
              <code className="font-mono-num text-[#FDE68A]">torch / maia3</code>, tự kiểm tra{' '}
              <code className="font-mono-num text-[#FDE68A]">UofTCSSLab__Maia3-79M</code> và nhúng đủ{' '}
              <code className="font-mono-num text-[#FDE68A]">phantom_chess.ico</code> + <code className="font-mono-num text-[#FDE68A]">AppUserModelID</code>!
            </div>
          </div>
          <a
            href="/phantom_chess.ico"
            download="phantom_chess.ico"
            data-testid="download-ico-btn"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#2A2113] hover:bg-[#3A2D19] border border-[#C89B54]/60 text-xs font-bold text-[#F6D693] whitespace-nowrap shrink-0 transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Tải phantom_chess.ico</span>
          </a>
        </div>

        {/* File Tabs */}
        <div className="px-6 pt-3 pb-2 border-b border-[#EDEAE4]/8 flex flex-wrap items-center justify-between gap-3 bg-[#11151E]">
          <div className="flex items-center gap-1.5 flex-wrap">
            {files.map((f, idx) => (
              <button
                key={f.filename}
                type="button"
                onClick={() => setSelectedIdx(idx)}
                className={`px-3 py-2 rounded-lg text-xs font-mono-num font-semibold transition-colors cursor-pointer whitespace-nowrap ${
                  selectedIdx === idx
                    ? 'bg-[#C89B54] text-[#0B0D11]'
                    : 'bg-[#191E2A] text-[#A39E93] hover:text-[#EDEAE4]'
                }`}
              >
                {f.filename}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCopy}
              disabled={!current}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#1C2332] hover:bg-[#262F42] disabled:opacity-45 border border-[#EDEAE4]/12 text-xs font-semibold text-[#EDEAE4] cursor-pointer whitespace-nowrap"
            >
              {current && copiedFile === current.filename ? <Check className="w-3.5 h-3.5 text-[#10B981]" /> : <Copy className="w-3.5 h-3.5 text-[#C89B54]" />}
              <span>{current && copiedFile === current.filename ? 'Đã sao chép' : 'Sao chép mã'}</span>
            </button>

            <button
              type="button"
              onClick={() => current && handleDownload(current.filename, current.code)}
              disabled={!current}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#C89B54] hover:bg-[#D5AA66] disabled:opacity-45 text-xs font-bold text-[#0B0D11] cursor-pointer whitespace-nowrap"
            >
              {current && downloadedFile === current.filename ? <Check className="w-3.5 h-3.5" /> : <Download className="w-3.5 h-3.5" />}
              <span>{current ? (downloadedFile === current.filename ? 'Đã tải xuống' : `Tải ${current.filename}`) : 'Đang nạp...'}</span>
            </button>
          </div>
        </div>

        {/* File Summary & Code */}
        <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
          {!current || loading ? (
            <div className="flex-1 flex items-center justify-center bg-[#0A0C10] text-xs font-mono-num text-[#A39E93]">
              Đang nạp trực tiếp mã nguồn gốc từ repo...
            </div>
          ) : (
            <>
              <div className="px-6 py-3 border-b border-[#EDEAE4]/8 bg-[#131720] space-y-1.5">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-[#F6F2EA]">{current.titleVi}</span>
                  <span className="text-[10px] font-mono-num font-bold px-2 py-0.5 rounded bg-[#1E2534] text-[#C89B54]">
                    {current.badge}
                  </span>
                </div>
                <p className="text-xs text-[#A39E93] leading-relaxed">{current.descriptionVi}</p>
                <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#C89B54] pt-0.5">
                  {current.highlightsVi.map((h, i) => (
                    <span key={i}>• {h}</span>
                  ))}
                </div>
              </div>

              <div className="flex-1 overflow-auto bg-[#0A0C10] p-5">
                <pre className="text-xs font-mono-num text-[#D6D0C4] leading-relaxed whitespace-pre">
                  <code>{current.code}</code>
                </pre>
              </div>
            </>
          )}
        </div>

        {/* Compact Hotkey Footer */}
        <div className="px-6 py-2 border-t border-[#EDEAE4]/8 bg-[#0F1219] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#8E99AD]">
          <span className="inline-flex items-center gap-1.5">
            <ShieldAlert className="w-3.5 h-3.5 text-[#C89B54]" />
            Đặt đủ {files.length || 8} file cùng thư mục với <code className="font-mono-num text-[#EDEAE4]">chess_assistant.py</code> rồi chạy <code className="font-mono-num text-[#C89B54]">build.bat</code> (hoặc <code className="font-mono-num text-[#C89B54]">upgrade_and_build.bat</code>).
          </span>
          <span className="font-mono-num text-[#C89B54]">
            Alt+6 Chat · Alt+7 Tìm ô chat · Shift+Alt+7 Ghim tay · Alt+8 Trêu ngay
          </span>
        </div>
      </div>
    </div>
  );
};
