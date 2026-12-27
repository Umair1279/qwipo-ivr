"""Prompt templates for English (en-IN), Telugu (te-IN) and Hindi (hi-IN).

Every template exists in all three languages. Values that come from the order record
(ETA, retailer name) stay as stored, which matches how Hyderabad retailers actually
speak (code-mixed). Status and hub names are translated from fixed lists.
"""
from __future__ import annotations

LANGS = ("en", "te", "hi")
LANG_NAMES = {"en": "English", "te": "Telugu", "hi": "Hindi"}
SPEECH_LOCALE = {"en": "en-IN", "te": "te-IN", "hi": "hi-IN"}

T = {
    "welcome": {
        "en": "Thank you for calling Qwipo DigiDukaan support.",
        "te": "క్విపో డిజిదుకాన్ సపోర్ట్‌కు కాల్ చేసినందుకు ధన్యవాదాలు.",
        "hi": "क्विपो डिजिदुकान सपोर्ट को कॉल करने के लिए धन्यवाद।",
    },
    "invalid": {
        "en": "Sorry, that is not a valid option.",
        "te": "క్షమించండి, అది సరైన ఎంపిక కాదు.",
        "hi": "माफ़ कीजिए, यह सही विकल्प नहीं है।",
    },
    "menu_known": {
        "en": "Welcome back, {name}. Press 1 to track your latest order, {order}. Press 2 to report a delivery or "
              "quantity problem. Press 3 to track a different order. Press 0 to speak with a supervisor.",
        "te": "{name}, మళ్ళీ స్వాగతం. మీ తాజా ఆర్డర్ {order} ట్రాక్ చేయడానికి 1 నొక్కండి. డెలివరీ లేదా క్వాంటిటీ "
              "సమస్యను తెలియజేయడానికి 2 నొక్కండి. వేరే ఆర్డర్ ట్రాక్ చేయడానికి 3 నొక్కండి. సూపర్‌వైజర్‌తో "
              "మాట్లాడటానికి 0 నొక్కండి.",
        "hi": "{name}, आपका फिर से स्वागत है। अपने लेटेस्ट ऑर्डर {order} को ट्रैक करने के लिए 1 दबाएं। डिलीवरी या "
              "क्वांटिटी की समस्या बताने के लिए 2 दबाएं। किसी दूसरे ऑर्डर को ट्रैक करने के लिए 3 दबाएं। सुपरवाइज़र से "
              "बात करने के लिए 0 दबाएं।",
    },
    "menu_unknown": {
        "en": "Press 1 to track an order with your 4-digit order number. Press 2 to report a delivery or quantity "
              "problem. Press 3 for distributor or wholesaler support. Press 0 to speak with a supervisor.",
        "te": "మీ 4 అంకెల ఆర్డర్ నంబర్‌తో ఆర్డర్ ట్రాక్ చేయడానికి 1 నొక్కండి. డెలివరీ లేదా క్వాంటిటీ సమస్యను "
              "తెలియజేయడానికి 2 నొక్కండి. డిస్ట్రిబ్యూటర్ లేదా హోల్‌సేలర్ సపోర్ట్ కోసం 3 నొక్కండి. సూపర్‌వైజర్‌తో "
              "మాట్లాడటానికి 0 నొక్కండి.",
        "hi": "अपने 4 अंकों के ऑर्डर नंबर से ऑर्डर ट्रैक करने के लिए 1 दबाएं। डिलीवरी या क्वांटिटी की समस्या बताने के "
              "लिए 2 दबाएं। डिस्ट्रीब्यूटर या होलसेलर सपोर्ट के लिए 3 दबाएं। सुपरवाइज़र से बात करने के लिए 0 दबाएं।",
    },
    "ask_order": {
        "en": "Please enter your 4-digit order number, followed by the hash key.",
        "te": "దయచేసి మీ 4 అంకెల ఆర్డర్ నంబర్ నమోదు చేసి, తర్వాత హ్యాష్ కీ నొక్కండి.",
        "hi": "कृपया अपना 4 अंकों का ऑर्डर नंबर डालें, और उसके बाद हैश की दबाएं।",
    },
    "not_found": {
        "en": "We could not find order {digits}. Press 1 to enter the order number again, or press 0 to speak with "
              "a supervisor.",
        "te": "ఆర్డర్ {digits} మాకు దొరకలేదు. ఆర్డర్ నంబర్ మళ్ళీ నమోదు చేయడానికి 1 నొక్కండి, లేదా సూపర్‌వైజర్‌తో "
              "మాట్లాడటానికి 0 నొక్కండి.",
        "hi": "हमें ऑर्डर {digits} नहीं मिला। ऑर्डर नंबर फिर से डालने के लिए 1 दबाएं, या सुपरवाइज़र से बात करने के लिए "
              "0 दबाएं।",
    },
    "readback": {
        "en": "Order {order} for {name} is {status}. Dispatch hub: {hub}.",
        "te": "{name} గారి ఆర్డర్ {order} {status}. డిస్పాచ్ హబ్: {hub}.",
        "hi": "{name} का ऑर्डर {order} {status}। डिस्पैच हब: {hub}।",
    },
    "eta_expected": {
        "en": "Expected delivery: {eta}.",
        "te": "అంచనా డెలివరీ: {eta}.",
        "hi": "अनुमानित डिलीवरी: {eta}।",
    },
    "eta_delivered": {
        "en": "Delivery time recorded: {eta}.",
        "te": "నమోదైన డెలివరీ సమయం: {eta}.",
        "hi": "दर्ज डिलीवरी का समय: {eta}।",
    },
    "distributor_closed": {
        "en": "Please note, the distributor is closed today. Next available delivery: {next}.",
        "te": "గమనిక: డిస్ట్రిబ్యూటర్ ఈ రోజు మూసి ఉంది. తదుపరి అందుబాటులో ఉన్న డెలివరీ: {next}.",
        "hi": "ध्यान दें, डिस्ट्रीब्यूटर आज बंद है। अगली उपलब्ध डिलीवरी: {next}।",
    },
    "whatsapp": {
        "en": "This update will also be sent to the registered number on WhatsApp.",
        "te": "ఈ వివరాలు రిజిస్టర్డ్ నంబర్‌కు వాట్సాప్‌లో కూడా పంపబడతాయి.",
        "hi": "यह जानकारी रजिस्टर्ड नंबर पर व्हाट्सऐप पर भी भेजी जाएगी।",
    },
    "readback_options": {
        "en": "Press 1 to hear this again. Press 2 to report a problem with this order. Press 0 to speak with a "
              "supervisor.",
        "te": "మళ్ళీ వినడానికి 1 నొక్కండి. ఈ ఆర్డర్‌లో సమస్యను తెలియజేయడానికి 2 నొక్కండి. సూపర్‌వైజర్‌తో "
              "మాట్లాడటానికి 0 నొక్కండి.",
        "hi": "इसे फिर से सुनने के लिए 1 दबाएं। इस ऑर्डर में समस्या बताने के लिए 2 दबाएं। सुपरवाइज़र से बात करने के लिए "
              "0 दबाएं।",
    },
    "dispute_menu": {
        "en": "Press 1 if your order was marked delivered but you did not receive it. Press 2 if the quantity "
              "delivered is different from the app. Press 0 to speak with a supervisor.",
        "te": "మీ ఆర్డర్ డెలివర్ అయినట్లు చూపిస్తున్నా మీకు అందకపోతే, 1 నొక్కండి. డెలివర్ అయిన క్వాంటిటీ యాప్‌లో "
              "ఉన్నదానికి భిన్నంగా ఉంటే, 2 నొక్కండి. సూపర్‌వైజర్‌తో మాట్లాడటానికి 0 నొక్కండి.",
        "hi": "अगर आपका ऑर्डर डिलीवर्ड दिखा रहा है पर आपको नहीं मिला, तो 1 दबाएं। अगर डिलीवर हुई क्वांटिटी ऐप से अलग "
              "है, तो 2 दबाएं। सुपरवाइज़र से बात करने के लिए 0 दबाएं।",
    },
    "ticket_created": {
        "en": "Your complaint is registered as priority ticket {ticket}. Our operations team has been notified. "
              "Press 0 if you still want to speak with a supervisor, or you may hang up.",
        "te": "మీ ఫిర్యాదు ప్రయారిటీ టికెట్ {ticket} గా నమోదైంది. మా ఆపరేషన్స్ టీమ్‌కు సమాచారం అందించాం. ఇంకా "
              "సూపర్‌వైజర్‌తో మాట్లాడాలనుకుంటే 0 నొక్కండి, లేదా కాల్ కట్ చేయవచ్చు.",
        "hi": "आपकी शिकायत प्रायोरिटी टिकट {ticket} के रूप में दर्ज हो गई है। हमारी ऑपरेशंस टीम को सूचना दे दी गई है। "
              "अगर आप फिर भी सुपरवाइज़र से बात करना चाहते हैं तो 0 दबाएं, या आप कॉल काट सकते हैं।",
    },
    "partner_support": {
        "en": "For distributor and wholesaler support, your request is registered as ticket {ticket}, and our "
              "vendor team will call you back. Press 0 to speak with a supervisor now, or you may hang up.",
        "te": "డిస్ట్రిబ్యూటర్ మరియు హోల్‌సేలర్ సపోర్ట్ కోసం మీ రిక్వెస్ట్ టికెట్ {ticket} గా నమోదైంది. మా వెండర్ "
              "టీమ్ మీకు తిరిగి కాల్ చేస్తుంది. ఇప్పుడే సూపర్‌వైజర్‌తో మాట్లాడటానికి 0 నొక్కండి, లేదా కాల్ కట్ "
              "చేయవచ్చు.",
        "hi": "डिस्ट्रीब्यूटर और होलसेलर सपोर्ट के लिए आपकी रिक्वेस्ट टिकट {ticket} के रूप में दर्ज कर ली गई है। हमारी "
              "वेंडर टीम आपको कॉल बैक करेगी। अभी सुपरवाइज़र से बात करने के लिए 0 दबाएं, या आप कॉल काट सकते हैं।",
    },
    "transfer_after_retries": {
        "en": "Let me connect you with our team for help.",
        "te": "మీకు సహాయం చేయడానికి మా టీమ్‌కు కనెక్ట్ చేస్తున్నాం.",
        "hi": "आपको मदद के लिए हमारी टीम से जोड़ा जा रहा है।",
    },
    "dial": {
        "en": "Connecting you to a Qwipo support supervisor. Please stay on the line.",
        "te": "మిమ్మల్ని క్విపో సపోర్ట్ సూపర్‌వైజర్‌కు కనెక్ట్ చేస్తున్నాం. దయచేసి లైన్‌లో ఉండండి.",
        "hi": "आपको क्विपो सपोर्ट सुपरवाइज़र से जोड़ा जा रहा है। कृपया लाइन पर बने रहें।",
    },
    "callback": {
        "en": "All our supervisors are busy or offline right now. We have booked a priority callback, ticket "
              "{ticket}. A supervisor will call you back during support hours, {start} to {end}. Thank you for "
              "calling Qwipo.",
        "te": "ప్రస్తుతం మా సూపర్‌వైజర్లు అందరూ బిజీగా ఉన్నారు లేదా అందుబాటులో లేరు. మీ కోసం ప్రయారిటీ కాల్ బ్యాక్ "
              "బుక్ చేశాం, టికెట్ {ticket}. సపోర్ట్ సమయం {start} నుండి {end} మధ్య ఒక సూపర్‌వైజర్ మీకు కాల్ చేస్తారు. "
              "క్విపోకు కాల్ చేసినందుకు ధన్యవాదాలు.",
        "hi": "इस समय हमारे सभी सुपरवाइज़र व्यस्त हैं या ऑफ़लाइन हैं। हमने आपके लिए प्रायोरिटी कॉल बैक बुक कर दिया है, "
              "टिकट {ticket}। सपोर्ट समय, {start} से {end} के बीच, एक सुपरवाइज़र आपको कॉल करेंगे। क्विपो को कॉल करने के "
              "लिए धन्यवाद।",
    },
}

