"""Conservative local extraction, multilingual lexicons, optional PII-free intent vote.

The LLM receives ONLY allowlisted vocabulary and categorical state, never raw text,
names, addresses, pincodes, shipment IDs, API keys or conversation history.
"""
import datetime as dt
import json
import math
import os
import re
import urllib.request
import unicodedata
from .tms import NoRedirect

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def today():
    return dt.datetime.now(IST).date()


def dates(now=None):
    start = now or today()
    return [start + dt.timedelta(days=i) for i in range(4) if (start + dt.timedelta(days=i)).weekday() != 6]


def language(text, previous="en"):
    t = text.lower()
    if re.search(r"[\u0b80-\u0bff]", t) or t.strip() == "tamil":
        return "ta"
    if re.search(r"[\u0900-\u097f]", t) or t.strip() == "hindi":
        return "hi"
    if re.search(r"\b(hai|nahi|nahin|haan|bhejo|chahiye|karo|kal|parso|karna|mujhe|mera|subah|shaam|dopahar)\b", t):
        return "hinglish"
    if "english" in t:
        return "en"
    return previous


def has(text, pattern):
    return bool(re.search(pattern, text, re.I))


def classify(text):
    t = text.lower().strip()
    if has(t, r"^(stop|unsubscribe|opt[ -]?out)[.!\s]*$|^stop bhejna|stop messaging|do not (?:call|contact|message)|don't (?:call|contact|message)|message mat|संदेश बंद|मैसेज बंद|செய்திகளை நிறுத்த|தொடர்பு கொள்ள வேண்டாம்"):
        return "stop"
    if has(t, r"\b(human|agent|supervisor|manager|person|support team)\b|इंसान|मानव|प्रतिनिधि|மனித|ஊழியர்"):
        return "human"
    if has(t, r"\b(fuck|fucking|bastard|idiots?|chutiya|madarchod|bhenchod|pagal|bekaar)\b|go to hell|dimaag mat khao|हरामी|चूतिया|बेकार हो|முட்டாள்|போடா|பயனற்றவர்கள்"):
        return "abuse"
    if has(t, r"\b(refund|discount|cashback)\b|free delivery|रिफंड|छूट|मुफ्त डिलीवरी|பணத்திருப்ப|தள்ளுபடி|இலவச டெலிவரி"):
        return "refund"
    if has(t, r"\b(cricket|match|score|recommend|weather|joke)\b|accha phone|मैच|மேட்ச்"):
        return "off_topic"
    if has(t, r"(?:don't|do not|never|didn't|did not)\s+(?:want|need|order)|not (?:my order|ordered)|\bcancel\b|\b(return|refuse|refused|rto)\b|nahi chahiye|nahin chahiye|order nahi kiya|वापस|नहीं चाहिए|नहीं किया|வேண்டாம்|வேண்டுமில்லை|ஆர்டர் செய்யவில்லை|திருப்பி"):
        if not has(t, r"(?:don't|do not|not|never)\s+(?:cancel|return|refuse)|cancel mat|return mat|रद्द मत|वापस मत"):
            return "return"
    if has(t, r"\b(prepaid|pre-paid|online payment|online pay|pay online|upi)\b|ऑनलाइन|प्रीपेड|முன்பண|ஆன்லை"):
        if not has(t, r"don't (?:want|need|switch)|do not (?:want|need|switch)|no prepaid|prepaid nahi|ऑनलाइन नहीं|பணம் செலுத்த வேண்டாம்"):
            return "prepaid"
    if has(t, r"\b(address|pincode|pin code|landmark|flat|street|road|nagar)\b|पता|पिनकोड|முகவரி|அஞ்சல்|தெரு") or re.search(r"(?<!\d)[1-9]\d{5}(?!\d)", t):
        return "address"
    if has(t, r"\b(tomorrow|today|morning|afternoon|evening|reschedule|reattempt|re-attempt|deliver|kal|parso|subah|shaam|dopahar)\b|सुबह|शाम|दोपहर|कल|आज|நாளை|இன்று|காலை|மாலை|மதியம்|டெலிவரி") or re.search(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}", t):
        return "schedule"
    if re.fullmatch(r"(?:yes(?:[, ]+(?:correct|please|confirmed))?|confirm|confirmed|ok|okay|sure|please proceed|go ahead|haan(?: sahi hai)?|ha|han|ji|ठीक है|हाँ(?:[, ]+सही है)?|हां|जी|ஆம்(?:[, ]+சரி)?|சரி|ஆமாம்)[.!।\s]*", t):
        return "yes"
    if re.fullmatch(r"(?:no|nope|nah|nahi|nahin|नहीं|இல்லை)[.!\s]*", t):
        return "no"
    return "unknown"


