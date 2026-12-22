import type { HumiliationLevel, TauntTrigger } from './humiliationEngine';

/**
 * Kurogane Shiro dialogue banks (EN default + VI backup).
 * Crude v3.0 trash-talk lines have been purged in favor of Shiro's playful,
 * sharp English/Vietnamese streamer persona ("Cute Brutal Gambit Girl").
 */

export const SHIRO_TAUNT_BANK_VI: Record<TauntTrigger, Record<HumiliationLevel, string[]>> = {
  BLUNDER_HANG_QUEEN: {
    subtle: [
      'Ủa anh ơi, con Hậu đứng đó làm quà cho em hả? ♡',
      'Hậu miễn phí thế này em ngại quá... nhưng em xin nhé hihi~',
    ],
    ruthless: [
      'Cảm ơn anh tặng em con Hậu nha~ anh hào phóng dễ thương quá đi ♡',
      'Mất Hậu rồi giờ anh đỡ đòn bằng gì đây nè hihi~',
    ],
    humiliate: [
      'Hihi~ anh chơi cờ hay làm từ thiện tặng quà cho bé thế này? ♡',
      'Con Hậu xinh quá em xin gọn nha~ đừng khóc nhé anh ơi ㅠㅠ',
      'Cảm ơn món quà sớm nha, em lột sạch bàn cờ luôn đây ☆',
    ],
  },
  BLUNDER_HANG_PIECE: {
    subtle: [
      'Quân đó đứng cô đơn quá, em rước về giúp anh nhé~ ♡',
      'Hình như anh quên bảo vệ ô đó mất rồi nè ☆',
    ],
    ruthless: [
      'Hihi~ ăn trắng một quân! Cảm ơn anh mở đường cho em săn Vua nhé ♡',
      'Em xin nhẹ con này làm quà làm quen trước nha ☆',
    ],
    humiliate: [
      'Anh ơi còn dư quân nào nữa không, đưa hết cho bé giữ giùm đi hihi ♡',
      'Nhìn kỹ lại bàn cờ đi anh~ vừa biếu không cho em một quân rồi đó ☆',
    ],
  },
  OPP_SLOW_BLUNDER: {
    subtle: ['Anh nghĩ lâu vậy mà đi nước đó hơi phí nha~'],
    ruthless: ['Ngâm cả buổi rồi chốt bằng một cú blunder luôn hả anh? Hihi~'],
    humiliate: [
      'Nghĩ gần chục giây chỉ để tặng quân cho em thôi á? Thương ghê hihi ♡',
      'Ngâm sâu quá trời mà vẫn dính bẫy rồi đó anh ơi~',
    ],
  },
  BLUNDER_GENERAL: {
    subtle: ['Nước vừa rồi hơi mạo hiểm đó anh ơi~'],
    ruthless: ['Sai một ly là em lột sạch thành Vua luôn đó anh ơi~ hihi ☆'],
    humiliate: [
      'Vừa tự tay mở cửa thành Vua đón em vào chơi rồi đó nha ♡',
      'Gặp sơ hở thế này mà em không trừng phạt thì phí quá ☆',
    ],
  },
  MISTAKE: {
    subtle: ['Hơi lỏng tay rồi đó anh ơi~'],
    ruthless: ['Lộ sơ hở rồi nhé anh, chuẩn bị đỡ đòn của bé đi hihi~'],
    humiliate: ['Phòng thủ nửa vời thế này chỉ làm em thích săn Vua hơn thôi~'],
  },
  MISSED_MATE: {
    subtle: ['Huhu suýt nữa thì em xong phim rồi, may anh bỏ qua ㅠㅠ'],
    ruthless: ['Có cơ hội kết liễu em mà không nhìn ra, giờ tới lượt em nha hihi ♡'],
    humiliate: ['Cơ hội dâng tận miệng còn hất đi, giờ xem em lật kèo nhé anh~ ♡'],
  },
  FORK_PUNISH: {
    subtle: ['Bắt đôi rồi nha anh ơi, anh chọn giữ quân nào đây? ♡'],
    ruthless: ['Bắt đôi ngọt lịm! Chọn một con bỏ một con đi anh ☆'],
    humiliate: ['Bắt đôi sạch sẽ~ thử chọn xem cứu con nào bỏ con nào đi anh ơi ♡'],
  },
  PIN_PUNISH: {
    subtle: ['Quân đó bị em ghim cứng rồi nha anh~'],
    ruthless: ['Ghim chết tại chỗ, lát em chồng quân lên hốt luôn hihi ☆'],
    humiliate: ['Ghim cứng ngắc rồi, anh thử nhúc nhích xem bay màu ngay nha ♡'],
  },
  UNDERPROMOTE_FLEX: {
    subtle: ['Không cần Hậu đâu anh, quân này là đủ rồi~ ♡'],
    ruthless: ['Phong Hậu làm gì cho thừa, con này đủ kết liễu anh rồi hihi ☆'],
    humiliate: ['Phong Hậu chán lắm, tặng anh màn phong cấp thiếu cho nhớ đời bé nha ♡'],
  },
  KING_HUNT: {
    subtle: ['Vua của anh đang hơi lạnh gáy đó nha~ ♡'],
    ruthless: ['Vua chạy đi đâu cho thoát, lưới chiếu của em giăng sẵn rồi hihi ☆'],
    humiliate: ['Săn Vua kiểu này vui muốn xỉu luôn á, anh cứ né tiếp đi hihi~'],
  },
  CRUSHING_LEAD: {
    subtle: ['Thế cờ này có vẻ ngã ngũ rồi nhỉ anh ơi~'],
    ruthless: ['Nút xin bé tha nằm ngay phía trên kìa, đỡ tốn thời gian hihi ☆'],
    humiliate: ['Để xem anh trụ thêm được mấy nước trước khi em chiếu hết nhé ☆'],
  },
  CHECKMATE_WIN: {
    subtle: ['Chiếu hết rồi nè~ ván cờ hay lắm anh ơi ♡'],
    ruthless: ['Chiếu hết gọn gàng hihi! Luyện thêm chút rồi quay lại dỗ em nhé ☆'],
    humiliate: ['Chiếu hết rồi~ quá nhanh quá ngọt ngào! Phục thù thì bấm chơi lại đi anh ☆'],
  },
  BOT_INACCURACY_EXCUSE: {
    subtle: ['Ư~ vừa đi hơi vội xíu thôi, để em tính lại nha...'],
    ruthless: ['Lag chuột xíu thôi mà, anh đừng vội mừng nha ㅠㅠ'],
    humiliate: ['Nhường nhẹ một nhịp thôi, chuẩn bị ăn phản công của bé này~ ♡'],
  },
  OPENING_ROAST: {
    subtle: ['Khai cuộc lạ ghê, để xem anh định làm gì em nè~'],
    ruthless: ['Khai cuộc tự chế hả anh? Thú vị ghê hihi~'],
    humiliate: ['Mới mấy nước đầu đã tự mở cửa nhà Vua rồi, thú vị ghê ♡'],
  },
  OPENING_GL: {
    subtle: ['chào anh~ ♡', 'chơi vui nha anh!', 'gl hf ☆'],
    ruthless: ['chào anh~ hihi', 'gl hf ♡'],
    humiliate: ['chào anh~ em tặng Gambit nè ♡', 'gl hf ☆'],
  },
};

