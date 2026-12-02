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

# How he says the timeframe out loud ("على فاصل ربع ساعة", "فاصل الساعة", "اليومي").
TIMEFRAME_AR = {5: 'خمس دقائق', 15: 'ربع ساعة', 60: 'ساعة', 1440: 'يومي', 10080: 'أسبوعي'}
TIMEFRAME_SPOKEN = {5: 'على فاصل الخمس دقائق', 15: 'على فاصل ربع ساعة', 60: 'على فاصل الساعة', 1440: 'على اليومي', 10080: 'على الأسبوعي'}

# --- his spoken words ---------------------------------------------------------
# Source: transcripts of lessons 1-5 and the discussions of lessons 2-3, uploaded by the owner
# on 2026-12-02 (sha256 f8a8e281e469f9e091b2dfb77b99e4274b2d313eb717bbd6468be2c80a06f577; kept
# private, not committed). Several registry terms are summaries that he never says. For example,
# «الابتلاعية البيعية» occurs 0 times and «شمعة ابتلاعية سلبية» 17 times, and «الدخول بعد الاكتمال»
# occurs 0 times. So a gate may use the registry term OR one of these spoken forms. Each form below
# occurs in the transcripts; the counts and lessons are in that order (L = lesson, D = discussion).
TX = 'lesson transcripts 1-5 (owner upload 2026-12-02, sha256 f8a8e281)'
SPOKEN = {
    'pattern.engulf_bear': [('شمعة ابتلاعية سلبية', 17, 'L2 L2D L3 L3D')],
    'pattern.engulf_bull': [('شمعة ابتلاعية إيجابية', 3, 'L3 L4'), ('شمعة ابتلاعية', 52, 'L2 L2D L3 L3D L4')],
    'volume.definition': [('بار كميات', 69, 'L1 L2 L2D L3 L3D L4'), ('شمعة كميات', 142, 'L1 L2 L2D L3 L3D L4')],
    'volume.cause': [('أسباب تكون', 9, 'L4'), ('سبب تكون', 5, 'L4')],
    'volume.range': [('داخل شمعة الكميات', 3, 'L4')],
    'method.entry': [('دخولا مباشرا', 6, 'L3 L3D'), ('اكتمال نموذج', 2, 'L3 L3D'), ('نموذج داعم للصعود', 24, 'L1 L3 L3D'), ('نموذج داعم للهبوط', 5, 'L1 L2 L2D')],
    'method.stop': [('أدنى نقطة بينهما', 4, 'L3 L3D')],
    'zone.prior_high': [('قمة سابقة', 29, 'L1 L2 L2D L3D L4'), ('قمم سابقة', 7, 'L1 L2')],
    'zone.prior_low': [('قاع سابق', 13, 'L1 L2 L2D'), ('قيعان سابقة', 5, 'L1 L2')],
    'zone.broken_high': [('قمة مخترقة', 3, 'L1 L2')],
    'zone.broken_low': [('قاع مكسور', 5, 'L2')],
    'zone.uptrend': [('مسار صاعد', 11, 'L1 L2')],
    'zone.downtrend': [('مسار هابط', 9, 'L2 L3D')],
    'zone.buyer': [('تحقق إيجابية', 11, 'L2 L2D L3 L3D'), ('انتفاء سلبية', 14, 'L2 L2D L3 L4')],
    'zone.seller': [('تحقق سلبية', 5, 'L2 L2D'), ('انتفاء إيجابية', 10, 'L2 L2D L4')],
    'candle.sell': [('شمعة بيعية', 62, 'L1 L2 L2D L3 L3D L4')],
    'candle.prominent_buy': [('شمعة شرائية بارزة', 3, 'L1 L2')],
    'pattern.doji_bear': [('شمعة دوجي', 10, 'L2 L3D')],
    'pattern.doji_bull': [('شمعة دوجي', 10, 'L2 L3D')],
    'pattern.shooting': [('الشهاب', 6, 'L2')],
    'pattern.broken_buy': [('كسر شمعة شرائية ثم إغلاق أعلاها', 4, 'L3 L3D')],
    'pattern.failed_bear': [('فشل نموذج', 5, 'L3 L3D L4')],
}


def accepted_terms(rule_id):
    """The registry term plus his spoken forms; any one of them satisfies the term check."""
    return [RULE_TERMS[rule_id]] + [t for t, _, _ in SPOKEN.get(rule_id, [])]


def spoken_term(rule_id):
    """The form he uses most when speaking, else the registry term."""
    forms = SPOKEN.get(rule_id)
    return max(forms, key=lambda x: x[1])[0] if forms else RULE_TERMS[rule_id]


# Close-to-close change thresholds (percent) for a buying / selling candle.
# 15m, 1h, daily, weekly: CVR L38, L44. 5m: CVR L173, L192 (">= 1 % on 15 m or 5 m").
THRESHOLD = {5: 1.0, 15: 1.0, 60: 3.0, 1440: 3.0, 10080: 10.0}
THRESHOLD_SOURCE = {5: f'{CVR} L173, L192', 15: f'{CVR} L38, L44', 60: f'{CVR} L38, L44', 1440: f'{CVR} L38, L44, L49', 10080: f'{CVR} L38, L44'}

