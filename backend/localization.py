"""Prompt templates for English (en-IN), Telugu (te-IN) and Hindi (hi-IN).

Written to be spoken, not read: short sentences, the action before the key
("To track your order, press 1"), commas where a person would pause, and
times turned into natural phrases ("today by 4:30 PM", "आज शाम 4:30 बजे तक",
"ఈ రోజు సాయంత్రం 4:30 కల్లా"). Retailer names stay as stored.
"""
from __future__ import annotations

import re

LANGS = ("en", "te", "hi")
LANG_NAMES = {"en": "English", "te": "Telugu", "hi": "Hindi"}
SPEECH_LOCALE = {"en": "en-IN", "te": "te-IN", "hi": "hi-IN"}

T = {
    "welcome": {
        "en": "Namaste! Thank you for calling Qwipo DigiDukaan support.",
        "te": "నమస్కారం! క్విపో డిజిదుకాన్ సపోర్ట్‌కు కాల్ చేసినందుకు ధన్యవాదాలు.",
        "hi": "नमस्ते! क्विपो डिजिदुकान सपोर्ट को कॉल करने के लिए धन्यवाद।",
    },
    "invalid": {
        "en": "Sorry, that isn't one of the options.",
        "te": "క్షమించండి, అది సరైన ఎంపిక కాదు.",
        "hi": "माफ़ कीजिए, यह सही विकल्प नहीं है।",
    },
    "menu_known": {
        "en": "Welcome back, {name}! To track your latest order, number {order}, press 1. To report a problem with a "
              "delivery, press 2. To check a different order, press 3. Or, to speak with our team, press 0.",
        "te": "{name}, మళ్ళీ స్వాగతం! మీ తాజా ఆర్డర్, నంబర్ {order}, ట్రాక్ చేయడానికి 1 నొక్కండి. డెలివరీ సమస్య "
              "గురించి చెప్పడానికి 2 నొక్కండి. వేరే ఆర్డర్ చూడటానికి 3 నొక్కండి. లేదా, మా టీమ్‌తో మాట్లాడటానికి 0 "
              "నొక్కండి.",
        "hi": "{name}, आपका फिर से स्वागत है! अपने लेटेस्ट ऑर्डर, नंबर {order}, को ट्रैक करने के लिए 1 दबाइए। "
              "डिलीवरी से जुड़ी किसी समस्या के लिए 2 दबाइए। कोई दूसरा ऑर्डर देखने के लिए 3 दबाइए। या फिर, हमारी "
              "टीम से बात करने के लिए 0 दबाइए।",
    },
    "menu_unknown": {
        "en": "To track an order with your four-digit order number, press 1. To report a problem with a delivery, "
              "press 2. For distributor or wholesaler support, press 3. Or, to speak with our team, press 0.",
        "te": "మీ నాలుగు అంకెల ఆర్డర్ నంబర్‌తో ఆర్డర్ ట్రాక్ చేయడానికి 1 నొక్కండి. డెలివరీ సమస్య గురించి "
              "చెప్పడానికి 2 నొక్కండి. డిస్ట్రిబ్యూటర్ లేదా హోల్‌సేలర్ సపోర్ట్ కోసం 3 నొక్కండి. లేదా, మా టీమ్‌తో "
              "మాట్లాడటానికి 0 నొక్కండి.",
        "hi": "अपने चार अंकों के ऑर्डर नंबर से ऑर्डर ट्रैक करने के लिए 1 दबाइए। डिलीवरी से जुड़ी किसी समस्या के लिए "
              "2 दबाइए। डिस्ट्रीब्यूटर या होलसेलर सपोर्ट के लिए 3 दबाइए। या फिर, हमारी टीम से बात करने के लिए 0 "
              "दबाइए।",
    },
    "ask_order": {
        "en": "Sure. Please type your four-digit order number, and then press the hash key.",
        "te": "సరే. దయచేసి మీ నాలుగు అంకెల ఆర్డర్ నంబర్ ఎంటర్ చేసి, తర్వాత హ్యాష్ కీ నొక్కండి.",
        "hi": "ज़रूर। कृपया अपना चार अंकों का ऑर्डर नंबर डालिए, और फिर हैश की दबाइए।",
    },
    "not_found": {
        "en": "Sorry, I couldn't find an order with the number {digits}. To try again, press 1. Or, to speak with "
              "our team, press 0.",
        "te": "క్షమించండి, {digits} నంబర్‌తో ఏ ఆర్డర్ దొరకలేదు. మళ్ళీ ప్రయత్నించడానికి 1 నొక్కండి. లేదా, మా "
              "టీమ్‌తో మాట్లాడటానికి 0 నొక్కండి.",
        "hi": "माफ़ कीजिए, नंबर {digits} से कोई ऑर्डर नहीं मिला। फिर से कोशिश करने के लिए 1 दबाइए। या, हमारी टीम "
              "से बात करने के लिए 0 दबाइए।",
    },
    "readback": {
        "en": "Your order, number {order}, for {name}, is {status}. It's being handled by our {hub} hub.",
        "te": "{name} గారి ఆర్డర్, నంబర్ {order}, {status}. దీన్ని మా {hub} హబ్ చూసుకుంటోంది.",
        "hi": "{name} का ऑर्डर, नंबर {order}, {status}। इसे हमारा {hub} हब देख रहा है।",
    },
    "eta_expected": {
        "en": "It should reach you {eta}.",
        "te": "ఇది మీకు {eta} అందుతుంది.",
        "hi": "यह आप तक {eta} पहुँच जाना चाहिए।",
    },
    "eta_delivered": {
        "en": "This was recorded {eta}.",
        "te": "ఇది {eta} నమోదైంది.",
        "hi": "यह {eta} दर्ज हुआ था।",
    },
    "distributor_closed": {
        "en": "Just so you know, the distributor is closed today. The next available delivery is {next}.",
        "te": "ఒక విషయం, డిస్ట్రిబ్యూటర్ ఈ రోజు మూసి ఉంది. తదుపరి డెలివరీ {next} ఉంటుంది.",
        "hi": "एक जानकारी, डिस्ट्रीब्यूटर आज बंद है। अगली उपलब्ध डिलीवरी {next} होगी।",
    },
    "whatsapp": {
        "en": "We'll also send these details to your registered number on WhatsApp.",
        "te": "ఈ వివరాలను మీ రిజిస్టర్డ్ నంబర్‌కు వాట్సాప్‌లో కూడా పంపుతాం.",
        "hi": "ये जानकारी हम आपके रजिस्टर्ड नंबर पर व्हाट्सऐप पर भी भेज देंगे।",
    },
    "readback_options": {
        "en": "To hear this again, press 1. To report a problem with this order, press 2. Or, to speak with our "
              "team, press 0.",
        "te": "మళ్ళీ వినడానికి 1 నొక్కండి. ఈ ఆర్డర్‌లో సమస్య గురించి చెప్పడానికి 2 నొక్కండి. లేదా, మా టీమ్‌తో "
              "మాట్లాడటానికి 0 నొక్కండి.",
        "hi": "इसे दोबारा सुनने के लिए 1 दबाइए। इस ऑर्डर से जुड़ी समस्या बताने के लिए 2 दबाइए। या, हमारी टीम से "
              "बात करने के लिए 0 दबाइए।",
    },
    "dispute_menu": {
        "en": "I'm sorry about that. If your order was marked as delivered, but you didn't receive it, press 1. If "
              "the quantity you received doesn't match the app, press 2. Or, to speak with our team, press 0.",
        "te": "అందుకు చింతిస్తున్నాం. మీ ఆర్డర్ డెలివర్ అయినట్లు చూపిస్తున్నా మీకు అందకపోతే, 1 నొక్కండి. మీకు "
              "వచ్చిన క్వాంటిటీ యాప్‌లో ఉన్నదానితో సరిపోలకపోతే, 2 నొక్కండి. లేదా, మా టీమ్‌తో మాట్లాడటానికి 0 "
              "నొక్కండి.",
        "hi": "हमें इसका खेद है। अगर आपका ऑर्डर डिलीवर्ड दिखा रहा है, लेकिन आपको नहीं मिला, तो 1 दबाइए। अगर मिली "
              "हुई क्वांटिटी ऐप से मेल नहीं खाती, तो 2 दबाइए। या, हमारी टीम से बात करने के लिए 0 दबाइए।",
    },
    "ticket_created": {
        "en": "I've registered your complaint as a priority ticket. Your ticket number is {ticket}. Our operations "
              "team has been alerted, and will get back to you soon. If you'd still like to speak with someone, "
              "press 0. Otherwise, you can hang up. Thank you!",
        "te": "మీ ఫిర్యాదు ప్రయారిటీ టికెట్‌గా నమోదైంది. మీ టికెట్ నంబర్, {ticket}. మా ఆపరేషన్స్ టీమ్‌కు సమాచారం "
              "అందింది, వాళ్ళు త్వరలో మిమ్మల్ని సంప్రదిస్తారు. ఇప్పుడే ఎవరితోనైనా మాట్లాడాలంటే 0 నొక్కండి. లేదంటే "
              "కాల్ కట్ చేయవచ్చు. ధన్యవాదాలు!",
        "hi": "आपकी शिकायत प्रायोरिटी टिकट के रूप में दर्ज हो गई है। आपका टिकट नंबर है, {ticket}। हमारी ऑपरेशंस "
              "टीम को सूचना दे दी गई है, और वे जल्द ही आपसे संपर्क करेंगे। अगर आप अभी किसी से बात करना चाहते हैं, "
              "तो 0 दबाइए। नहीं तो आप कॉल काट सकते हैं। धन्यवाद!",
    },
    "partner_support": {
        "en": "Thank you. I've passed your request to our vendor team, ticket number {ticket}, and they'll call you "
              "back. To speak with someone right now, press 0. Otherwise, you can hang up.",
        "te": "ధన్యవాదాలు. మీ రిక్వెస్ట్‌ను మా వెండర్ టీమ్‌కు పంపాం, టికెట్ నంబర్ {ticket}. వాళ్ళు మీకు తిరిగి "
              "కాల్ చేస్తారు. ఇప్పుడే మాట్లాడాలంటే 0 నొక్కండి. లేదంటే కాల్ కట్ చేయవచ్చు.",
        "hi": "धन्यवाद। आपकी रिक्वेस्ट हमारी वेंडर टीम को भेज दी गई है, टिकट नंबर {ticket}। वे आपको कॉल बैक करेंगे। "
              "अभी किसी से बात करने के लिए 0 दबाइए। नहीं तो आप कॉल काट सकते हैं।",
    },
    "transfer_after_retries": {
        "en": "Let me connect you with someone from our team.",
        "te": "మిమ్మల్ని మా టీమ్‌కు కనెక్ట్ చేస్తున్నాం.",
        "hi": "आपको हमारी टीम से जोड़ा जा रहा है।",
    },
    "dial": {
        "en": "Please stay on the line, while I connect you to a Qwipo support supervisor.",
        "te": "దయచేసి లైన్‌లో ఉండండి, మిమ్మల్ని క్విపో సపోర్ట్ సూపర్‌వైజర్‌కు కనెక్ట్ చేస్తున్నాం.",
        "hi": "कृपया लाइन पर बने रहिए, आपको क्विपो सपोर्ट सुपरवाइज़र से जोड़ा जा रहा है।",
    },
    "callback": {
        "en": "All our supervisors are busy or offline right now, but don't worry. I've booked a priority callback "
              "for you, ticket number {ticket}. Someone from our team will call you back between {start} and "
              "{end}. Thank you for calling Qwipo!",
        "te": "ప్రస్తుతం మా సూపర్‌వైజర్లు అందరూ బిజీగా ఉన్నారు లేదా అందుబాటులో లేరు, కానీ మీరు చింతించకండి. మీ "
              "కోసం ప్రయారిటీ కాల్ బ్యాక్ బుక్ చేశాం, టికెట్ నంబర్ {ticket}. మా టీమ్ {start} నుండి {end} మధ్య మీకు "
              "కాల్ చేస్తుంది. క్విపోకు కాల్ చేసినందుకు ధన్యవాదాలు!",
        "hi": "इस समय हमारे सभी सुपरवाइज़र व्यस्त हैं या ऑफ़लाइन हैं, लेकिन आप चिंता मत कीजिए। आपके लिए प्रायोरिटी "
              "कॉल बैक बुक कर दिया गया है, टिकट नंबर {ticket}। हमारी टीम {start} से {end} के बीच आपको कॉल करेगी। "
              "क्विपो को कॉल करने के लिए धन्यवाद!",
    },
}