LANGUAGE_MENU_SEGMENTS = [
    ("en", "Thank you for calling Qwipo DigiDukaan support. For English, press 1."),
    ("te", "తెలుగు కోసం 2 నొక్కండి."),
    ("hi", "हिंदी के लिए 3 दबाएं।"),
]

STATUS_TEXT = {
    "confirmed": {"en": "confirmed by the wholesaler", "te": "హోల్‌సేలర్ ద్వారా కన్ఫర్మ్ అయింది",
                  "hi": "होलसेलर द्वारा कन्फ़र्म हो चुका है"},
    "packed": {"en": "packed and ready for dispatch", "te": "ప్యాక్ చేయబడి డిస్పాచ్‌కు సిద్ధంగా ఉంది",
               "hi": "पैक होकर डिस्पैच के लिए तैयार है"},
    "out_for_delivery": {"en": "out for delivery", "te": "డెలివరీ కోసం బయలుదేరింది",
                         "hi": "डिलीवरी के लिए निकल चुका है"},
    "delayed": {"en": "delayed", "te": "ఆలస్యం అవుతోంది", "hi": "देरी से चल रहा है"},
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
    """'4821' -> '4 8 2 1' so every TTS engine reads digits one by one."""
    return " ".join(ch for ch in str(value) if ch.isalnum())


def spoken_ticket(ticket_id: str) -> str:
    """'QWP-1003' -> 'Q W P 1 0 0 3'."""
    return spell_digits(ticket_id.replace("-", ""))


def format_hour(hhmm: str) -> str:
    """'08:00' -> '8 AM', '20:30' -> '8:30 PM'."""
    h, m = (int(x) for x in hhmm.split(":"))
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12} {suffix}" if m == 0 else f"{h12}:{m:02d} {suffix}"
