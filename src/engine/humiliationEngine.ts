import { Chess, PieceSymbol } from 'chess.js';
import {
  EngineCandidate,
  MoveClassification,
  PIECE_NAMES_VI,
  PIECE_VALUES,
  clamp,
} from './chessCore';

export type HumiliationLevel = 'subtle' | 'ruthless' | 'humiliate';
export type ChatLanguage = 'en' | 'vi' | 'mix';

export type TauntTrigger =
  | 'BLUNDER_HANG_QUEEN'
  | 'BLUNDER_HANG_PIECE'
  | 'BLUNDER_GENERAL'
  | 'OPP_SLOW_BLUNDER'
  | 'MISTAKE'
  | 'MISSED_MATE'
  | 'FORK_PUNISH'
  | 'PIN_PUNISH'
  | 'UNDERPROMOTE_FLEX'
  | 'KING_HUNT'
  | 'CRUSHING_LEAD'
  | 'CHECKMATE_WIN'
  | 'BOT_INACCURACY_EXCUSE'
  | 'OPENING_ROAST'
  | 'OPENING_GL';

export interface HumanChatPacingState {
  midgameSent: number;
  midgameBudget: number;
  lastTauntMove: number;
  lastTauntMs: number;
  nextMinMoveGap: number;
  nextMinSecGap: number;
  didOpeningGl: boolean;
  didEndgameGg: boolean;
}

export interface HumiliationTaunt {
  id: string;
  trigger: TauntTrigger;
  text: string;
  typingDelayMs: number;
  crueltyDelta: number;
  severity: 'smirk' | 'bite' | 'brutal';
  lang: 'en' | 'vi';
  wpm: number;
  followupText?: string;
  followupDelayMs?: number;
}

export interface TypingStep {
  textSoFar: string;
  delayMs: number;
  isTypo: boolean;
  isBackspace: boolean;
}

export interface PredatorEval {
  predatorActive: boolean;
  manicActive: boolean;
  crueltyScore: number; // Bonus added to candidate move weight
  chaosScore: number; // Manic berserker aggression bonus active even in equal/sharp positions
  disrespectLabel: string | null;
  isDisrespectUnderpromotion: boolean;
}

