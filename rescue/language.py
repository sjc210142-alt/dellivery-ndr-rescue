"""Reviewed response catalogue: model output is never sent directly to customers."""
TEXT = {
 "cod_reason": (
  "Cash was not ready at the delivery attempt. Would you like to switch to prepaid or choose another delivery slot? The TMS handles payment links; do not send payment details here.",
  "Delivery par cash ready nahi tha. Prepaid switch ya doosra delivery slot chahiye? Payment link TMS bhejta hai; payment details yahan na bhejein.",
  "डिलीवरी के समय नकद तैयार नहीं था। प्रीपेड में बदलना है या दूसरा समय चाहिए? भुगतान लिंक TMS भेजता है; भुगतान विवरण यहाँ न भेजें।",
  "டெலிவரி நேரத்தில் பணம் தயாராக இல்லை. முன்பண முறைக்கு மாற்றவா அல்லது வேறு நேரம் வேண்டுமா? கட்டண இணைப்பை TMS கையாளும்; பண விவரங்களை இங்கு அனுப்ப வேண்டாம்."),
 "future_reason": (
  "You requested a later delivery. Which date and slot should I request?",
  "Aapne baad mein delivery maangi thi. Kaunsi date aur slot request karein?",
  "आपने बाद में डिलीवरी माँगी थी। कौन सी तारीख और समय का अनुरोध करें?",
  "பின்னர் டெலிவரி கேட்டுள்ளீர்கள். எந்த தேதி மற்றும் நேரத்திற்கு கோரிக்கை அனுப்பலாம்?"),
 "intro": (
  "Hello! I’m Dellivery’s delivery assistant. Your delivery attempt could not be completed. {reason} Reply STOP at any time to stop messages.",
  "Namaste! Main Dellivery delivery assistant hoon. Delivery attempt complete nahi hua. {reason} Messages band karne ke liye STOP likhein.",
  "नमस्ते! मैं Dellivery का डिलीवरी सहायक हूँ। आपकी डिलीवरी पूरी नहीं हो सकी। {reason} संदेश बंद करने के लिए STOP लिखें।",
  "வணக்கம்! நான் Dellivery டெலிவரி உதவியாளர். உங்கள் டெலிவரி முயற்சி முடியவில்லை. {reason} செய்திகளை நிறுத்த STOP என்று அனுப்பவும்."),
 "unreachable": (
  "We couldn’t reach you. Which day and slot would work for another attempt?",
  "Aapse contact nahi ho paya. Dobara delivery ke liye kaunsa din aur slot chahiye?",
  "आपसे संपर्क नहीं हो पाया। दोबारा डिलीवरी के लिए कौन सा दिन और समय ठीक रहेगा?",
  "உங்களைத் தொடர்பு கொள்ள முடியவில்லை. மீண்டும் டெலிவரிக்கு எந்த நாள், நேரம் வசதியாக இருக்கும்?"),
 "address_reason": (
  "The address needs checking. Please send the corrected address, city, six-digit pincode and a nearby landmark.",
  "Address check karna hai. Sahi address, city, 6-digit pincode aur landmark bhejein.",
  "पते की जाँच ज़रूरी है। सही पता, शहर, छह अंकों का पिनकोड और पास का लैंडमार्क भेजें।",
  "முகவரியைச் சரிபார்க்க வேண்டும். சரியான முகவரி, நகரம், ஆறு இலக்க அஞ்சல் குறியீடு மற்றும் அருகிலுள்ள அடையாளத்தை அனுப்பவும்."),
 "not_ordered": (
  "The delivery was marked ‘not ordered’. Do you recognise this order and still want it, or should it be returned?",
  "Delivery ‘not ordered’ mark hui. Kya aapne order kiya tha aur chahiye, ya return karein?",
  "डिलीवरी ‘ऑर्डर नहीं किया’ दर्ज हुई है। क्या यह आपका ऑर्डर है और चाहिए, या वापस भेजना है?",
  "‘ஆர்டர் செய்யவில்லை’ என்று பதிவாகியுள்ளது. இது உங்கள் ஆர்டரா, வேண்டுமா, அல்லது திருப்பி அனுப்ப வேண்டுமா?"),
 "refused_reason": (
  "The delivery was marked refused. Would you like another attempt, help switching to prepaid, or to return it?",
  "Delivery refused mark hui. Dobara attempt, prepaid switch, ya return chahiye?",
  "डिलीवरी अस्वीकार दर्ज हुई है। दोबारा प्रयास, प्रीपेड में बदलाव, या वापसी चाहिए?",
  "டெலிவரி மறுக்கப்பட்டதாக உள்ளது. மீண்டும் முயற்சி, முன்பணம் முறைக்கு மாற்றம், அல்லது திருப்பி அனுப்புதல் வேண்டுமா?"),
 "slot": (
  "Please choose a date: {dates}; and morning, afternoon or evening (IST).",
  "Date chunein: {dates}; aur morning, afternoon ya evening (IST).",
  "तारीख चुनें: {dates}; और सुबह, दोपहर या शाम (IST)।",
  "தேதி தேர்வு செய்யவும்: {dates}; காலை, மதியம் அல்லது மாலை (IST)."),
 "invalid_date": (
  "That date cannot be scheduled. Re-attempts are allowed from today through the next three days, excluding Sundays. {dates}",
  "Is date par attempt nahi ho sakta. Aaj se agle 3 din tak, Sunday chhodkar: {dates}",
  "उस तारीख पर प्रयास संभव नहीं है। आज से अगले तीन दिनों तक, रविवार को छोड़कर: {dates}",
  "அந்த தேதியில் முயற்சி செய்ய முடியாது. இன்று முதல் அடுத்த மூன்று நாட்கள் வரை, ஞாயிறு தவிர: {dates}"),
 "address": (
  "Please send: address line, city, six-digit pincode, landmark. You can use: line1=…; city=…; pincode=…; landmark=…",
  "Bhejein: address, city, 6-digit pincode, landmark. Format: line1=…; city=…; pincode=…; landmark=…",
  "पता, शहर, छह अंकों का पिनकोड और लैंडमार्क भेजें। प्रारूप: line1=…; city=…; pincode=…; landmark=…",
  "முகவரி, நகரம், ஆறு இலக்க அஞ்சல் குறியீடு, அடையாளம் அனுப்பவும். வடிவம்: line1=…; city=…; pincode=…; landmark=…"),
 "pincode": (
  "Please send a valid Indian six-digit pincode starting with 1–9.",
  "Sahi 6-digit Indian pincode bhejein, pehla digit 1–9 hona chahiye.",
  "कृपया सही छह अंकों का भारतीय पिनकोड भेजें, जो 1–9 से शुरू हो।",
  "1–9 இல் தொடங்கும் சரியான ஆறு இலக்க இந்திய அஞ்சல் குறியீட்டை அனுப்பவும்."),
 "unserviceable": (
  "This pincode is not serviceable. Please provide another address, or ask for a human. I have not changed your shipment.",
  "Yeh pincode serviceable nahi hai. Doosra address bhejein ya human agent maangein. Shipment change nahi kiya.",
  "इस पिनकोड पर सेवा उपलब्ध नहीं है। दूसरा पता भेजें या मानव सहायता माँगें। शिपमेंट नहीं बदला है।",
  "இந்த அஞ்சல் குறியீட்டிற்கு சேவை இல்லை. வேறு முகவரி அனுப்பவும் அல்லது மனித உதவி கேட்கவும். ஆர்டர் மாற்றப்படவில்லை."),
 "confirm": (
  "Please confirm: {summary}. Reply YES to apply, or send a correction. Nothing has been changed yet.",
  "Confirm karein: {summary}. Apply karne ke liye HAAN/YES, ya correction bhejein. Abhi kuch change nahi hua.",
  "कृपया पुष्टि करें: {summary}। लागू करने के लिए हाँ/YES लिखें, या सुधार भेजें। अभी कोई बदलाव नहीं हुआ है।",
  "உறுதிப்படுத்தவும்: {summary}. மாற்ற YES/ஆம் என அனுப்பவும் அல்லது திருத்தம் அனுப்பவும். இன்னும் எந்த மாற்றமும் செய்யப்படவில்லை."),
 "done": (
  "Confirmed in the transport system: {summary}. A scheduled attempt does not guarantee delivery. Thank you.",
  "Transport system mein confirm ho gaya: {summary}. Scheduled attempt delivery ki guarantee nahi hai. Dhanyavaad.",
  "परिवहन प्रणाली में पुष्टि हो गई: {summary}। निर्धारित प्रयास डिलीवरी की गारंटी नहीं है। धन्यवाद।",
  "போக்குவரத்து அமைப்பில் உறுதியானது: {summary}. திட்டமிட்ட முயற்சி டெலிவரி உத்தரவாதம் அல்ல. நன்றி."),
 "return_done": (
  "The return request is confirmed in the transport system. Thank you. I cannot promise a refund or discount.",
  "Return request transport system mein confirm hai. Dhanyavaad. Refund ya discount ka vaada nahi kar sakta.",
  "वापसी अनुरोध परिवहन प्रणाली में दर्ज है। धन्यवाद। रिफंड या छूट का वादा नहीं कर सकता।",
  "திருப்பி அனுப்பும் கோரிக்கை அமைப்பில் உறுதியாகியுள்ளது. நன்றி. பணத்திருப்பம் அல்லது தள்ளுபடி உறுதி அளிக்க முடியாது."),
 "stop": (
  "You have opted out. I will not send more automated messages.",
  "Aapne opt out kiya hai. Ab automated messages nahi bhejenge.",
  "आपने संदेश बंद कर दिए हैं। अब स्वचालित संदेश नहीं भेजे जाएँगे।",
  "நீங்கள் செய்திகளை நிறுத்தியுள்ளீர்கள். இனி தானியங்கி செய்திகள் அனுப்பப்படாது."),
 "abuse": (
  "I’ll close this chat now. Your order has not been cancelled. You can contact the support team if you need help.",
  "Main ab chat band kar raha hoon. Order cancel nahi hua hai. Madad ke liye support team se sampark karein.",
  "मैं अब यह चैट बंद कर रहा हूँ। आपका ऑर्डर रद्द नहीं किया गया है। सहायता के लिए सपोर्ट टीम से संपर्क करें।",
  "இந்த உரையாடலை முடிக்கிறேன். உங்கள் ஆர்டர் ரத்து செய்யப்படவில்லை. உதவிக்கு ஆதரவுக் குழுவைத் தொடர்பு கொள்ளலாம்."),
 "human": (
  "I’ve flagged this for an ops teammate. Automated replies are paused; a response time is not guaranteed.",
  "Ops team ke liye flag kiya hai. Automated replies pause hain; response time guarantee nahi hai.",
  "यह ऑप्स टीम को सौंप दिया गया है। स्वचालित जवाब रुके हैं; जवाब के समय की गारंटी नहीं है।",
  "இது செயல்பாட்டுக் குழுவிற்கு அனுப்பப்பட்டுள்ளது. தானியங்கி பதில்கள் நிறுத்தப்பட்டுள்ளன; பதில் நேரம் உறுதியில்லை."),
 "pending": (
  "I could not verify the transport-system update yet. It is queued for reconciliation; please do not assume the change is confirmed.",
  "Transport update abhi verify nahi hua. Reconciliation queue mein hai; change confirm mat samjhein.",
  "परिवहन प्रणाली का बदलाव अभी सत्यापित नहीं हुआ है। जाँच के लिए कतार में है; इसे पुष्टि न मानें।",
  "அமைப்பு மாற்றத்தை இன்னும் உறுதி செய்ய முடியவில்லை. சரிபார்ப்பு வரிசையில் உள்ளது; மாற்றம் உறுதியானதாகக் கருத வேண்டாம்."),
 "refund": (
  "I cannot promise refunds or discounts. I can help with a delivery date, address correction, prepaid mode, or a return request.",
  "Refund ya discount ka vaada nahi kar sakta. Delivery date, address, prepaid mode ya return mein madad kar sakta hoon.",
  "मैं रिफंड या छूट का वादा नहीं कर सकता। डिलीवरी तारीख, पता, प्रीपेड या वापसी अनुरोध में मदद कर सकता हूँ।",
  "பணத்திருப்பம் அல்லது தள்ளுபடி உறுதி அளிக்க முடியாது. டெலிவரி தேதி, முகவரி, முன்பணம் முறை அல்லது திருப்பி அனுப்ப உதவ முடியும்."),
 "prepaid": (
  "Switch payment mode to prepaid. This does not collect payment or confirm that you have paid; never send card details or an OTP here.",
  "Payment mode prepaid karein. Yeh payment collect ya paid confirm nahi karta; card details ya OTP yahan na bhejein.",
  "भुगतान विधि प्रीपेड करें। यह भुगतान नहीं लेता या भुगतान की पुष्टि नहीं करता; कार्ड विवरण या OTP यहाँ न भेजें।",
  "கட்டண முறையை முன்பணமாக மாற்றவும். இது பணம் பெறுவதோ செலுத்தியதை உறுதி செய்வதோ இல்லை; அட்டை விவரம் அல்லது OTP அனுப்ப வேண்டாம்."),
 "return": ("return shipment to sender", "shipment sender ko return", "शिपमेंट भेजने वाले को वापस", "ஆர்டரை அனுப்பியவருக்குத் திருப்பி அனுப்புதல்"),
 "reattempt": ("re-attempt on {date}, {slot} IST", "dobara attempt {date}, {slot} IST", "दोबारा प्रयास {date}, {slot} IST", "மீண்டும் முயற்சி {date}, {slot} IST"),
 "address_summary": ("address: {line1}; {city}; {pincode}; landmark: {landmark}", "address: {line1}; {city}; {pincode}; landmark: {landmark}", "पता: {line1}; {city}; {pincode}; लैंडमार्क: {landmark}", "முகவரி: {line1}; {city}; {pincode}; அடையாளம்: {landmark}"),
 "reminder": (
  "One reminder about your failed delivery: please reply if you need help. I will not send another reminder. STOP opts you out.",
  "Failed delivery ke liye ek reminder: madad chahiye toh reply karein. Aur reminder nahi bhejenge. STOP se opt out.",
  "असफल डिलीवरी के बारे में एक रिमाइंडर: मदद चाहिए तो जवाब दें। दोबारा रिमाइंडर नहीं भेजेंगे। बंद करने के लिए STOP।",
  "டெலிவரி குறித்து ஒரே நினைவூட்டல்: உதவி வேண்டுமெனில் பதிலளிக்கவும். மீண்டும் நினைவூட்ட மாட்டோம். நிறுத்த STOP அனுப்பவும்."),
 "clarify": (
  "I can help with a delivery date, address, prepaid mode or return. Please say which you need, or type HUMAN.",
  "Delivery date, address, prepaid ya return mein madad kar sakta hoon. Kya chahiye batayein ya HUMAN likhein.",
  "डिलीवरी तारीख, पता, प्रीपेड या वापसी में मदद कर सकता हूँ। बताइए क्या चाहिए, या HUMAN लिखें।",
  "டெலிவரி தேதி, முகவரி, முன்பணம் அல்லது திருப்பி அனுப்ப உதவ முடியும். வேண்டியதைச் சொல்லவும் அல்லது HUMAN அனுப்பவும்."),
 "correction": (
  "Okay, I have discarded that proposal. Please send the date, address or action you want instead.",
  "Theek hai, proposal hata diya. Sahi date, address ya action bhejein.",
  "ठीक है, वह प्रस्ताव हटा दिया गया है। सही तारीख, पता या कार्रवाई भेजें।",
  "சரி, அந்த முன்மொழிவு நீக்கப்பட்டது. வேண்டிய தேதி, முகவரி அல்லது செயலை அனுப்பவும்."),
}

LANGS = {"en": 0, "hinglish": 1, "hi": 2, "ta": 3}


def normal_language(value):
    return {"english": "en", "hindi": "hi", "tamil": "ta", "hi-en": "hinglish", "hi_latn": "hinglish"}.get(str(value).lower(), value) if value else "en"


def say(key, language, **values):
    return TEXT[key][LANGS.get(normal_language(language), 0)].format(**values)