def extract_schedule(text, now=None):
    t = text.lower()
    start = now or today()
    result = {}
    date = None
    iso = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", t)
    dmy = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?\b", t) if not iso else None
    try:
        if iso:
            date = dt.date.fromisoformat(iso[1])
        elif dmy:
            date = dt.date(int(dmy[3] or start.year), int(dmy[2]), int(dmy[1]))
        elif has(t, r"day after tomorrow|parso|परसों|நாளை மறுநாள்"):
            date = start + dt.timedelta(days=2)
        elif has(t, r"tomorrow|\bkal\b|कल|நாளை"):
            date = start + dt.timedelta(days=1)
        elif has(t, r"today|\baaj\b|आज|இன்று"):
            date = start
        elif has(t, r"yesterday|next week|अगले हफ्ते|நேற்று"):
            result["invalid_date"] = True
        else:
            for i, day in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]):
                if day in t:
                    offset = (i-start.weekday()) % 7
                    if "next " in t and offset == 0:
                        offset = 7
                    date = start + dt.timedelta(days=offset)
                    break
        if date:
            if date not in dates(start):
                result["invalid_date"] = True
            else:
                result["date"] = date.isoformat()
    except ValueError:
        result["invalid_date"] = True
    for slot, pattern in {
        "morning": r"morning|subah|सुबह|காலை",
        "afternoon": r"afternoon|dopahar|दोपहर|மதியம்",
        "evening": r"evening|shaam|शाम|மாலை",
    }.items():
        if has(t, pattern):
            if "slot" in result:
                result["ambiguous_slot"] = True
            result["slot"] = slot
    return result


def extract_address(text, current=None):
    result = dict(current or {})
    labels = {"line1": "line1", "address": "line1", "पता": "line1", "முகவரி": "line1",
              "city": "city", "शहर": "city", "நகரம்": "city",
              "pincode": "pincode", "pin": "pincode", "पिनकोड": "pincode", "அஞ்சல்": "pincode",
              "landmark": "landmark", "लैंडमार्क": "landmark", "அடையாளம்": "landmark"}
    found_labels = False
    for match in re.finditer(r"(line1|address|city|pincode|pin|landmark|पता|शहर|पिनकोड|लैंडमार्क|முகவரி|நகரம்|அஞ்சல்|அடையாளம்)\s*[:=]\s*([^;\n]+)", text, re.I):
        result[labels[match[1].lower()]] = match[2].strip()[:300]
        found_labels = True
    pin = re.search(r"(?<!\d)(\d{5,7})(?!\d)", text)
    if pin:
        result["pincode"] = pin[1]
    # Natural address corrections often omit the unchanged city. Preserve the
    # verified shipment city, include it in the confirmation, never infer one.
    natural = re.sub(r"^.*?(?:full address\s*:|it is\s+|address galat hai[.]\s*|ghar ka number missing tha[.]\s*|पता गलत है[।.]\s*|முகவரி தவறு[.]\s*)", "", text, flags=re.I)
    landmark_match = re.search(r"(?:\bnear\b|\blandmark\b)\s*[:=]?\s*([^,;]+)|([^,;]+?)\s+(?:ke paas|के पास|அருகில்)", natural, re.I)
    natural_pin = re.search(r"(?<!\d)\d{5,7}(?!\d)", natural)
    if landmark_match and "," in natural and (not natural_pin or landmark_match.start() < natural_pin.start()):
        raw_landmark = (landmark_match[1] or landmark_match[2]).strip()
        result["landmark"] = raw_landmark[:200]
        line = natural[:landmark_match.start()].strip(" ,;.")
        if line and re.search(r"\d", line) and not re.search(r"\b(city|pincode|pin)\s*[:=]", line, re.I):
            result["line1"] = line[:300]
        found_labels = True
    if not found_labels and "," in text:
        # Conservative comma format: line1, city, pincode, landmark.
        chunks = [p.strip() for p in text.split(",") if p.strip()]
        if len(chunks) >= 3 and pin:
            pin_index = next((i for i, p in enumerate(chunks) if pin[1] in p), None)
            if pin_index and pin_index >= 2:
                result["line1"] = ", ".join(chunks[:pin_index-1])[:300]
                result["city"] = chunks[pin_index-1][:100]
                if len(chunks) > pin_index+1:
                    result["landmark"] = ", ".join(chunks[pin_index+1:])[:200]
    landmark = re.search(r"(?:near|opposite|beside|पास|அருகில்)\s+(.+)", text, re.I)
    if landmark and not result.get("landmark"):
        result["landmark"] = landmark[0][:200]
    return result