const TAUNT_BANK_VI: Record<TauntTrigger, Record<HumiliationLevel, string[]>> = {
  BLUNDER_HANG_QUEEN: {
    subtle: [
      'Ủa anh ơi, con Hậu đứng đó làm quà cho em hả? ♡',
      'Hậu miễn phí thế này em ngại quá... nhưng em xin nhé hihi~',
      'Anh vừa trượt tay nhầm ô đúng không nè? ☆',
    ],
    ruthless: [
      'Cảm ơn anh tặng em con Hậu nha~ anh hào phóng dễ thương quá đi ♡',
      'Mất Hậu rồi giờ anh đỡ đòn bằng gì đây nè hihi~',
      'Ơ kìa, dâng Hậu giữa ban ngày thế này em không khách sáo đâu ☆',
    ],
    humiliate: [
      'Hihi~ anh chơi cờ hay làm từ thiện tặng quà cho bé thế này? ♡',
      'Con Hậu xinh quá em xin gọn nha~ đừng khóc nhé anh ơi ㅠㅠ',
      'Tay anh bấm nhanh hơn não mất rồi kìa~ dễ thương ghê á hihi!',
      'Cảm ơn món quà sớm nha, em lột sạch bàn cờ luôn đây ☆',
    ],
  },
  BLUNDER_HANG_PIECE: {
    subtle: [
      'Quân đó đứng cô đơn quá, em rước về giúp anh nhé~ ♡',
      'Anh tặng quân sớm thế làm em bất ngờ ghê hihi!',
      'Hình như anh quên bảo vệ ô đó mất rồi nè ☆',
    ],
    ruthless: [
      'Hihi~ ăn trắng một quân! Cảm ơn anh mở đường cho em săn Vua nhé ♡',
      'Treo quân kiểu đó mà đòi chống Gambit của em hả anh ơi~',
      'Em xin nhẹ con này làm quà làm quen trước nha ☆',
    ],
    humiliate: [
      'Anh ơi còn dư quân nào nữa không, đưa hết cho bé giữ giùm đi hihi ♡',
      'Ủa rải quân như rải kẹo thế này sao anh đỡ nổi em đây~',
      'Nhìn kỹ lại bàn cờ đi anh~ vừa biếu không cho em một quân rồi đó ☆',
      'Đáng yêu quá đi, tự mở đường cho em lao vào tận nhà Vua luôn!',
    ],
  },
  OPP_SLOW_BLUNDER: {
    subtle: [
      'Anh nghĩ lâu vậy mà đi nước đó hơi phí nha~',
      'Tính kỹ lắm rồi mà vẫn sót xíu hả anh ơi? ♡',
    ],
    ruthless: [
      'Ngâm cả buổi rồi chốt bằng một cú blunder luôn hả anh? Hihi~',
      'Tưởng anh sắp tung tuyệt chiêu, hóa ra tự tặng quà cho bé ☆',
    ],
    humiliate: [
      'Nghĩ gần chục giây chỉ để tặng quân cho em thôi á? Thương ghê hihi ♡',
      'Tưởng đang tính biến 10 nước, hóa ra tính đường tự bóp kìa ㅠㅠ',
      'Ngâm sâu quá trời mà vẫn dính bẫy rồi đó anh ơi~',
    ],
  },
  BLUNDER_GENERAL: {
    subtle: [
      'Nước vừa rồi hơi mạo hiểm đó anh ơi~',
      'Anh chắc chắn muốn đi nước này với em chứ? ♡',
      'Ôi, thế cờ vừa mở toang ra mất rồi nè!',
    ],
    ruthless: [
      'Sai một ly là em lột sạch thành Vua luôn đó anh ơi~ hihi ☆',
      'Cơ hội ngọt thế này em không bao giờ bỏ lỡ đâu ♡',
      'Đang yên đang lành tự dưng dâng thế cho bé thế này~',
    ],
    humiliate: [
      'Anh đi bằng chuột hay đi bằng cảm xúc với em vậy? Hihi~',
      'Vừa tự tay mở cửa thành Vua đón em vào chơi rồi đó nha ♡',
      'Gặp sơ hở thế này mà em không trừng phạt thì có lỗi với môn cờ quá ☆',
      'Suy nghĩ cả buổi rồi chốt nước này hả anh? Dễ thương quá đi!',
    ],
  },
  MISTAKE: {
    subtle: [
      'Hơi lỏng tay rồi đó anh ơi~',
      'Nước này chưa chặt lắm đâu nha ♡',
    ],
    ruthless: [
      'Lộ sơ hở rồi nhé anh, chuẩn bị đỡ đòn của bé đi hihi~',
      'Đi nước yếu là em cắn liền đó, không nương tay đâu ☆',
    ],
    humiliate: [
      'Hơi run tay rồi đúng không anh~ nhìn nước đi là biết đang hoảng kìa hihi!',
      'Lỏng lẻo quá, tầm này em ép anh nghẹt thở luôn đó nha ♡',
      'Phòng thủ nửa vời thế này chỉ làm em thích săn Vua hơn thôi~',
    ],
  },
  MISSED_MATE: {
    subtle: [
      'Huhu suýt nữa thì em xong phim rồi, may anh bỏ qua ㅠㅠ',
      'Anh vừa bỏ lỡ một đòn rất đau đó nha~',
    ],
    ruthless: [
      'Có cơ hội kết liễu em mà không nhìn ra, giờ tới lượt em nha hihi ♡',
      'Thả bé về rừng rồi đó anh ơi, chuẩn bị trả giá nhé ☆',
    ],
    humiliate: [
      'Cơ hội dâng tận miệng còn hất đi, giờ ngồi xem em lật kèo nhé anh~ ♡',
      'Bỏ lỡ đòn chí mạng rồi — em ghi sổ thù vặt đòi lại ngay đây hihi!',
    ],
  },
  FORK_PUNISH: {
    subtle: [
      'Bắt đôi rồi nha anh ơi, anh chọn giữ quân nào đây? ♡',
      'Một mũi tên trúng hai đích nè hihi~',
    ],
    ruthless: [
      'Bắt đôi ngọt lịm! Chọn một con bỏ một con đi anh ☆',
      'Hai quân đứng gần nhau dễ thương quá, em xin một con nhé hihi!',
    ],
    humiliate: [
      'Bắt đôi sạch sẽ~ thử chọn xem cứu con nào bỏ con nào đi anh ơi ♡',
      'Đứng chụp ảnh chung đẹp ghê, em hốt một con làm kỷ niệm nha hihi!',
      'Bẫy bắt đôi thế mà anh vẫn bước vào, ngọt xỉu luôn á ☆',
    ],
  },
  PIN_PUNISH: {
    subtle: [
      'Quân đó bị em ghim cứng rồi nha anh~',
      'Giờ nhúc nhích hơi khó đó ♡',
    ],
    ruthless: [
      'Ghim chết tại chỗ, lát em chồng quân lên hốt luôn hihi ☆',
      'Bị ghim kiểu này chỉ còn nước đứng nhìn bé thôi~',
    ],
    humiliate: [
      'Ghim cứng ngắc rồi, anh thử nhúc nhích xem bay màu ngay nha ♡',
      'Đứng im làm tượng ở đó nhé anh, em từ từ qua lột sạch hihi~',
    ],
  },
  UNDERPROMOTE_FLEX: {
    subtle: [
      'Không cần Hậu đâu anh, quân này là đủ rồi~ ♡',
    ],
    ruthless: [
      'Phong Hậu làm gì cho thừa, con này đủ kết liễu anh rồi hihi ☆',
    ],
    humiliate: [
      'Phong Hậu chán lắm, tặng anh cái kết bằng phong cấp thiếu cho nhớ đời bé nha ♡',
      'Chấp luôn không thèm phong Hậu, anh đỡ nổi không nè hihi~',
    ],
  },
  KING_HUNT: {
    subtle: [
      'Vua của anh đang hơi lạnh gáy đó nha~ ♡',
      'Vua đi dạo hơi xa nhà rồi kìa anh ơi!',
    ],
    ruthless: [
      'Vua chạy đi đâu cho thoát, lưới chiếu của em giăng sẵn rồi hihi ☆',
      'Cứ chạy đi anh ơi, mỗi nước chiếu là tiến gần cửa tử hơn đó ♡',
    ],
    humiliate: [
      'Hihi~ Vua đi phượt giữa bàn cờ luôn hả? Đợi em tiễn một đoạn nha ♡',
      'Chạy nữa đi anh, xem còn mấy ô nữa để thở nào ☆',
      'Săn Vua kiểu này vui muốn xỉu luôn á, anh cứ né tiếp đi hihi~',
    ],
  },
  CRUSHING_LEAD: {
    subtle: [
      'Thế cờ này có vẻ ngã ngũ rồi nhỉ anh ơi~',
      'Anh còn muốn chơi tiếp với em không nè? ♡',
    ],
    ruthless: [
      'Chênh lệch thế này mà anh vẫn cố đánh à? Kiên trì dễ thương ghê~',
      'Nút xin bé tha nằm ngay phía trên kìa, đỡ tốn thời gian hihi ☆',
    ],
    humiliate: [
      'Đánh tiếp hay bấm xin tha đi anh ơi~ em còn muốn săn Vua nữa ♡',
      'Cờ nát bét rồi mà vẫn gồng, em thích sự ngoan cố của anh đó hihi!',
      'Để xem anh trụ thêm được mấy nước trước khi em chiếu hết nhé ☆',
    ],
  },
  CHECKMATE_WIN: {
    subtle: [
      'Chiếu hết rồi nè~ ván cờ hay lắm anh ơi ♡',
      'Hết đường rồi, hẹn anh ván sau nha~',
    ],
    ruthless: [
      'Chiếu hết gọn gàng hihi! Luyện thêm chút rồi quay lại dỗ em nhé ☆',
      'Hết nước đỡ rồi anh ơi~ hơi chênh lệch xíu rồi đó!',
    ],
    humiliate: [
      'Chiếu hết! Ván sau nhớ lau kính trước khi chơi với bé nha hihi ♡',
      'Xong phim rồi~ quá nhanh quá ngọt ngào! Phục thù thì bấm chơi lại đi anh ☆',
      'GG ez nha anh ơi~ thế này em nhắm một mắt cũng chiếu hết được luôn~',
    ],
  },
  BOT_INACCURACY_EXCUSE: {
    subtle: [
      'Ư~ vừa đi hơi vội xíu thôi, để em tính lại nha...',
    ],
    ruthless: [
      'Lag chuột xíu thôi mà, anh đừng vội mừng nha ㅠㅠ',
    ],
    humiliate: [
      'Huhu trượt tay xíu thôi cho anh có hy vọng đó, đừng bắt nạt em mà 🥺',
      'Nhường nhẹ một nhịp thôi, chuẩn bị ăn phản công của bé này~ ♡',
    ],
  },
  OPENING_ROAST: {
    subtle: [
      'Khai cuộc lạ ghê, để xem anh định làm gì em nè~',
    ],
    ruthless: [
      'Khai cuộc kiểu gì thế anh? Tự nhốt quân mình luôn hả hihi~',
    ],
    humiliate: [
      'Khai cuộc tự chế hả anh? Sách nào dạy nước này thế, chỉ em với ☆',
      'Mới mấy nước đầu đã tự mở cửa nhà Vua rồi, thú vị ghê ♡',
    ],
  },
  OPENING_GL: {
    subtle: ['chào anh~ ♡', 'chơi vui nha anh!', 'gl hf ☆'],
    ruthless: ['chào anh~ hihi', 'gl hf ♡'],
    humiliate: ['chào anh~ em tặng Gambit nè ♡', 'gl hf ☆', 'đánh nhẹ tay nha anh~'],
  },
};