LANGUAGE_MENU_SEGMENTS = [
    ("en", "Namaste, and thank you for calling Qwipo DigiDukaan. For English, press 1."),
    ("te", "తెలుగు కోసం, 2 నొక్కండి."),
    ("hi", "हिंदी के लिए, 3 दबाइए।"),
]
LANGUAGE_MENU_ENGLISH = ("Namaste, and thank you for calling Qwipo DigiDukaan. For English, press 1. "
                         "For Telugu, press 2. For Hindi, press 3.")

STATUS_TEXT = {
    "confirmed": {"en": "confirmed by the wholesaler", "te": "హోల్‌సేలర్ ద్వారా కన్ఫర్మ్ అయింది",
                  "hi": "होलसेलर ने कन्फ़र्म कर दिया है"},
    "packed": {"en": "packed, and ready to be dispatched", "te": "ప్యాక్ అయ్యి, డిస్పాచ్‌కు సిద్ధంగా ఉంది",
               "hi": "पैक हो चुका है, और डिस्पैच के लिए तैयार है"},
    "out_for_delivery": {"en": "out for delivery", "te": "డెలివరీ కోసం బయలుదేరింది",
                         "hi": "डिलीवरी के लिए निकल चुका है"},
    "delayed": {"en": "running a little late", "te": "కొంచెం ఆలస్యంగా వస్తోంది", "hi": "थोड़ा लेट चल रहा है"},
    "delivered": {"en": "marked as delivered", "te": "డెలివర్ అయినట్లు నమోదైంది", "hi": "डिलीवर्ड मार्क किया गया है"},
}