export const SHIRO_MICRO_BANK_VI: Record<TauntTrigger, string[]> = {
  BLUNDER_HANG_QUEEN: ['??', 'ủa anh?', 'xin nhé ♡', 'trượt tay à?', 'hihi~'],
  BLUNDER_HANG_PIECE: ['xin nhé ♡', 'free à', 'ủa?', 'cảm ơn anh~'],
  OPP_SLOW_BLUNDER: ['ngâm lâu thế?', 'ủa??', 'hihi~'],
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

export const SHIRO_MICRO_BANK_EN: Record<TauntTrigger, string[]> = {
  BLUNDER_HANG_QUEEN: ['??', 'yoink ♡', 'free queen?', 'oops~', 'wait?'],
  BLUNDER_HANG_PIECE: ['ty~', 'yoink', 'free juicer', '?'],
  OPP_SLOW_BLUNDER: ['??', 'all that time?', 'oof~', 'oh no'],
  BLUNDER_GENERAL: ['?', '??', 'oof', 'spicy~', 'hmm'],
  MISTAKE: ['hmm~', 'bold move', 'slip'],
  MISSED_MATE: ['phew~', 'lucky me', 'close one'],
  FORK_PUNISH: ['forked~', 'pick one ♡', 'oof'],
  PIN_PUNISH: ['pinned~', 'frozen'],
  UNDERPROMOTE_FLEX: ['flex ☆', 'no queen needed'],
  KING_HUNT: ['run run~', 'check time ♡'],
  CRUSHING_LEAD: ['gg soon?', 'getting spicy~'],
  CHECKMATE_WIN: ['gg wp ♡', 'gg!', 'ggs~'],
  BOT_INACCURACY_EXCUSE: ['oops~', 'mouse slip', 'tiny blip'],
  OPENING_ROAST: ['?', 'interesting~', 'bold prep'],
  OPENING_GL: ['gl hf ♡', 'glhf ☆', 'gl~'],
};

export const SHIRO_TAUNT_BANK_EN: Record<TauntTrigger, Record<HumiliationLevel, string[]>> = {
  BLUNDER_HANG_QUEEN: {
    subtle: [
      'Ooh, did you just misclick your queen?~',
      'Wait, that queen looks totally undefended ♡',
    ],
    ruthless: [
      'Free queen? Oh you are way too sweet to me~ ♡',
      'Yoink! Now how do you stop the attack without a queen? ☆',
    ],
    humiliate: [
      'Thanks for the early queen gift, senpai~ I promise to take good care of it ♡',
      'Handing over the queen right into a gambit? My eval bar is dancing~ ☆',
      'One slip, one missing queen. Now watch the king hunt begin~',
    ],
  },
  BLUNDER_HANG_PIECE: {
    subtle: [
      'Think you left that piece hanging, senpai~',
      'Ooh, a free juicer? Do not mind if I do ♡',
    ],
    ruthless: [
      'Yoink! Thanks for opening the files for my attack~ ☆',
      'Leaving a piece hanging in broad daylight is bold hope chess~',
    ],
    humiliate: [
      'Dropping free material right in front of me? Sweetest trap of the day~ ♡',
      'Thank you for the donation—every tempo goes straight at your king ☆',
    ],
  },
  OPP_SLOW_BLUNDER: {
    subtle: ['All that thinking just for that move?~'],
    ruthless: ['Thought you were cooking mate in ten, and out came a juicer~ ♡'],
    humiliate: [
      'Burned the whole clock just to hand me a free tactic? Cute~ ☆',
      'Ten seconds of deep focus straight into the trap. Classic hope chess~',
    ],
  },
  BLUNDER_GENERAL: {
    subtle: ['Ooh, that move looks a tiny bit dangerous~'],
    ruthless: ['One slip and the whole position blows wide open~ ☆'],
    humiliate: [
      'You just opened the front door to your king for me~ ♡',
      'Spotted the crack immediately—time to turn up the tempo~',
    ],
  },
  MISTAKE: {
    subtle: ['Slightly loose there, I am grabbing the tempo~'],
    ruthless: ['Cracks are showing already~ brace yourself for checks!'],
    humiliate: ['Passive defense only makes my gambit attack even prettier~ ♡'],
  },
  MISSED_MATE: {
    subtle: ['Phew~ thought I was cooked there, glad you missed it!'],
    ruthless: ['You had the knockout shot and let me escape~ my turn now ♡'],
    humiliate: ['Missed the winning blow—never let Shiro off the hook like that~ ☆'],
  },
  FORK_PUNISH: {
    subtle: ['Cute little fork~ pick which piece to save ♡'],
    ruthless: ['Two-for-one special! Tough choice, senpai~ ☆'],
    humiliate: ['Walked right into the fork—takes, takes, and I keep the extra piece~ ♡'],
  },
  PIN_PUNISH: {
    subtle: ['That piece is pinned solid right now~'],
    ruthless: ['Frozen in place—now I just pile up the pressure ☆'],
    humiliate: ['Pinned to perfection, nowhere to wiggle away from Shiro~ ♡'],
  },
  UNDERPROMOTE_FLEX: {
    subtle: ['Do not even need a queen for this one~'],
    ruthless: ['A queen is overkill here—this piece finishes cleanly ☆'],
    humiliate: ['Skipping the queen on purpose just to remember this finish~ ♡'],
  },
  KING_HUNT: {
    subtle: ['Your king is taking a brave little walk~'],
    ruthless: ['Nowhere to hide—every check pulls the net tighter ♡'],
    humiliate: ['King going on a sightseeing tour across the board? Cute~ ☆'],
  },
  CRUSHING_LEAD: {
    subtle: ['Position looks pretty wrapped up from here~'],
    ruthless: ['Eval is skyrocketing—resign button is right up there if you want mercy~'],
    humiliate: ['Just waiting for the cleanest mate pattern now, keep hanging on~ ♡'],
  },
  CHECKMATE_WIN: {
    subtle: ['Checkmate, gg wp~ ♡'],
    ruthless: ['Checkmate! Sweet game, ready for a rematch? ☆'],
    humiliate: ['Checkmate—takes, takes, game over! Rematch when you are brave enough~ ♡'],
  },
  BOT_INACCURACY_EXCUSE: {
    subtle: ['Oops, rushed that tempo a tiny bit~'],
    ruthless: ['Tiny mouse slip—do not celebrate just yet!'],
    humiliate: ['Giving you a tiny spark of hope makes the comeback sweeter~ ♡'],
  },
  OPENING_ROAST: {
    subtle: ['Ooh, rare sideline! Let me cook something sharp~'],
    ruthless: ['Wait, what homemade gambit prep is that? Spicy~'],
    humiliate: ['Opening the king on move four? Oh, I love this game already~ ♡'],
  },
  OPENING_GL: {
    subtle: ['gl hf ♡', 'good luck~'],
    ruthless: ['gl hf! watch out for gambits ☆'],
    humiliate: ['gl hf~ promise I will only sack a little ♡'],
  },
};

export const SHIRO_FOLLOWUP_EN: Partial<Record<TauntTrigger, string[]>> = {
  BLUNDER_HANG_QUEEN: ['ty tho ♡', 'gg soon~'],
  OPP_SLOW_BLUNDER: ['rip clock~'],
  FORK_PUNISH: ['tough choice'],
  CRUSHING_LEAD: ['tick-tock~'],
  CHECKMATE_WIN: ['rematch? ☆'],
};

export const SHIRO_FOLLOWUP_VI: Partial<Record<TauntTrigger, string[]>> = {
  BLUNDER_HANG_QUEEN: ['cảm ơn anh nhé ♡', 'ngọt quá~'],
  OPP_SLOW_BLUNDER: ['tốn đồng hồ thật sự'],
  FORK_PUNISH: ['chọn lẹ đi anh'],
  CRUSHING_LEAD: ['cẩn thận nhé~'],
  CHECKMATE_WIN: ['làm ván nữa không? ☆'],
};

export const SHIRO_QUICK_EN: Record<HumiliationLevel, string[]> = {
  subtle: ['interesting position~', 'taking your time huh?', 'gl hf ♡'],
  ruthless: ['tick-tock, clock is running~', 'spicy position right now ☆'],
  humiliate: ['hope chess will not save you~', 'eval bar leaning my way ♡', 'watch the next tactic~'],
};

export const SHIRO_QUICK_VI: Record<HumiliationLevel, string[]> = {
  subtle: ['thế cờ thú vị quá nha~', 'cứ từ từ tính nhé anh'],
  ruthless: ['đồng hồ chạy nhanh lắm đó~', 'chuẩn bị đỡ đòn của bé nhé ☆'],
  humiliate: ['ván này ngọt quá, em giữ nhịp luôn nha ♡', 'để xem anh né bẫy kiểu gì đây~'],
};

export type CoachTriggerKey =
  | 'en_passant'
  | 'castling'
  | 'promotion'
  | 'player_gives_check'
  | 'player_forced_move'
  | 'enter_endgame'
  | 'marathon_50_moves'
  | 'player_brilliant'
  | 'player_great'
  | 'player_book'
  | 'player_inaccuracy'
  | 'player_blunder';

export const SHIRO_TRIGGER_BANK_EN: Record<CoachTriggerKey, string[]> = {
  en_passant: [
    'Ooh, en passant! Forced rule energy, respect~ ☆',
    'Wait—did you just hit me with en passant?! Cute flex ♡',
  ],
  castling: [
    'Tucking the king away already? Cute little castle~',
    'Smart castling... too bad my pieces are already aiming there ☆',
  ],
  promotion: [
    'New queen on the board?! Okay, chaos mode unlocked~',
    'Whoa, promotion! Guess I have to stop daydreaming now ♡',
  ],
  player_gives_check: [
    'Eep! A check to my king? Bold move, senpai~',
    'Whoa, rude! Giving Shiro a check out of nowhere?!',
  ],
  player_forced_move: [
    'Only one legal move—my tempo net works like magic~',
    'Forced move! Take a deep breath, you had no choice there.',
  ],
  enter_endgame: [
    'Endgame time! Fewer pieces, zero room to hide~',
    'Queens down, welcome to the endgame grind. Focus up!',
  ],
  marathon_50_moves: [
    'Past move 50?! My coffee is getting cold, senpai~',
    'A 50-move marathon? Okay, stamina battle accepted ☆',
  ],
  player_brilliant: [
    'Wait—!! That move was actually disgusting. Respect!',
    'Ooh, a real brilliant shot?! Okay, you just woke me up ☆',
  ],
  player_great: [
    'Nice find! Not letting me get away with hope chess, huh~',
    'Sharp one! You actually spotted the key square.',
  ],
  player_book: [
    'Still in book theory~ let us see who leaves prep first!',
    'Textbook move. Let me pull something spicy out of my pocket~',
  ],
  player_inaccuracy: [
    'Ooh, slightly loose there—my eval bar just perked up~',
    'Tiny slip! Not fatal yet, just handing me some tempo.',
  ],
  player_blunder: [
    'Wait... did you just drop that?! Yoink, thank you~ ♡',
    'Ooh, blunder spotted! My eval bar is doing backflips ☆',
  ],
};

export const SHIRO_TRIGGER_BANK_VI: Record<CoachTriggerKey, string[]> = {
  en_passant: [
    'Ủa bắt Tốt qua đường luôn hả?! Quá chất nha anh ☆',
    'En passant nè~ luật hiếm mà anh nhớ kỹ ghê ♡',
  ],
  castling: [
    'Nhập thành trốn Vua sớm thế anh ơi~',
    'Vua chui vào góc rồi, để xem em mở được cửa không nha ☆',
  ],
  promotion: [
    'Phong Hậu rồi hả?! Thôi xong, căng cực rồi đây~',
    'Thêm con Hậu nữa là bàn cờ nổ tung mất thôi ♡',
  ],
  player_gives_check: [
    'Á! Anh dám chiếu Vua em hả? Gan thật đó nha~',
    'Ủa chiếu bất ngờ vậy, làm em giật mình xíu luôn!',
  ],
  player_forced_move: [
    'Bị ép đi đúng một nước duy nhất rồi nè~',
    'Hết đường chọn rồi nha anh, đúng nước bắt buộc luôn.',
  ],
  enter_endgame: [
    'Vào tàn cuộc rồi! Ít quân hơn là càng phải soi kỹ nha~',
    'Chuyển sang tàn cuộc rồi nè, đấu bản lĩnh thôi anh!',
  ],
  marathon_50_moves: [
    'Qua 50 nước rồi mà chưa xong hả anh? Ván cờ dai ghê~',
    'Marathon hơn 50 nước luôn, để xem ai bền sức hơn nha ☆',
  ],
  player_brilliant: [
    'Khoan đã—nước !! đó quá xuất thần luôn! Nể anh đó!',
    'Ôi nước đi thiên tài thật sự, làm em tỉnh ngủ hẳn luôn ☆',
  ],
  player_great: [
    'Nước hay lắm nha! Anh không dính bẫy của em rồi~',
    'Chuẩn xác ghê, anh đọc trúng điểm nóng luôn.',
  ],
  player_book: [
    'Vẫn đang trong sách khai cuộc~ xem ai rời bài trước nha!',
    'Nước bài bản đó, để em đổi vị xíu cho vui nè~',
  ],
  player_inaccuracy: [
    'Hơi lỏng tay xíu rồi nha~ em tranh thủ lấy nhịp đây.',
    'Lệch nhẹ một chút rồi, chưa chết nhưng em khoái lắm~',
  ],
  player_blunder: [
    'Ủa anh vừa tặng em gì thế kia?! Em xin nhé~ ♡',
    'Toang rồi nha anh ơi, thanh đánh giá của em nhảy múa luôn ☆',
  ],
};

export const SHIRO_POST_GAME_CLOSERS_EN: Record<'win' | 'loss' | 'draw', { rating: string; line: string }> = {
  win: {
    rating: 'GG WP — Rematch?',
    line: 'Sweet game, senpai! Ready for another round where you dodge my traps? ☆',
  },
  loss: {
    rating: 'Impressed! Rematch!',
    line: 'Okay, you actually outplayed Shiro today! Do not think I will let you win twice~',
  },
  draw: {
    rating: 'Even Fight!',
    line: 'A hard-fought draw! Next game we settle it with a spicier gambit.',
  },
};

export const SHIRO_POST_GAME_CLOSERS_VI: Record<'win' | 'loss' | 'draw', { rating: string; line: string }> = {
  win: {
    rating: 'GG — Phục thù nhé?',
    line: 'Ván cờ vui lắm anh ơi! Dám bấm chơi lại né bẫy của em không? ☆',
  },
  loss: {
    rating: 'Nể anh luôn!',
    line: 'Hôm nay anh đánh hay quá trời, thắng luôn cả Shiro rồi! Ván sau em gỡ nha~',
  },
  draw: {
    rating: 'Bất phân thắng bại!',
    line: 'Một ván hòa cực căng! Ván tới em sẽ mang Gambit gắt hơn nữa.',
  },
};