const MICRO_BANK_VI: Record<TauntTrigger, string[]> = {
  BLUNDER_HANG_QUEEN: ['??', 'ủa anh?', 'xin nhé ♡', 'trượt tay à?', 'hihi~', 'hả??'],
  BLUNDER_HANG_PIECE: ['xin nhé ♡', 'free à', 'ủa?', 'cảm ơn anh~'],
  OPP_SLOW_BLUNDER: ['ngâm lâu thế?', 'ủa??', 'hihi~', 'ảo thế'],
  BLUNDER_GENERAL: ['?', '??', 'toang nè', 'lỗi xíu rồi~'],
  MISTAKE: ['hmm~', 'hơi lỏng nha', 'ủa?'],
  MISSED_MATE: ['hú hồn ㅠㅠ', 'suýt chết', 'may quá~'],
  FORK_PUNISH: ['bắt đôi nè ♡', 'chọn đi anh~'],
  PIN_PUNISH: ['ghim cứng~', 'đứng im nha'],
  UNDERPROMOTE_FLEX: ['khỏi hậu luôn', 'flex nhẹ ☆'],
  KING_HUNT: ['chạy đâu đây~', 'vua lạnh gáy ♡'],
  CRUSHING_LEAD: ['gg chưa anh?', 'căng rồi đó~'],
  CHECKMATE_WIN: ['gg ♡', 'hihi gg~', 'hay lắm anh'],
  BOT_INACCURACY_EXCUSE: ['trượt tay ㅠㅠ', 'lag xíu'],
  OPENING_ROAST: ['lạ nhỉ~', '?', 'tự chế à?'],
  OPENING_GL: ['chào anh~ ♡', 'gl hf ☆', 'chơi vui nha'],
};

const MICRO_BANK_EN: Record<TauntTrigger, string[]> = {
  BLUNDER_HANG_QUEEN: ['??', 'ty', 'free queen?', 'oops', 'rip queen', 'wait?', 'misclick?'],
  BLUNDER_HANG_PIECE: ['ty', 'free', 'oops', '?', 'yoink'],
  OPP_SLOW_BLUNDER: ['??', 'all that time?', 'oof', 'wild', 'bruh'],
  BLUNDER_GENERAL: ['?', '??', 'oof', 'bro?', 'hmm'],
  MISTAKE: ['hmm', 'interesting', 'bold'],
  MISSED_MATE: ['phew', 'u had it', 'whew', 'lucky me'],
  FORK_PUNISH: ['fork', 'oof', 'rip', 'pick one'],
  PIN_PUNISH: ['pinned', 'oof'],
  UNDERPROMOTE_FLEX: ['flex', 'no queen needed', 'lol'],
  KING_HUNT: ['run', 'nowhere to hide', 'oof'],
  CRUSHING_LEAD: ['gg?', 'rip', 'tough'],
  CHECKMATE_WIN: ['gg', 'gg wp', 'gg!', 'ggs'],
  BOT_INACCURACY_EXCUSE: ['oops', 'mb', 'mouse slip'],
  OPENING_ROAST: ['?', 'interesting', 'bold'],
  OPENING_GL: ['gl hf', 'gl', 'hf', 'glhf'],
};

const TAUNT_BANK_EN: Record<TauntTrigger, Record<HumiliationLevel, string[]>> = {
  BLUNDER_HANG_QUEEN: {
    subtle: [
      'wait did u just misclick your queen?',
      'lowkey looks like a free queen ngl',
      'yoink, pretty sure that queen was undefended',
    ],
    ruthless: [
      'nah bro aint no way you just hung your queen',
      'free queen?? appreciate the charity tbh',
      'wait was that a botez gambit or a misclick',
    ],
    humiliate: [
      'nah bro aint no way you just dropped the queen like that',
      'bro is actually cooked fr, free queen ty',
      'aura -10000 for that queen hang ngl',
      'chat is this real?? blud really donated the queen',
    ],
  },
  BLUNDER_HANG_PIECE: {
    subtle: [
      'think u left that piece hanging ngl',
      'free piece? dont mind if i do',
    ],
    ruthless: [
      'bro just handing out free pieces like candy',
      'yoink, appreciate the free material',
      'leaving pieces unprotected in broad daylight crazy',
    ],
    humiliate: [
      'blud is playing santa claus handing out pieces for free',
      'skill issue tbh, that piece was wide open',
      'caught in 4k hanging a whole piece rn',
      'ty for the donation lil bro',
    ],
  },
  OPP_SLOW_BLUNDER: {
    subtle: [
      'all that thinking just for that move?',
      'thought u were cooking something scary ngl',
    ],
    ruthless: [
      'bro stared at the board for 10s just to blunder',
      'all that clock burned just to hang material oof',
    ],
    humiliate: [
      'bro really tanked the clock just to play THAT??',
      'thought u were calculating mate in 8 and u played that lmao',
      'ten seconds of deep thought straight into a blunder is wild',
    ],
  },
  BLUNDER_GENERAL: {
    subtle: [
      'that move looks kinda sus ngl',
      'u sure about that one?',
    ],
    ruthless: [
      'nah what was that move bro',
      'one slip and the whole position collapses oof',
    ],
    humiliate: [
      'blud forgot how the pieces move mid-game',
      'delulu move tbh, youre so cooked',
      'who let bro cook with that move',
    ],
  },
  MISTAKE: {
    subtle: [
      'a bit loose there ngl',
      'not sure that holds up',
    ],
    ruthless: [
      'cracks showing already, brace yourself',
      'kinda shaky defense ngl',
    ],
    humiliate: [
      'hands shaking already?? u can feel the pressure',
      'passive defense like that just delays the inevitable',
    ],
  },
  MISSED_MATE: {
    subtle: [
      'phew thought i was done for, u missed it',
      'u had a brutal tactic right there',
    ],
    ruthless: [
      'u had the knockout and walked right past it lol',
      'never let me off the hook like that, my turn now',
    ],
    humiliate: [
      'blud missed the winning shot, time for the reverse sweep',
      'had it on a silver platter and fumbled it crazy',
    ],
  },
  FORK_PUNISH: {
    subtle: [
      'nice fork tbh, pick one to save',
      'two birds one stone',
    ],
    ruthless: [
      'both pieces cooked, which one u keeping lil bro?',
      'lined up like bowling pins ngl',
    ],
    humiliate: [
      'nah that fork is actually diabolical, pick your poison',
      'blud really walked straight into the most obvious fork',
      '2 for 1 special, ts is too easy',
    ],
  },
  PIN_PUNISH: {
    subtle: [
      'that piece is pinned solid now',
    ],
    ruthless: [
      'frozen in place, just gonna pile up on it',
    ],
    humiliate: [
      'bro is glued to the square, cant even move',
      'statue mode activated, im coming to collect that',
    ],
  },
  UNDERPROMOTE_FLEX: {
    subtle: [
      'dont even need a queen for this',
    ],
    ruthless: [
      'queen is overkill tbh, this piece wraps it up',
    ],
    humiliate: [
      'no queen needed, hitting u with the disrespect underpromote',
      'not even giving u the dignity of a queen promotion lil bro',
    ],
  },
  KING_HUNT: {
    subtle: [
      'your king is taking a long walk',
    ],
    ruthless: [
      'nowhere to hide, your king is getting chased down',
    ],
    humiliate: [
      'king going on a world tour across the board rn',
      'keep running lil bro, only a couple squares left',
    ],
  },
  CRUSHING_LEAD: {
    subtle: [
      'looks pretty gg from here tbh',
    ],
    ruthless: [
      'resign button is right there bro, save the elo',
    ],
    humiliate: [
      'gg go next lil bro, youre fighting for your life rn',
      'wrap it up already, ts is over',
      'lowkey felt bad for a sec... anyway free elo',
    ],
  },
  CHECKMATE_WIN: {
    subtle: [
      'checkmate, gg wp',
    ],
    ruthless: [
      'checkmate. gg go next',
    ],
    humiliate: [
      'gg ez, pack it up lil bro',
      'checkmate. thanks for the free elo tbh',
      'cooked to perfection, gg go next',
    ],
  },
  BOT_INACCURACY_EXCUSE: {
    subtle: [
      'oops rushed that one a bit',
    ],
    ruthless: [
      'tiny mouse slip, dont celebrate yet',
    ],
    humiliate: [
      'gave u a tiny bit of hope for fun, dont get excited',
    ],
  },
  OPENING_ROAST: {
    subtle: [
      'interesting opening choice ngl',
    ],
    ruthless: [
      'what opening is that bro, youtube gambit?',
    ],
    humiliate: [
      'blud invented a brand new losing opening on move 4',
      'homemade opening straight from 400 elo tiktok',
    ],
  },
  OPENING_GL: {
    subtle: ['gl hf', 'gl', 'hf'],
    ruthless: ['gl hf', 'gl'],
    humiliate: ['gl hf', 'gl', 'glhf'],
  },
};