STATUS_LABEL = {"confirmed": "Confirmed by wholesaler", "packed": "Packed at hub",
                "out_for_delivery": "Out for delivery", "delayed": "Delayed", "delivered": "Delivered"}

HUB_TEXT = {
    "Hyderabad": {"en": "Hyderabad", "te": "హైదరాబాద్", "hi": "हैदराबाद"},
    "Secunderabad": {"en": "Secunderabad", "te": "సికింద్రాబాద్", "hi": "सिकंदराबाद"},
    "Vijayawada": {"en": "Vijayawada", "te": "విజయవాడ", "hi": "विजयवाड़ा"},
}


def t(key: str, lang: str, **kw) -> str:
    lang = lang if lang in LANGS else "en"
    return T[key][lang].format(**kw)


def spell_digits(value: str) -> str:
    """'4821' -> '4 8 2 1' so every voice reads digits one by one."""
    return " ".join(ch for ch in str(value) if ch.isalnum())


def spoken_ticket(ticket_id: str) -> str:
    """'QWP-1003' -> '1 0 0 3' (the QWP prefix is shown on screen, not read out)."""
    return spell_digits(re.sub(r"\D", "", ticket_id))


# ---------------------------------------------------------------------------- natural times
_DAY = {"today": {"en": "today", "hi": "आज", "te": "ఈ రోజు"},
        "tomorrow": {"en": "tomorrow", "hi": "कल", "te": "రేపు"},
        "yesterday": {"en": "yesterday", "hi": "कल", "te": "నిన్న"}}