# Deterministic candle classes. code -> (his spoken name, source, registry rule id or None)
CANDLE_CLASSES = {
    'buying': ('شمعة شرائية', f'{CVR} L38; {TX}', None),
    'selling': ('شمعة بيعية', f'{CVR} L44, L49; {TX}', 'candle.sell'),
    'gap_up_selling': (RULE_TERMS['candle.gap_up_sell'], f'{CVR} L50; registry candle.gap_up_sell', 'candle.gap_up_sell'),
    'gap_down_buying': (RULE_TERMS['candle.gap_down_buy'], f'{CVR} L39; registry candle.gap_down_buy', 'candle.gap_down_buy'),
    'engulf_bull_ideal': ('شمعة ابتلاعية إيجابية مثالية', f'{CVR} L40; {TX} L3', 'pattern.engulf_bull'),
    'engulf_bull_body': ('شمعة ابتلاعية إيجابية غير مثالية', f'{CVR} L40; {TX} L3', 'pattern.engulf_bull'),
    'engulf_bear_ideal': ('شمعة ابتلاعية سلبية مثالية', f'{CVR} L51; {TX} L2D', 'pattern.engulf_bear'),
    'engulf_bear_body': ('شمعة ابتلاعية سلبية غير مثالية', f'{CVR} L51; {TX} L2D', 'pattern.engulf_bear'),
}

VOLUME_TERM = RULE_TERMS['volume.definition']  # شمعة الكميات
VOLUME_NOTE_AR = ('هذا ترتيب للكمية فقط مقارنة بالبارات اللي قبلها. هل هو بار كميات عالية جدا أو لا؟ '
                  'هذا يُحكم عليه بالعين مثل ما يشرح أبو عبدالله، وما عايرناه هنا. وكميات IEX من منصة واحدة.')

# --- matching -----------------------------------------------------------------
_TASHKEEL = re.compile('[ؐ-ًؚ-ٰٟۖ-ۭـ]')  # harakat + tatweel
_ARABIC = re.compile('[؀-ۿ]')
_LATIN = re.compile('[A-Za-z]')


# A word's attached prefixes: optional و/ف, then optional ب/ك, then the article ال; or لـ + ال written «لل».
# «للقمة» -> «قمة», «والقمة» -> «قمة», «بالقمة» -> «قمة». The paid AAPL run on 2026-12-02 failed because
# «عاد السعر للقمة السابقة» was not matched to «القمة السابقة».
_PROCLITIC = re.compile('^(?:[وف]?[بك]?ال|[وف]?لل)')


def _strip_article(w):
    m = _PROCLITIC.match(w)
    return w[m.end():] if m and len(w) - m.end() >= 3 else w


def normalize(s):
    """Orthographic normalization only: harakat, tatweel, alef/yaa/taa-marbuta forms, and the definite
    article with any attached و/ف/ب/ك/ل on each word (so «شمعة كميات» matches «شمعة الكميات» and
    «للقمة السابقة» matches «القمة السابقة»). Word order and wording stay exact."""
    s = _TASHKEEL.sub('', s)
    s = s.translate(str.maketrans({'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ى': 'ي', 'ة': 'ه', '«': ' ', '»': ' ', '،': ' ', '؛': ' '}))
    words = re.findall(r'\d+(?:\.\d+)?%?|[\u0600-\u06ff\w]+', s)
    return ' '.join(_strip_article(w) for w in words)


_PREP = re.compile('^[وف]?[بكل]|^[وف]')


def _first_word_ok(tok, want):
    # The phrase may open with an attached و/ف/ب/ك/ل even without «ال» («لمنطقة مقابلة», «وقمة سابقة»).
    if tok == want:
        return True
    m = _PREP.match(tok)
    return bool(m) and tok[m.end():] == want and len(want) >= 3


def contains_term(text, term):
    want = normalize(term).split(); toks = normalize(text).split(); n = len(want)
    if not want:
        return False
    return any(_first_word_ok(toks[i], want[0]) and toks[i + 1:i + n] == want[1:] for i in range(len(toks) - n + 1))


def arabic_ratio(text):
    a = len(_ARABIC.findall(text)); l = len(_LATIN.findall(text))
    return a / (a + l) if a + l else 0.0


def class_terms():
    """code -> term, for the legend sent with each view."""
    return {k: v[0] for k, v in CANDLE_CLASSES.items()}


def label_ar(frame, chg, classes):
    """Spoken label, e.g. «شمعة ابتلاعية سلبية مثالية على فاصل الخمس دقائق، نسبتها −0.16%»."""
    tf = TIMEFRAME_SPOKEN.get(frame, str(frame))
    name = ' و'.join(CANDLE_CLASSES[c][0] for c in classes) if classes else 'شمعة بدون تصنيف'
    pct = f'نسبتها {chg:+.2f}%'.replace('-', '−') if chg is not None else 'بدون شمعة سابقة'
    return f'{name} {tf}، {pct}'