const FOLLOWUP_EN: Partial<Record<TauntTrigger, string[]>> = {
  BLUNDER_HANG_QUEEN: ['ty tho', 'fr fr', 'gg soon'],
  OPP_SLOW_BLUNDER: ['wild', 'rip clock'],
  FORK_PUNISH: ['tough choice'],
  CRUSHING_LEAD: ['save ur time'],
  CHECKMATE_WIN: ['rematch?'],
};

const FOLLOWUP_VI: Partial<Record<TauntTrigger, string[]>> = {
  BLUNDER_HANG_QUEEN: ['cảm ơn nhé', 'thơm quá'],
  OPP_SLOW_BLUNDER: ['tốn đồng hồ thật sự', 'hơi tiếc'],
  FORK_PUNISH: ['chọn lẹ đi bạn'],
  CRUSHING_LEAD: ['đầu hàng đi cho khỏe'],
  CHECKMATE_WIN: ['làm ván nữa không?'],
};

const QUICK_TAUNTS_EN: Record<HumiliationLevel, string[]> = {
  subtle: ['interesting position ngl', 'taking your time huh', 'gl hf'],
  ruthless: ['clock is ticking bro', 'u sure u wanna play this out?', 'feels pretty winning ngl'],
  humiliate: ['bro is sweating bullets rn', 'free elo incoming tbh', 'gg go next lil bro', 'any day now bro'],
};

const QUICK_TAUNTS_VI: Record<HumiliationLevel, string[]> = {
  subtle: ['thế cờ thú vị đấy', 'cứ từ từ tính nhé'],
  ruthless: ['đồng hồ chạy nhanh lắm đấy bạn', 'có định gỡ nổi không đây?'],
  humiliate: ['đổ mồ hôi hột chưa bạn hiền?', 'ván này thơm quá, cảm ơn elo nhé', 'còn nước nào hay hơn không?'],
};

const QWERTY_NEIGHBORS: Record<string, string> = {
  a: 'sqwz', b: 'vghn', c: 'xdfv', d: 'serfcx', e: 'wsdr',
  f: 'drtgvc', g: 'ftyhbv', h: 'gyujnb', i: 'ujko', j: 'huikmn',
  k: 'jiolm', l: 'kop', m: 'njk', n: 'bhjm', o: 'iklp',
  p: 'ol', q: 'wa', r: 'edft', s: 'awedxz', t: 'rfgy',
  u: 'yhji', v: 'cfgb', w: 'qase', x: 'zsdc', y: 'tghu', z: 'asx',
};

const FAST_DIGRAPHS = new Set([
  'th', 'he', 'in', 'er', 'an', 're', 'on', 'at', 'en', 'nd',
  'ti', 'es', 'or', 'te', 'of', 'ed', 'is', 'it', 'al', 'ar',
  'ng', 'ch', 'tr', 'nh', 'kh', 'ph', 'gh', 'oo', 'ee', 'll',
]);

/**
 * Generates a realistic human typing animation plan with variable WPM,
 * digraph cadence, word pauses, and ~13% adjacent-key typo + Backspace self-correction.
 */
export function buildHumanTypingPlan(
  text: string,
  wpm = 72,
  rng: () => number = Math.random
): TypingStep[] {
  if (!text) return [];
  const baseMs = clamp(60000 / Math.max(38, wpm * 5.0), 42, 130);
  const steps: TypingStep[] = [];
  let buf = '';
  // Allow at most 1 realistic typo on strings >= 10 chars so it looks natural, not messy
  let typoBudget = text.length >= 10 && rng() < 0.35 ? 1 : 0;

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    const prev = i > 0 ? text[i - 1] : '';
    const lower = ch.toLowerCase();

    // Occasional QWERTY adjacent-key typo followed by pause + Backspace!
    if (
      typoBudget > 0 &&
      i >= 2 &&
      i < text.length - 2 &&
      QWERTY_NEIGHBORS[lower] &&
      rng() < 0.14
    ) {
      typoBudget--;
      const neighbors = QWERTY_NEIGHBORS[lower];
      const wrong = neighbors[Math.floor(rng() * neighbors.length)];
      const wrongChar = ch === ch.toUpperCase() && ch !== lower ? wrong.toUpperCase() : wrong;
      buf += wrongChar;
      steps.push({
        textSoFar: buf,
        delayMs: Math.round(baseMs * (0.85 + rng() * 0.45)),
        isTypo: true,
        isBackspace: false,
      });
      // Real humans notice the slip ~140-260ms later and hit Backspace
      buf = buf.slice(0, -1);
      steps.push({
        textSoFar: buf,
        delayMs: Math.round(145 + rng() * 125),
        isTypo: false,
        isBackspace: true,
      });
    }

    buf += ch;
    const dg = (prev + ch).toLowerCase();
    let mult = 0.72 + rng() * 0.56;
    if (FAST_DIGRAPHS.has(dg)) mult *= 0.74;
    if (ch === ' ') mult *= 1.32;
    else if ('.!?,'.includes(ch)) mult *= 1.55;
    if (rng() < 0.05) mult += 0.9; // micro hesitation

    steps.push({
      textSoFar: buf,
      delayMs: Math.round(clamp(baseMs * mult, 28, 280)),
      isTypo: false,
      isBackspace: false,
    });
  }

  return steps;
}