_TIME_RE = re.compile(r"^\s*(today|tomorrow|yesterday)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b\s*(?:,\s*(.+))?$", re.I)


def _part_of_day(h24: int, lang: str) -> str:
    if h24 < 12:
        return {"hi": "सुबह", "te": "ఉదయం"}[lang]
    if h24 < 16:
        return {"hi": "दोपहर", "te": "మధ్యాహ్నం"}[lang]
    if h24 < 20:
        return {"hi": "शाम", "te": "సాయంత్రం"}[lang]
    return {"hi": "रात", "te": "రాత్రి"}[lang]


def humanize_time(raw: str, lang: str, mode: str = "by") -> str:
    """Turn stored text like 'Today 4:30 PM' or 'Today 7:00 PM, heavy traffic' into a spoken phrase.

    mode='by' -> deadline ("today by 4:30 PM"); mode='at' -> moment ("today at 11:10 AM").
    Text that doesn't look like a time is returned unchanged.
    """
    m = _TIME_RE.match(raw or "")
    if not m:
        return (raw or "").strip()
    day, h, mins, ampm, extra = m.groups()
    h12, mins = int(h), (mins if mins and mins != "00" else None)
    h24 = (h12 % 12) + (12 if ampm.lower() == "pm" else 0)
    clock = f"{h12}:{mins}" if mins else f"{h12}"
    day_word = _DAY[day.lower()][lang] if day else ""
    if lang == "en":
        phrase = f"{clock} {ampm.upper()}"
        out = f"{day_word} {'by' if mode == 'by' else 'at'} {phrase}".strip()
        return out + (f", because of {extra.strip()}" if extra else "")
    pod = _part_of_day(h24, lang)
    if lang == "hi":
        out = f"{day_word} {pod} {clock} बजे{' तक' if mode == 'by' else ''}".strip()
        return out + (f", {extra.strip()} की वजह से" if extra else "")
    # Telugu
    if mode == "by":
        tail = f"{clock} కల్లా" if mins else f"{clock} గంటల కల్లా"
    else:
        tail = f"{clock} కి" if mins else f"{clock} గంటలకు"
    out = f"{day_word} {pod} {tail}".strip()
    return out + (f", {extra.strip()} వల్ల" if extra else "")


def format_hour(hhmm: str, lang: str = "en") -> str:
    """'08:00' -> '8 AM' / 'सुबह 8 बजे' / 'ఉదయం 8 గంటల'; '20:30' -> '8:30 PM' / 'रात 8:30 बजे' / ..."""
    h, m = (int(x) for x in hhmm.split(":"))
    h12 = h % 12 or 12
    clock = f"{h12}" if m == 0 else f"{h12}:{m:02d}"
    if lang == "en":
        return f"{clock} {'AM' if h < 12 else 'PM'}"
    if lang == "hi":
        return f"{_part_of_day(h, 'hi')} {clock} बजे"
    return f"{_part_of_day(h, 'te')} {clock} గంటల"
