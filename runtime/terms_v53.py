"""V5.3 teacher terminology: Abu Abdullah's Arabic terms, with sources.

Two sources, both already public on the repository:
- COURSE_RULE_REGISTRY_V08.json: the Arabic ``term`` of each of the 47 rules
  (all attributed to Abu Abdullah, each with its source line numbers).
- docs/CANDLES_VOLUME_RULES.md at PR #5 head 588c3915 (``CVR``): the candle
  classes and their thresholds, with line numbers in that file.

Nothing here invents a phrase. A phrase the teacher uses that is not in either
source (for example «شمعة بيعية مقابلها شمعة») is not added until it is found in
the lesson transcripts or his messages, with a message id (Phase B).
"""
import re
import evidence_v52 as ev

CVR = 'docs/CANDLES_VOLUME_RULES.md@588c391545339722ca2afddd8df7c62a82efcfa6'

# rule id -> teacher's term, straight from the registry
RULE_TERMS = {r['id']: r['term'] for r in ev.REGISTRY}

TIMEFRAME_AR = {5: 'خمس دقائق', 15: 'ربع ساعة', 60: 'ساعة', 1440: 'يومي', 10080: 'أسبوعي'}

# Close-to-close change thresholds (percent) for a buying / selling candle.
# 15m, 1h, daily, weekly: CVR L38, L44. 5m: CVR L173, L192 (">= 1 % on 15 m or 5 m").
THRESHOLD = {5: 1.0, 15: 1.0, 60: 3.0, 1440: 3.0, 10080: 10.0}
THRESHOLD_SOURCE = {5: f'{CVR} L173, L192', 15: f'{CVR} L38, L44', 60: f'{CVR} L38, L44', 1440: f'{CVR} L38, L44, L49', 10080: f'{CVR} L38, L44'}

# Deterministic candle classes. code -> (teacher's term, source, registry rule id or None)
CANDLE_CLASSES = {
    'buying': ('شمعة شرائية', f'{CVR} L38', None),
    'selling': ('شمعة بيعية', f'{CVR} L44, L49', 'candle.sell'),
    'gap_up_selling': (RULE_TERMS['candle.gap_up_sell'], f'{CVR} L50; registry candle.gap_up_sell', 'candle.gap_up_sell'),
    'gap_down_buying': (RULE_TERMS['candle.gap_down_buy'], f'{CVR} L39; registry candle.gap_down_buy', 'candle.gap_down_buy'),
    'engulf_bull_ideal': (RULE_TERMS['pattern.engulf_bull'] + ' مثالية', f'{CVR} L40; registry pattern.engulf_bull', 'pattern.engulf_bull'),
    'engulf_bull_body': (RULE_TERMS['pattern.engulf_bull'] + ' غير مثالية', f'{CVR} L40; registry pattern.engulf_bull', 'pattern.engulf_bull'),
    'engulf_bear_ideal': (RULE_TERMS['pattern.engulf_bear'] + ' مثالية', f'{CVR} L51; registry pattern.engulf_bear', 'pattern.engulf_bear'),
    'engulf_bear_body': (RULE_TERMS['pattern.engulf_bear'] + ' غير مثالية', f'{CVR} L51; registry pattern.engulf_bear', 'pattern.engulf_bear'),
}

VOLUME_TERM = RULE_TERMS['volume.definition']  # شمعة الكميات
VOLUME_NOTE_AR = ('وصف فقط: ترتيب كمية الشمعة مقارنة بالشموع السابقة. '
                  'تصنيف «شمعة الكميات» (عالية / عالية جداً) مقارنة بصرية من الخبير ولم يُعايَر هنا؛ كميات IEX من منصة واحدة.')

# --- matching -----------------------------------------------------------------
_TASHKEEL = re.compile('[ؐ-ًؚ-ٰٟۖ-ۭـ]')  # harakat + tatweel
_ARABIC = re.compile('[؀-ۿ]')
_LATIN = re.compile('[A-Za-z]')


def normalize(s):
    """Orthographic normalization only: harakat, tatweel, alef/yaa/taa-marbuta forms, and a leading
    definite article on each word (so «شمعة كميات» matches «شمعة الكميات»). Word order and wording stay exact."""
    s = _TASHKEEL.sub('', s)
    s = s.translate(str.maketrans({'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ى': 'ي', 'ة': 'ه', '«': ' ', '»': ' ', '،': ' ', '؛': ' '}))
    words = re.findall(r'\d+(?:\.\d+)?%?|[؀-ۿ\w]+', s)
    return ' '.join(w[2:] if w.startswith('ال') and len(w) > 4 else w for w in words)


def contains_term(text, term):
    return f' {normalize(term)} ' in f' {normalize(text)} '


def arabic_ratio(text):
    a = len(_ARABIC.findall(text)); l = len(_LATIN.findall(text))
    return a / (a + l) if a + l else 0.0


def class_terms():
    """code -> term, for the legend sent with each view."""
    return {k: v[0] for k, v in CANDLE_CLASSES.items()}


def label_ar(frame, chg, classes):
    """«شمعة بيعية −1.2% (ربع ساعة)» style label for one candle."""
    tf = TIMEFRAME_AR.get(frame, str(frame))
    parts = [CANDLE_CLASSES[c][0] for c in classes]
    pct = f'{chg:+.2f}%'.replace('-', '−') if chg is not None else 'بلا شمعة سابقة'
    return (('، '.join(parts) + ' ') if parts else 'شمعة بلا تصنيف ') + f'{pct} ({tf})'