export function generateQuickTaunt(
  level: HumiliationLevel,
  lang: ChatLanguage = 'en',
  rng: () => number = Math.random
): HumiliationTaunt {
  const chosenLang: 'en' | 'vi' = lang === 'mix' ? (rng() < 0.65 ? 'en' : 'vi') : lang;
  const bank = chosenLang === 'vi' ? QUICK_TAUNTS_VI : QUICK_TAUNTS_EN;
  const pool = bank[level];
  const text = pool[Math.floor(rng() * pool.length)];
  const wpm = Math.round(64 + rng() * 28);
  const typingDelayMs = clamp(Math.round(350 + (text.length / (wpm * 5)) * 60000), 650, 2600);
  return {
    id: `QUICK_${chosenLang}_${Date.now()}_${Math.floor(rng() * 1000)}`,
    trigger: 'CRUSHING_LEAD',
    text,
    typingDelayMs,
    crueltyDelta: 6,
    severity: level === 'humiliate' ? 'brutal' : level === 'ruthless' ? 'bite' : 'smirk',
    lang: chosenLang,
    wpm,
  };
}

function findEnemyKingCoords(chess: Chess, enemy: 'w' | 'b'): [number, number] | null {
  const board = chess.board();
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (cell && cell.type === 'k' && cell.color === enemy) {
        return [c, 7 - r]; // file 0..7, rank 0..7
      }
    }
  }
  return null;
}

/**
 * Evaluates BOTH:
 *  1. Manic Berserker Aggression (active throughout opening & middlegame — Tal-style sacrifices,
 *     flank pawn storms, king-ring swarming, refusing boring queen trades, forcing checks/captures).
 *  2. Ruthless Predator Punishment when opponent blunders or eval is crushing.
 * Never rewards hanging a Queen or throwing away the game (calculated madness).
 */
