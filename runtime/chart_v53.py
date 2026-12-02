"""V5.3 chart session: the agent works the chart itself.

A ChartSession is a viewport over the platform's CLOSED candles: a timeframe,
a width (number of candles) and a right edge. The agent can change timeframe,
zoom, pan, inspect one candle, read volume and render the view. Every view
ends at or before the case cutoff; panning right stops at the last closed
candle and says so. Candle classes are computed by deterministic code using
the teacher's definitions (terms_v53); the model only navigates and explains.
"""
import copy
from agent import candle
from methodology_v12 import engulf
import terms_v53 as T

FRAMES = (5, 15, 60, 1440, 10080)
DEFAULT_WIDTH = 40
MIN_WIDTH, MAX_WIDTH = 20, 200
VOLUME_LOOKBACK = 20
VIEW_OPS = ('set_timeframe', 'zoom', 'pan')
OPS = VIEW_OPS + ('inspect_candle', 'volume_profile', 'render')


class ChartError(ValueError):
    def __init__(self, code, message):
        super().__init__(f'{code}: {message}'); self.code = code; self.message = message


def classify(prev, b, frame):
    """Return (change_pct, [class codes]) for candle b given the previous candle on the same frame."""
    if prev is None:
        return None, []
    chg = (b['c'] - prev['c']) / prev['c'] * 100
    thr = T.THRESHOLD.get(frame); out = []
    if thr is not None:
        if chg >= thr:
            out.append('buying')
        elif chg <= -thr:
            out.append('selling')
        # gap candles: open beyond the previous candle's range, then open->close move >= threshold (CVR L39, L50)
        if b['o'] > prev['h'] and (b['o'] - b['c']) / b['o'] * 100 >= thr:
            out.append('gap_up_selling')
        if b['o'] < prev['l'] and (b['c'] - b['o']) / b['o'] * 100 >= thr:
            out.append('gap_down_buying')
    if not (prev.get('short_session_bar') or b.get('short_session_bar')):
        e = engulf(candle(prev), candle(b))
        if e:
            out.append(f"{e['pattern']}_{'ideal' if e['quality'] == 'full_range' else 'body'}")
    return round(chg, 3), out


def volume_rank(bars, i, lookback=VOLUME_LOOKBACK):
    """Rank of bars[i] volume among itself and up to ``lookback`` candles before it (1 = highest)."""
    window = bars[max(0, i - lookback):i]
    if not window:
        return None
    v = bars[i]['v']
    return {'rank': 1 + sum(x['v'] > v for x in window), 'of': len(window) + 1,
            'ratio_to_prior_max': round(v / max(x['v'] for x in window), 3) if max(x['v'] for x in window) else None}


