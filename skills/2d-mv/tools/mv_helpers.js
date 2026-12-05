// mv_helpers.js: Optional MV helpers for Chinese hand-drawn music videos on ClaudeAnimationBase.
// Load after src/timeline.js and (optionally) src/mv_lyrics.js in studio.html.

const MV_CN_HAND_FONT = '"Hannotate SC", "Wawati SC", "HanziPen SC", "PingFang SC", sans-serif';
const MV_CN_SUB_FONT  = '"PingFang SC", "Hiragino Sans GB", "Heiti SC", sans-serif';

// Clean bottom MV lyric caption (call in screen space after camEnd() and flushLetters() if desired,
// or call directly before frame end — uses letter() with screen:true so it sits neatly under paper grain).
function mvCaption(t, lyrics = (typeof MV_LYRICS !== 'undefined' ? MV_LYRICS : []), opts = {}) {
  if (!lyrics || !lyrics.length) return;
  const hit = lyrics.find(l => t >= l.start && t < l.end);
  if (!hit || !hit.text) return;
  const age = t - hit.start;
  const rem = hit.end - t;
  const fade = Math.min(1, age / 0.12, rem / 0.12);
  const size = opts.size ?? 44;
  const y = opts.y ?? (H - 72);
  letter(hit.text, W / 2, y, size, opts.color || '#FFFDF7', {
    screen: true,
    alpha: clamp(fade, 0, 1),
    stroke: opts.stroke || '#1A1614',
    ink: false,
    font: `600 ${size}px ${opts.fontFamily || MV_CN_SUB_FONT}`,
  });
}

// Hand-drawn Chinese comic popup text (e.g. punchy chorus keyword or comic callout), synced to age since cue start.
function mvPopText(txt, x, y, size, color, age, opts = {}) {
  const life = opts.life ?? 1.4;
  if (age < 0 || age > life) return;
  const rot = (opts.rot ?? -0.06) + Math.sin(age * 18) * 0.025 * (1 - age / life);
  const fadeOut = 1 - seg(age, life - 0.2, life);
  letter(txt, x, y, size, color || '#F35B3F', {
    pop: age * 6,
    rot,
    alpha: fadeOut,
    stroke: opts.stroke || PAL.ink,
    font: `700 ${size}px ${opts.fontFamily || MV_CN_HAND_FONT}`,
    ...opts,
  });
}

// Smoothly interpolate a hex palette colour across timed stops: [[t0, '#hex0'], [t1, '#hex1'], ...].
function mvColorArc(t, stops) {
  if (!stops || !stops.length) return PAL.paper;
  if (t <= stops[0][0]) return stops[0][1];
  for (let i = 1; i < stops.length; i++) {
    if (t <= stops[i][0]) {
      const k = ease(seg(t, stops[i - 1][0], stops[i][0]));
      return mixCol(stops[i - 1][1], stops[i][1], k);
    }
  }
  return stops[stops.length - 1][1];
}

// Return active lyric object (or null) at time t, useful for driving visual events from MV_LYRICS.
function mvCurrentLyric(t, lyrics = (typeof MV_LYRICS !== 'undefined' ? MV_LYRICS : [])) {
  if (!lyrics || !lyrics.length) return null;
  return lyrics.find(l => t >= l.start && t < l.end) || null;
}