export function scoreHumiliationMove(params: {
  chess: Chess;
  candidate: EngineCandidate;
  bestCandidate: EngineCandidate;
  intensity: HumiliationLevel;
  oppLastClassification: MoveClassification | null;
  oppHungPieceValue: number;
  tacticalShieldActive?: boolean;
}): PredatorEval {
  const {
    chess,
    candidate,
    bestCandidate,
    intensity,
    oppLastClassification,
    oppHungPieceValue,
    tacticalShieldActive = false,
  } = params;

  const oppBlundered =
    (oppLastClassification &&
      (oppLastClassification.sym === '??' ||
        oppLastClassification.sym === '?' ||
        oppLastClassification.sym === '✖' ||
        oppLastClassification.epLoss >= 0.085)) ||
    oppHungPieceValue >= 300;

  const crushing = bestCandidate.myEval >= 3.2 || (bestCandidate.myMate !== null && bestCandidate.myMate > 0);
  const predatorActive = Boolean(oppBlundered || crushing);

  const mvNum = chess.moveNumber();
  const earlyShieldActive = mvNum <= 20;
  const anyShieldActive = earlyShieldActive || tacticalShieldActive;
  const cpLoss = Math.max(0, bestCandidate.myEval - candidate.myEval);
  const intensityScale = intensity === 'humiliate' ? 1.55 : intensity === 'ruthless' ? 1.2 : 0.78;

  // Hard anti-blunder guardrail + Precision Shield (<= 20 moves OR 5-move !! / 3-move ! shield)
  const rawSacMotif = candidate.motifs.some((m) => m.type === 'SACRIFICE');
  const victimVal = candidate.move.captured ? PIECE_VALUES[candidate.move.captured] : 0;
  const isQueenSac = candidate.move.piece === 'q' && victimVal < 500;
  const sacMaxLoss = bestCandidate.myEval >= 2.5 ? 0.05 : isQueenSac ? 0.08 : anyShieldActive ? 0.10 : 0.18;
  const hasSoundSac =
    rawSacMotif &&
    candidate.leavesHanging &&
    (candidate.myEval >= 0.0 || (candidate.myMate !== null && candidate.myMate > 0)) &&
    (cpLoss <= sacMaxLoss || (candidate.myMate !== null && candidate.myMate > 0));

  const maxAllowedCpLoss = tacticalShieldActive
    ? crushing
      ? 0.18
      : hasSoundSac
        ? 0.10
        : oppBlundered
          ? 0.12
          : 0.15
    : earlyShieldActive
      ? crushing
        ? 0.30
        : hasSoundSac
          ? 0.10
          : oppBlundered
            ? 0.18
            : 0.24
      : crushing
        ? 0.55
        : hasSoundSac
          ? 0.18
          : oppBlundered
            ? 0.24
            : 0.65;

  if (
    (candidate.myMate !== null && candidate.myMate < 0) ||
    (cpLoss > maxAllowedCpLoss && (candidate.myMate === null || candidate.myMate <= 0)) ||
    (candidate.leavesHanging && !hasSoundSac && bestCandidate.myEval > -4.0)
  ) {
    return {
      predatorActive,
      manicActive: false,
      crueltyScore: anyShieldActive ? -3.8 : -2.8,
      chaosScore: anyShieldActive ? -2.6 : -2.0,
      disrespectLabel: null,
      isDisrespectUnderpromotion: false,
    };
  }

  let cruelty = 0;
  let chaos = 0;
  let disrespectLabel: string | null = null;
  let isDisrespectUnderpromotion = false;

  const us = chess.turn();
  const enemy = us === 'w' ? 'b' : 'w';
  const fromFile = candidate.move.from.charCodeAt(0) - 97;
  const fromRank = parseInt(candidate.move.from[1], 10) - 1;
  const toFile = candidate.move.to.charCodeAt(0) - 97;
  const toRank = parseInt(candidate.move.to[1], 10) - 1;
  const advance = us === 'w' ? toRank - fromRank : fromRank - toRank;
  const enemyTerritory = us === 'w' ? toRank >= 4 : toRank <= 3;
  const deepEnemyTerritory = us === 'w' ? toRank >= 5 : toRank <= 2;
  const enemyKing = findEnemyKingCoords(chess, enemy);

  // =========================================================================
  // PART A: MANIC BERSERKER CHAOS ENGINE (Always active in non-losing games!)
  // =========================================================================
  const manicAllowed = !candidate.leavesHanging || hasSoundSac;
  if (manicAllowed && candidate.myEval >= -1.8) {
    // 1. Speculative Tal-Style Sacrifice (only when strictly sound by engine)
    if (hasSoundSac && candidate.myEval >= 0.0) {
      chaos += 0.75 * intensityScale;
      disrespectLabel = 'Thí quân điên cuồng (Tal Style)';
    }

    // 2. Enemy King-Zone Swarm (pieces leaping into the enemy King's 2-square ring)
    if (enemyKing && candidate.move.piece !== 'k' && candidate.move.piece !== 'p') {
      const distBefore = Math.max(Math.abs(fromFile - enemyKing[0]), Math.abs(fromRank - enemyKing[1]));
      const distAfter = Math.max(Math.abs(toFile - enemyKing[0]), Math.abs(toRank - enemyKing[1]));
      if (distAfter <= 2 && distAfter < distBefore) {
        chaos += (candidate.move.piece === 'q' ? 0.92 : 0.78) * intensityScale;
        if (!disrespectLabel && deepEnemyTerritory) {
          disrespectLabel = 'Tập kích sát sườn Vua';
        }
      } else if (distAfter <= 3 && distAfter < distBefore && advance > 0) {
        chaos += 0.36 * intensityScale;
      }
    }

    // 3. Flank Pawn Storm / Gambit Thrust (f/g/h or a/b pawn avalanches tearing open enemy king shelter)
    if (candidate.move.piece === 'p' && advance > 0) {
      const isKingsideFlank = toFile >= 5; // f, g, h
      const isQueensideFlank = toFile <= 2; // a, b, c
      const kingOnKingside = enemyKing ? enemyKing[0] >= 4 : true;
      const kingOnQueenside = enemyKing ? enemyKing[0] <= 3 : false;

      if ((isKingsideFlank && kingOnKingside) || (isQueensideFlank && kingOnQueenside)) {
        chaos += (advance === 2 ? 0.72 : 0.52) * intensityScale;
        if (!disrespectLabel && chess.moveNumber() >= 5 && chess.moveNumber() <= 24 && (toFile === 5 || toFile === 6 || toFile === 7 || toFile === 1)) {
          disrespectLabel = 'Bão Tốt xé cánh Vua';
        }
      } else if (toFile === 5 || toFile === 1) {
        // Classic Vienna f4 / Evans b4 / Benko b5 gambit files
        chaos += 0.34 * intensityScale;
      }
    }

    // 4. Forcing Checks, Sharp Captures & Deep Forward Piece Jumps
    if (candidate.san.includes('#')) {
      chaos += 4.0 * intensityScale;
    } else if (candidate.san.includes('+')) {
      chaos += 0.85 * intensityScale;
    }
    if (candidate.move.captured && candidate.seeGain >= -80) {
      chaos += 0.38 * intensityScale;
    }
    if (candidate.move.piece !== 'k' && advance > 0 && enemyTerritory) {
      chaos += (deepEnemyTerritory ? 0.42 : 0.24) * intensityScale;
    }
    // Penalize timid backward piece retreats when not under attack
    if (advance < 0 && (candidate.move.piece === 'n' || candidate.move.piece === 'b' || candidate.move.piece === 'q') && !candidate.move.captured && !candidate.san.includes('+')) {
      chaos -= 0.36 * intensityScale;
    }

    // 5. Refuse Dull Queen Trades — keep Queens alive for maximum chaos & King hunts!
    if (
      bestCandidate.myEval >= -1.2 &&
      bestCandidate.myEval < 7.8 &&
      candidate.move.piece === 'q' &&
      candidate.move.captured === 'q' &&
      cpLoss <= 0.35
    ) {
      chaos -= 0.85 * intensityScale;
    }
  }

  // =========================================================================
  // PART B: TACTICAL MOTIF & PREDATOR PUNISHMENT (Amplified when opponent slips!)
  // =========================================================================
  for (const motif of candidate.motifs) {
    if (motif.type === 'CHECKMATE') {
      cruelty += 3.8 * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'FORK') {
      cruelty += (predatorActive ? 1.65 : 1.15) * intensityScale;
      disrespectLabel = 'Trừng phạt bắt đôi';
    } else if (motif.type === 'DISCOVERED_CHECK') {
      cruelty += (predatorActive ? 1.85 : 1.35) * intensityScale;
      disrespectLabel = 'Chiếu mở chí mạng';
    } else if (motif.type === 'PIN' || motif.type === 'SKEWER') {
      cruelty += (predatorActive ? 1.25 : 0.8) * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'KING_HUNT') {
      cruelty += (predatorActive ? 1.35 : 0.95) * intensityScale;
      disrespectLabel = 'Săn Vua điên cuồng';
    } else if (motif.type === 'HANGING_CAPTURE' && predatorActive) {
      cruelty += 1.3 * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'SACRIFICE' && hasSoundSac) {
      cruelty += 0.75 * intensityScale;
      disrespectLabel = 'Thí quân hủy diệt';
    }
  }

  // Calculated Disrespect Underpromotion (ONLY in Humiliate mode when completely winning >= +6.0 or forced mate)
  if (
    predatorActive &&
    intensity === 'humiliate' &&
    candidate.move.promotion &&
    candidate.move.promotion !== 'q' &&
    (candidate.myEval >= 6.0 || (candidate.myMate !== null && candidate.myMate > 0))
  ) {
    cruelty += 2.2;
    disrespectLabel = `Phong ${PIECE_NAMES_VI[candidate.move.promotion]} sỉ nhục`;
    isDisrespectUnderpromotion = true;
  }

  // Forcing check pressure when opponent just blundered
  if (oppBlundered && candidate.san.includes('+') && cpLoss <= 0.22) {
    cruelty += 0.65 * intensityScale;
  }

  // Suffocation bonus: reducing opponent's legal moves sharply
  if ((crushing || chaos >= 0.8) && cpLoss <= 0.25) {
    const sim = new Chess(chess.fen());
    try {
      sim.move({ from: candidate.move.from, to: candidate.move.to, promotion: candidate.move.promotion });
      const oppMobility = sim.moves().length;
      if (oppMobility <= 5 && oppMobility > 0) {
        cruelty += 0.72 * intensityScale;
        if (!disrespectLabel) disrespectLabel = 'Siết cổ (Zugzwang)';
      }
    } catch {
      // ignore
    }
  }

  const combinedCruelty = clamp(cruelty + chaos * 0.78, -2.2, 6.0);
  const manicActive = chaos >= 0.75 || hasSoundSac;

  return {
    predatorActive,
    manicActive,
    crueltyScore: combinedCruelty,
    chaosScore: clamp(chaos, -2.0, 5.0),
    disrespectLabel,
    isDisrespectUnderpromotion,
  };
}