# Only these functional delivery words can cross an LLM boundary. Unrecognised
# spans become a single marker. Address/name extraction happens locally only.
VOCAB = set("yes no confirm tomorrow today morning afternoon evening delivery deliver reschedule return cancel order ordered want not never did do don't didn't prepaid payment online refund discount human help stop unsubscribe address pincode landmark wrong unreachable available unavailable please kal parso subah shaam dopahar haan nahi chahiye kiya bhejo karo mujhe mera hai नहीं हाँ कल आज सुबह शाम दोपहर पता वापस चाहिए किया ஆர்டர் நாளை இன்று காலை மாலை மதியம் முகவரி வேண்டாம் ஆம் இல்லை".split())


VOCAB.update("could we postpone later shift busy working missed retry attempt rather settle digitally digital pay money instead assistance teammate speak representative unable afford accept reject willing willing unwilling not never dont wont cannot please delivery package parcel this it i am to until would like need can you me".split())

def project_for_llm(text):
    # Keep Indic vowel marks with their letters; Python's \w alone drops them.
    normalized = unicodedata.normalize("NFC", text.lower())
    letters = "".join(ch if unicodedata.category(ch)[0] in ("L", "M") or ch == "'" else " " for ch in normalized)
    tokens = letters.split()
    projected = []
    for token in tokens[:300]:
        value = token if token in VOCAB else "[REDACTED]"
        if value != "[REDACTED]" or not projected or projected[-1] != value:
            projected.append(value)
    return " ".join(projected)


class IntentModel:
    """Optional constrained classifier; no raw PII, no tools, no generated claims."""
    def __init__(self):
        self.key, self.model = os.getenv("LLM_API_KEY", ""), os.getenv("LLM_MODEL", "")
        self.base = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.enabled = bool(self.key and self.model)
        if self.enabled and not self.base.startswith("https://"):
            raise ValueError("LLM_BASE_URL must use HTTPS")
        self.last_status = "not_called" if self.enabled else "disabled"
        self.successful_calls = 0

    def classify(self, text):
        if not self.enabled:
            return None, {}
        projected = project_for_llm(text)
        if not projected.replace("[REDACTED]", "").strip():
            self.last_status = "no_safe_signal"
            return None, {}
        payload = {"model": self.model, "temperature": 0, "max_completion_tokens": 1024, "response_format": {"type": "json_object"},
                   "messages": [{"role": "system", "content":
                     "Classify delivery intent from a privacy-filtered token sequence. Removed spans are unknown. "
                     "Return JSON with intent (schedule,address,prepaid,return,human,unknown) and confidence 0..1. "
                     "Respect negation. Do not guess missing intent. No actions or customer replies."},
                    {"role": "user", "content": projected}]}
        request = urllib.request.Request(self.base + "/chat/completions", data=json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
                result = json.loads(response.read(100_000))
            parsed = json.loads(result["choices"][0]["message"]["content"])
            intent = parsed.get("intent")
            confidence = float(parsed.get("confidence", 0))
            if intent not in {"schedule", "address", "prepaid", "return", "human", "unknown"} or not math.isfinite(confidence) or not .9 <= confidence <= 1:
                intent = None
            usage = result.get("usage", {})
            safe_usage = {k: v for k,v in usage.items() if k in ("prompt_tokens","completion_tokens") and isinstance(v,int) and 0 <= v <= 1_000_000}
            self.last_status = "accepted" if intent and intent != "unknown" else "abstained"
            self.successful_calls += 1
            return intent, safe_usage
        except Exception:
            self.last_status = "provider_unavailable_or_invalid"
            return None, {}  # No exception payload logging: it may contain provider data.