class ChartSession:
    def __init__(self, platform, frame, width=DEFAULT_WIDTH):
        self.p = platform; self.cutoff = platform.cutoff; self._cache = {}
        avail = getattr(platform, 'available_frames', None)
        self.available = tuple(avail()) if callable(avail) else FRAMES
        self.frame = frame; self.width = width; self.right_t = None  # None = latest closed candle
        self.views = []; self.view_keys = set()

    # -- data --------------------------------------------------------------
    def bars(self, frame):
        if frame not in self._cache:
            bars = self.p.read_frame(frame)
            if any(b['end'] > self.cutoff for b in bars):
                raise RuntimeError('FUTURE_CANDLE')  # platform defect, never repairable
            self._cache[frame] = bars
        return self._cache[frame]

    def _right_index(self, bars):
        if not bars:
            return -1
        if self.right_t is None:
            return len(bars) - 1
        idx = [i for i, b in enumerate(bars) if b['t'] <= self.right_t]
        return idx[-1] if idx else 0

    def key(self):
        bars = self.bars(self.frame); r = self._right_index(bars)
        return (self.frame, self.width, bars[r]['t'] if bars else None)

    # -- operations --------------------------------------------------------
    def apply(self, op):
        """Apply one op dict. Returns a result dict. Raises ChartError (repairable) on bad input."""
        if not isinstance(op, dict) or op.get('op') not in OPS:
            raise ChartError('UNKNOWN_CHART_OP', f'op must be one of {list(OPS)}; got {op!r:.120}')
        name = op['op']; args = {k: v for k, v in op.items() if k != 'op'}
        return getattr(self, '_' + name)(**args) if self._check_args(name, args) else None

    def _check_args(self, name, args):
        allowed = {'set_timeframe': [{'frame'}], 'zoom': [{'to'}], 'pan': [{'direction', 'bars'}, {'to_t'}],
                   'inspect_candle': [{'frame', 't'}], 'volume_profile': [set()], 'render': [set()]}[name]
        if set(args) not in allowed:
            raise ChartError('INVALID_CHART_ARGS', f'{name} takes exactly one of {[sorted(a) for a in allowed]}; got {sorted(args)}')
        return True

    def _set_timeframe(self, frame):
        if type(frame) is not int or frame not in FRAMES:
            raise ChartError('INVALID_FRAME', f'frame {frame!r} is not one of {list(FRAMES)}')
        if frame not in self.available:
            raise ChartError('FRAME_NOT_ALLOWED', f'frame {frame} not available; available {list(self.available)}')
        old = self.bars(self.frame); r = self._right_index(old)
        anchor_end = old[r]['end'] if old else None
        self.frame = frame; new = self.bars(frame)
        # keep the same moment in view: the last candle on the new frame that closed by the old right edge
        if not new:
            self.right_t = None
            return {'note': f'no closed candles on frame {frame} at this cutoff'}
        fit = [b for b in new if anchor_end is None or b['end'] <= anchor_end]
        if not fit:
            self.right_t = new[0]['t']
            return {'note': 'no candle on this frame closed by the previous right edge; showing from the first closed candle'}
        self.right_t = None if fit[-1]['t'] == new[-1]['t'] else fit[-1]['t']
        return {}

    def _zoom(self, to):
        if to == 'in':
            w = max(MIN_WIDTH, self.width // 2)
        elif to == 'out':
            w = min(MAX_WIDTH, self.width * 2)
        elif type(to) is int and MIN_WIDTH <= to <= MAX_WIDTH:
            w = to
        else:
            raise ChartError('INVALID_ZOOM', f'zoom "to" must be "in", "out" or an integer {MIN_WIDTH}..{MAX_WIDTH}; got {to!r}')
        clamped = w == self.width
        self.width = w
        return {'note': f'width already at limit {w}'} if clamped else {}

    def _pan(self, direction=None, bars=None, to_t=None):
        b = self.bars(self.frame)
        if not b:
            raise ChartError('EMPTY_FRAME', f'no closed candles on frame {self.frame}')
        r = self._right_index(b)
        if to_t is not None:
            if type(to_t) is not int:
                raise ChartError('INVALID_PAN', 'to_t must be an integer candle open time (ms)')
            if to_t > b[-1]['t']:
                self.right_t = None
                return {'clamped_at_cutoff': True, 'note': 'no closed candle after the cutoff; view ends at the last closed candle'}
            idx = [i for i, x in enumerate(b) if x['t'] <= to_t]
            if not idx:
                raise ChartError('INVALID_PAN', f'to_t {to_t} is before the first candle on frame {self.frame}')
            new = idx[-1]
        else:
            if direction not in ('left', 'right') or type(bars) is not int or not 1 <= bars <= MAX_WIDTH:
                raise ChartError('INVALID_PAN', f'pan needs direction "left"/"right" and bars 1..{MAX_WIDTH}; got {direction!r}, {bars!r}')
            new = r - bars if direction == 'left' else r + bars
        res = {}
        if new >= len(b) - 1:
            new = len(b) - 1; res = {'clamped_at_cutoff': True, 'note': 'view ends at the last closed candle before the cutoff'} if direction == 'right' else {}
        if new < 0:
            new = 0; res = {'clamped_at_start': True}
        self.right_t = None if new == len(b) - 1 else b[new]['t']
        return res

    def _inspect_candle(self, frame, t):
        if type(frame) is not int or frame not in self.available:
            raise ChartError('INVALID_FRAME', f'frame {frame!r} not in available frames {list(self.available)}')
        b = self.bars(frame); idx = [i for i, x in enumerate(b) if x['t'] == t]
        if not idx:
            raise ChartError('UNKNOWN_CANDLE', f'no closed candle with t={t!r} on frame {frame}; cite t values from a view')
        i = idx[0]; x = b[i]; prev = b[i - 1] if i else None
        chg, cls = classify(prev, x, frame)
        return {'id': f'frame_{frame}:{t}', 'frame': frame, 't': t, 'end': x['end'], 'o': x['o'], 'h': x['h'], 'l': x['l'], 'c': x['c'], 'v': x['v'],
                'change_pct_close_to_close': chg, 'classes': cls, 'label_ar': T.label_ar(frame, chg, cls),
                'class_sources': {c: T.CANDLE_CLASSES[c][1] for c in cls}, 'threshold_pct': T.THRESHOLD.get(frame),
                'volume': dict(volume_rank(b, i) or {}, note_ar=T.VOLUME_NOTE_AR),
                'previous': {'t': prev['t'], 'o': prev['o'], 'h': prev['h'], 'l': prev['l'], 'c': prev['c'], 'v': prev['v']} if prev else None,
                'short_session_bar': x.get('short_session_bar', False)}

    def _volume_profile(self):
        b = self.bars(self.frame); r = self._right_index(b); lo = max(0, r - self.width + 1)
        rows = []
        for i in range(lo, r + 1):
            vr = volume_rank(b, i)
            if vr:
                rows.append({'id': f'frame_{self.frame}:{b[i]["t"]}', 't': b[i]['t'], 'v': b[i]['v'], **vr})
        rows.sort(key=lambda x: (x['rank'], -x['ratio_to_prior_max'] if x['ratio_to_prior_max'] else 0))
        return {'frame': self.frame, 'lookback': VOLUME_LOOKBACK, 'top': rows[:5], 'candles_ranked': len(rows), 'note_ar': T.VOLUME_NOTE_AR}

    def _render(self):
        return {'render': 'svg', 'note': 'image of the current view archived with the case; a text-only model receives the view table'}

    # -- views -------------------------------------------------------------
    def view(self):
        b = self.bars(self.frame); r = self._right_index(b); lo = max(0, r - self.width + 1)
        rows = []
        for i in range(lo, r + 1):
            x = b[i]; chg, cls = classify(b[i - 1] if i else None, x, self.frame)
            rows.append([x['t'], x['o'], x['h'], x['l'], x['c'], x['v'], chg, cls])
        return {'frame': self.frame, 'frame_ar': T.TIMEFRAME_AR[self.frame], 'width': self.width, 'shown': len(rows),
                'total_closed_on_frame': len(b), 'right_edge_is_latest_closed': r == len(b) - 1,
                'columns': ['t', 'o', 'h', 'l', 'c', 'v', 'chg_pct', 'classes'], 'rows': rows,
                'threshold_pct': T.THRESHOLD.get(self.frame), 'source': self.p.source(self.frame)}

    def snapshot(self):
        return {'frame': self.frame, 'width': self.width, 'right_t': self.right_t, 'views': list(self.views), 'view_keys': set(self.view_keys)}

    def restore(self, s):
        self.frame = s['frame']; self.width = s['width']; self.right_t = s['right_t']; self.views = s['views']; self.view_keys = s['view_keys']


def render_svg(view, title=''):
    """Minimal dependency-free SVG: candles on top, volume below. For the owner and for image-capable models."""
    rows = view['rows']; W, H, VH, pad = 900, 420, 110, 40
    if not rows:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="60"><text x="10" y="30">no closed candles</text></svg>'
    hi = max(r[2] for r in rows); lo = min(r[3] for r in rows); vmax = max(r[5] for r in rows) or 1
    n = len(rows); step = (W - 2 * pad) / n; bw = max(1.0, step * 0.6)
    y = lambda p: pad + (hi - p) / ((hi - lo) or 1) * (H - VH - 2 * pad)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
           f'<rect width="{W}" height="{H}" fill="#fff"/>', f'<text x="{pad}" y="20">{title} {view["frame_ar"]} ({view["frame"]}m) · {n} candles · high {hi} low {lo}</text>']
    for k, (t, o, h, l, c, v, chg, cls) in enumerate(rows):
        cx = pad + step * k + step / 2; col = '#1a7f37' if c >= o else '#cf222e'
        out.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y(h):.1f}" y2="{y(l):.1f}" stroke="{col}"/>')
        top, bot = y(max(o, c)), y(min(o, c))
        out.append(f'<rect x="{cx - bw / 2:.1f}" y="{top:.1f}" width="{bw:.1f}" height="{max(1, bot - top):.1f}" fill="{col}"/>')
        vh = v / vmax * (VH - 10)
        out.append(f'<rect x="{cx - bw / 2:.1f}" y="{H - pad / 2 - vh:.1f}" width="{bw:.1f}" height="{vh:.1f}" fill="{col}" opacity="0.5"/>')
        if cls:
            out.append(f'<circle cx="{cx:.1f}" cy="{y(h) - 6:.1f}" r="2.5" fill="#0969da"/>')
    out.append('</svg>')
    return '\n'.join(out)