export function createHumanChatPacingState(
  intensity: HumiliationLevel = 'humiliate',
  rng: () => number = Math.random
): HumanChatPacingState {
  const r = rng();
  let midgameBudget = 2;
  if (intensity === 'subtle') {
    midgameBudget = r < 0.48 ? 0 : 1;
  } else if (intensity === 'ruthless') {
    midgameBudget = r < 0.55 ? 1 : 2;
  } else {
    midgameBudget = r < 0.24 ? 1 : r < 0.76 ? 2 : 3;
  }
  return {
    midgameSent: 0,
    midgameBudget,
    lastTauntMove: -20,
    lastTauntMs: 0,
    nextMinMoveGap: 5 + Math.floor(rng() * 4), // 5..8 moves
    nextMinSecGap: 26 + rng() * 20, // 26..46s
    didOpeningGl: false,
    didEndgameGg: false,
  };
}

function humanizeChatSurface(text: string, lang: 'en' | 'vi', rng: () => number): string {
  let s = text.trim();
  if (!s) return s;
  if (s.endsWith('.') && !s.endsWith('...') && rng() < 0.72) {
    s = s.slice(0, -1);
  }
  if (lang === 'vi' && s.length > 4 && s[0] === s[0].toUpperCase() && s[0] !== s[0].toLowerCase() && rng() < 0.45) {
    s = s[0].toLowerCase() + s.slice(1);
  }
  return s;
}

/**
 * Generates a realistic, non-repetitive, human-paced Chess.com/Lichess chat message:
 *  - Per-game chattiness budget (0..3 midgame messages + optional opening gl & endgame gg)
 *  - Dual randomized cooldowns: move-gap (5..14 moves) AND wall-clock (26..56s)
 *  - Absolute low-clock silence (< 18s) so it never feels like a bot typing in time trouble
 *  - 3-tier authentic length mix: ~48% micro ("?", "ty", "oof", "ủa?"), ~37% casual 1-liner, ~15% punchline
 */
export function generateHumiliationTaunt(params: {
  intensity: HumiliationLevel;
  oppClassification: MoveClassification | null;
  botCandidate: EngineCandidate;
  capturedEnemyPiece?: PieceSymbol;
  moveNumber: number;
  usedIds: Set<string>;
  lastTauntMoveNumber: number;
  lang?: ChatLanguage;
  oppThinkSec?: number;
  secsLeft?: number;
  nowMs?: number;
  pacingState?: HumanChatPacingState;
  rng?: () => number;
}): HumiliationTaunt | null {
  const {
    intensity,
    oppClassification,
    botCandidate,
    capturedEnemyPiece,
    moveNumber,
    usedIds,
    lastTauntMoveNumber,
    lang = 'vi',
    oppThinkSec,
    secsLeft = 180,
    nowMs = Date.now(),
    pacingState,
    rng = Math.random,
  } = params;

  const chosenLang: 'en' | 'vi' = lang === 'mix' ? (rng() < 0.68 ? 'en' : 'vi') : lang;

  // Determine highest-priority board trigger
  let trigger: TauntTrigger | null = null;
  let crueltyDelta = 0;
  let severity: 'smirk' | 'bite' | 'brutal' = 'smirk';

  const hasMotif = (t: string) => botCandidate.motifs.some((m) => m.type === t);

  if (hasMotif('CHECKMATE') && botCandidate.myMate === 1) {
    trigger = 'CHECKMATE_WIN';
    crueltyDelta = 28;
    severity = 'brutal';
  } else if (hasMotif('UNDERPROMOTION')) {
    trigger = 'UNDERPROMOTE_FLEX';
    crueltyDelta = 25;
    severity = 'brutal';
  } else if (capturedEnemyPiece === 'q' && botCandidate.seeGain >= 500) {
    trigger = 'BLUNDER_HANG_QUEEN';
    crueltyDelta = 24;
    severity = 'brutal';
  } else if (oppClassification?.sym === '✖') {
    trigger = 'MISSED_MATE';
    crueltyDelta = 18;
    severity = 'brutal';
  } else if (hasMotif('FORK')) {
    trigger = 'FORK_PUNISH';
    crueltyDelta = 18;
    severity = 'bite';
  } else if (hasMotif('PIN') && (oppClassification?.epLoss ?? 0) >= 0.06) {
    trigger = 'PIN_PUNISH';
    crueltyDelta = 14;
    severity = 'bite';
  } else if (oppClassification?.sym === '??' && oppThinkSec !== undefined && oppThinkSec >= 7.5) {
    trigger = 'OPP_SLOW_BLUNDER';
    crueltyDelta = 22;
    severity = 'brutal';
  } else if (capturedEnemyPiece && PIECE_VALUES[capturedEnemyPiece] >= 300 && botCandidate.seeGain >= 250) {
    trigger = 'BLUNDER_HANG_PIECE';
    crueltyDelta = 16;
    severity = 'brutal';
  } else if (oppClassification?.sym === '??') {
    trigger = 'BLUNDER_GENERAL';
    crueltyDelta = 18;
    severity = 'brutal';
  } else if (hasMotif('KING_HUNT') && botCandidate.myEval >= 3.0) {
    trigger = 'KING_HUNT';
    crueltyDelta = 14;
    severity = 'bite';
  } else if (oppClassification?.sym === '?' && (intensity !== 'subtle' || rng() < 0.45)) {
    trigger = 'MISTAKE';
    crueltyDelta = 10;
    severity = 'bite';
  } else if (botCandidate.myEval >= 5.5 && moveNumber - lastTauntMoveNumber >= 6) {
    trigger = 'CRUSHING_LEAD';
    crueltyDelta = 12;
    severity = 'bite';
  } else if (moveNumber <= 6 && oppClassification && oppClassification.epLoss >= 0.06 && rng() < 0.38) {
    trigger = 'OPENING_ROAST';
    crueltyDelta = 8;
    severity = 'smirk';
  }

  // Rare human opening greeting ("gl hf" ~12% on moves 1-2 when clock is full; doesn't burn midgame budget)
  if (!trigger && pacingState && moveNumber <= 2 && !pacingState.didOpeningGl && secsLeft >= 60) {
    pacingState.didOpeningGl = true;
    if (rng() < 0.12) {
      const glPool = chosenLang === 'en' ? MICRO_BANK_EN.OPENING_GL : MICRO_BANK_VI.OPENING_GL;
      const glText = glPool[Math.floor(rng() * glPool.length)];
      pacingState.lastTauntMs = nowMs;
      const wpmGl = Math.round(68 + rng() * 24);
      return {
        id: `OPENING_GL_${chosenLang}_${moveNumber}`,
        trigger: 'OPENING_GL',
        text: glText,
        typingDelayMs: clamp(Math.round(520 + glText.length * 45), 620, 1450),
        crueltyDelta: 0,
        severity: 'smirk',
        lang: chosenLang,
        wpm: wpmGl,
      };
    }
    return null;
  }

  if (!trigger) return null;

  const isCheckmate = trigger === 'CHECKMATE_WIN';
  const isPeakShock =
    trigger === 'BLUNDER_HANG_QUEEN' ||
    trigger === 'UNDERPROMOTE_FLEX' ||
    trigger === 'MISSED_MATE';

  // 1. Absolute low-clock silence (< 18s) — real players don't type mid-game during time scrambles!
  if (!isCheckmate && secsLeft < 18) {
    return null;
  }

  // 2. Per-game chat budget & dual cooldowns (Move-Gap + Wall-Clock)
  if (isCheckmate) {
    if (pacingState?.didEndgameGg) return null;
    if (pacingState) {
      const ggChance = intensity === 'humiliate' ? 0.65 : intensity === 'ruthless' ? 0.55 : 0.45;
      if (rng() > ggChance) return null;
    }
  } else {
    const prevMove = pacingState ? pacingState.lastTauntMove : lastTauntMoveNumber;
    if (pacingState) {
      const maxCap = intensity === 'humiliate' ? 3 : intensity === 'ruthless' ? 2 : 1;
      const effBudget = Math.min(pacingState.midgameBudget, maxCap);
      if (pacingState.midgameSent >= effBudget) {
        return null;
      }

      const mvGapReq = isPeakShock ? 3 : pacingState.nextMinMoveGap;
      if (moveNumber - prevMove < mvGapReq) {
        return null;
      }

      const secGapReq = isPeakShock ? 16 : pacingState.nextMinSecGap;
      if (pacingState.lastTauntMs > 0 && (nowMs - pacingState.lastTauntMs) / 1000 < secGapReq) {
        return null;
      }

      let speakChance = 0.22;
      if (isPeakShock) {
        speakChance = intensity === 'humiliate' ? 0.68 : intensity === 'ruthless' ? 0.44 : 0.24;
      } else if (
        trigger === 'OPP_SLOW_BLUNDER' ||
        trigger === 'FORK_PUNISH' ||
        trigger === 'BLUNDER_HANG_PIECE'
      ) {
        speakChance = intensity === 'humiliate' ? 0.42 : intensity === 'ruthless' ? 0.26 : 0.14;
      } else {
        speakChance = intensity === 'humiliate' ? 0.22 : intensity === 'ruthless' ? 0.13 : 0.06;
      }
      if (rng() > speakChance) return null;
    } else {
      // Standalone call without session pacingState (still enforces sensible move gap & non-spam probability)
      const minGap = isPeakShock ? 3 : intensity === 'humiliate' ? 5 : intensity === 'ruthless' ? 7 : 9;
      if (moveNumber - prevMove < minGap) {
        return null;
      }
      const speakChance = isPeakShock
        ? intensity === 'humiliate'
          ? 0.78
          : 0.52
        : intensity === 'humiliate'
          ? 0.48
          : intensity === 'ruthless'
            ? 0.3
            : 0.18;
      if (rng() > speakChance) return null;
    }
  }

  // 3. 3-tier authentic Chess.com/Lichess length distribution (~48% micro, ~37% casual, ~15% punchline)
  const tierRoll = rng();
  let tier: 'micro' | 'casual' | 'punch' = 'casual';
  if (intensity === 'subtle') {
    tier = tierRoll < 0.65 ? 'micro' : 'casual';
  } else if (intensity === 'ruthless') {
    tier = tierRoll < 0.5 ? 'micro' : tierRoll < 0.88 ? 'casual' : 'punch';
  } else {
    const pMicro = isPeakShock || trigger === 'OPP_SLOW_BLUNDER' ? 0.42 : 0.5;
    const pPunch = isPeakShock || trigger === 'OPP_SLOW_BLUNDER' ? 0.26 : 0.14;
    tier = tierRoll < pMicro ? 'micro' : tierRoll < 1 - pPunch ? 'casual' : 'punch';
  }

  const microPool = (chosenLang === 'en' ? MICRO_BANK_EN : MICRO_BANK_VI)[trigger];
  const fullBank = chosenLang === 'en' ? TAUNT_BANK_EN : TAUNT_BANK_VI;
  const rawPool =
    tier === 'micro'
      ? microPool
      : tier === 'casual'
        ? fullBank[trigger].subtle.concat(fullBank[trigger].ruthless.slice(0, 1))
        : fullBank[trigger][intensity];

  const unused = rawPool
    .map((text, idx) => ({ id: `${trigger}_${chosenLang}_${tier}_${idx}`, text }))
    .filter((item) => !usedIds.has(item.id));

  const candidates =
    unused.length > 0
      ? unused
      : rawPool.map((text, idx) => ({ id: `${trigger}_${chosenLang}_${tier}_${idx}`, text }));

  const picked = candidates[Math.floor(rng() * candidates.length)];
  const finalText = humanizeChatSurface(picked.text, chosenLang, rng);

  // Human typing latency: reading/smirking beat (700-1450ms) + variable WPM (60..92 WPM)
  const wpm = Math.round(62 + rng() * 30);
  const reactionMs = 700 + Math.round(rng() * 750);
  const typingMs = Math.round((finalText.length / (wpm * 5)) * 60000);
  const typingDelayMs = clamp(reactionMs + typingMs, 780, 3800);

  // Rare 2-part chat burst (14% only on peak non-micro moments)
  let followupText: string | undefined;
  let followupDelayMs: number | undefined;
  const fuMap = chosenLang === 'en' ? FOLLOWUP_EN : FOLLOWUP_VI;
  const fuPool = fuMap[trigger];
  if (tier !== 'micro' && fuPool && fuPool.length > 0 && intensity === 'humiliate' && rng() < 0.14) {
    followupText = fuPool[Math.floor(rng() * fuPool.length)];
    followupDelayMs = Math.round(900 + rng() * 750);
  }

  if (pacingState) {
    if (isCheckmate) {
      pacingState.didEndgameGg = true;
    } else {
      pacingState.midgameSent += 1;
      pacingState.lastTauntMove = moveNumber;
      pacingState.lastTauntMs = nowMs;
      if (intensity === 'humiliate') {
        pacingState.nextMinMoveGap = 5 + Math.floor(rng() * 4);
        pacingState.nextMinSecGap = 26 + rng() * 22;
      } else if (intensity === 'ruthless') {
        pacingState.nextMinMoveGap = 7 + Math.floor(rng() * 5);
        pacingState.nextMinSecGap = 34 + rng() * 22;
      } else {
        pacingState.nextMinMoveGap = 9 + Math.floor(rng() * 6);
        pacingState.nextMinSecGap = 42 + rng() * 26;
      }
    }
  }

  return {
    id: picked.id,
    trigger,
    text: finalText,
    typingDelayMs,
    crueltyDelta,
    severity: tier === 'micro' ? 'smirk' : severity,
    lang: chosenLang,
    wpm,
    followupText,
    followupDelayMs,
  };
}
