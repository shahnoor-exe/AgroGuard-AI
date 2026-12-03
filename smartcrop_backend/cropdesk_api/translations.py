"""Full 6-language dynamic backend localization (Zero-English leakage for kn/hi/ta/pa/bn)."""

import json
import re
from typing import Any, Dict, List, Optional

from .config import settings

_REF_TRANS_CACHE: Optional[Dict[str, Any]] = None


def _load_ref_translations() -> Dict[str, Any]:
    global _REF_TRANS_CACHE
    if _REF_TRANS_CACHE is None:
        path = settings.corpus_dir / "icar_sau_translations.json"
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                _REF_TRANS_CACHE = json.load(f)
        else:
            _REF_TRANS_CACHE = {}
    return _REF_TRANS_CACHE


CROP_NAMES = {
    "tomato": {"hi": "टमाटर", "kn": "ಟೊಮ್ಯಾಟೊ", "ta": "தக்காளி", "pa": "ਟਮਾਟਰ", "bn": "টমেটো"},
    "potato": {"hi": "आलू", "kn": "ಆಲೂಗಡ್ಡೆ", "ta": "உருளைக்கிழங்கு", "pa": "ਆਲੂ", "bn": "আলু"},
    "rice": {"hi": "धान", "kn": "ಭತ್ತ", "ta": "நெல்", "pa": "ਝੋਨਾ", "bn": "ধান"},
    "rice (paddy)": {"hi": "धान (चावल)", "kn": "ಭತ್ತ", "ta": "நெல்", "pa": "ਝੋਨਾ", "bn": "ধান"},
    "wheat": {"hi": "गेहूँ", "kn": "ಗೋಧಿ", "ta": "கோதுமை", "pa": "ਕਣਕ", "bn": "গম"},
    "maize": {"hi": "मक्का", "kn": "ಮೆಕ್ಕೆಜೋಳ", "ta": "மக்காச்சோளம்", "pa": "ਮੱਕੀ", "bn": "ভুট্টা"},
    "chilli": {"hi": "मिर्च", "kn": "ಮೆಣಸಿನಕಾಯಿ", "ta": "மிளகாய்", "pa": "ਮਿਰਚ", "bn": "মরিচ"},
    "grape": {"hi": "अंगूर", "kn": "ದ್ರಾಕ್ಷಿ", "ta": "திராட்சை", "pa": "ਅੰਗੂਰ", "bn": "আঙুর"},
    "cotton": {"hi": "कपास", "kn": "ಹತ್ತಿ", "ta": "பருத்தி", "pa": "ਨਰਮਾ", "bn": "তুলা"},
    "mustard": {"hi": "सरसों", "kn": "ಸಾಸಿವೆ", "ta": "கடுகு", "pa": "ਸਰ੍ਹੋਂ", "bn": "সরিষা"},
    "groundnut": {"hi": "मूंगफली", "kn": "ಕಡಲೆಕಾಯಿ", "ta": "நிலக்கடலை", "pa": "ਮੂੰਗਫਲੀ", "bn": "চিনাবাদাম"},
    "tur (pigeon pea)": {"hi": "अरहर (तूर)", "kn": "ತೊಗರಿ", "ta": "துவரை", "pa": "ਅਰਹਰ", "bn": "অড়হর"},
    "chana (chickpea)": {"hi": "चना", "kn": "ಕಡಲೆ", "ta": "கொண்டைக்கடலை", "pa": "ਛੋਲੇ", "bn": "ছোলা"},
    "other": {"hi": "अन्य", "kn": "ಇತರೆ", "ta": "மற்றவை", "pa": "ਹੋਰ", "bn": "অন্যান্য"},
    "unknown": {"hi": "अज्ञात", "kn": "ತಿಳಿದಿಲ್ಲ", "ta": "தெரியாதது", "pa": "ਅਣਜਾਣ", "bn": "অজানা"},
}

STAGE_NAMES = {
    "Seedling / Early Vegetative": {"hi": "पौध / प्रारंभिक वानस्पतिक अवस्था", "kn": "ಸಸಿ / ಆರಂಭಿಕ ಬೆಳವಣಿಗೆ", "ta": "நாற்று / ஆரம்ப வளர்ச்சி", "pa": "ਪੌਦ / ਸ਼ੁਰੂਆਤੀ ਵਿਕਾਸ", "bn": "চারা / প্রাথমিক বৃদ্ধি"},
    "Seedling": {"hi": "पौध अवस्था", "kn": "ಸಸಿ ಹಂತ", "ta": "நாற்று நிலை", "pa": "ਪੌਦ ਪੜਾਅ", "bn": "চারা পর্যায়"},
    "Vegetative": {"hi": "वानस्पतिक अवस्था", "kn": "ಬೆಳವಣಿಗೆ ಹಂತ", "ta": "வளர்ச்சி நிலை", "pa": "ਵਿਕਾਸ ਪੜਾਅ", "bn": "বৃদ্ধির পর্যায়"},
    "Vegetative / Tillering": {"hi": "वानस्पतिक / कल्ले निकलना", "kn": "ಬೆಳವಣಿಗೆ / ಕವಲು ಹಂತ", "ta": "வளர்ச்சி / தூர் கட்டும் நிலை", "pa": "ਵਿਕਾਸ / ਸ਼ਾਖਾਵਾਂ ਪੜਾਅ", "bn": "বৃদ্ধি / কুশি পর্যায়"},
    "Booting": {"hi": "गभोट अवस्था", "kn": "ಗರ್ಭಾವಸ್ಥೆ (ಬೂಟಿಂಗ್) ಹಂತ", "ta": "கதிர் உருவாகும் நிலை", "pa": "ਗੋਭ ਪੜਾਅ", "bn": "থোড় পর্যায়"},
    "Tuber Initiation": {"hi": "कंद निर्माण अवस्था", "kn": "ಗೆಡ್ಡೆ ಕಟ್ಟುವ ಹಂತ", "ta": "கிழங்கு உருவாகும் நிலை", "pa": "ਗੰਢ ਬਣਨ ਪੜਾਅ", "bn": "কন্দ গঠন পর্যায়"},
    "Flowering": {"hi": "पुष्पन अवस्था", "kn": "ಹೂವು ಬಿಡುವ ಹಂತ", "ta": "பூக்கும் நிலை", "pa": "ਫੁੱਲ ਆਉਣ ਪੜਾਅ", "bn": "ফুল ফোটার পর্যায়"},
    "Flowering / Fruiting": {"hi": "पुष्पन / फलन अवस्था", "kn": "ಹೂವು / ಕಾಯಿ ಹಂತ", "ta": "பூக்கும் / காய் நிலை", "pa": "ਫੁੱਲ / ਫਲ ਪੜਾਅ", "bn": "ফুল ও ফলন পর্যায়"},
    "Flowering / Early Fruiting": {"hi": "फूल आना / प्रारंभिक फलन", "kn": "ಹೂವು / ಆರಂಭಿಕ ಕಾಯಿ ಹಂತ", "ta": "பூக்கும் / ஆரம்ப காய் நிலை", "pa": "ਫੁੱਲ / ਸ਼ੁਰੂਆਤੀ ਫਲ ਪੜਾਅ", "bn": "ফুল ও প্রাথমিক ফলন পর্যায়"},
    "Fruiting": {"hi": "फलन अवस्था", "kn": "ಕಾಯಿ ಬಿಡುವ ಹಂತ", "ta": "காய் பிடிக்கும் நிலை", "pa": "ਫਲ ਆਉਣ ਪੜਾਅ", "bn": "ফল ধারণের পর্যায়"},
    "Berry Development": {"hi": "दाना विकास अवस्था", "kn": "ಹಣ್ಣು ಬೆಳವಣಿಗೆ ಹಂತ", "ta": "பழ வளர்ச்சி நிலை", "pa": "ਦਾਣਾ ਵਿਕਾਸ ਪੜਾਅ", "bn": "ফল বৃদ্ধির পর্যায়"},
    "Fruiting / Maturity": {"hi": "फलन / परिपक्वता अवस्था", "kn": "ಕಾಯಿ / ಪಕ್ವತಾ ಹಂತ", "ta": "காய் / முதிர்ச்சி நிலை", "pa": "ਫਲ / ਪੱਕਣ ਪੜਾਅ", "bn": "ফলন ও পরিপক্কতা পর্যায়"},
    "Maturity": {"hi": "परिपक्वता अवस्था", "kn": "ಪಕ್ವತಾ ಹಂತ", "ta": "முதிர்ச்சி நிலை", "pa": "ਪੱਕਣ ਪੜਾਅ", "bn": "পরিপক্কতা পর্যায়"},
    "Unspecified": {"hi": "अनिर्दिष्ट", "kn": "ನಿರ್ದಿಷ್ಟಪಡಿಸಿಲ್ಲ", "ta": "குறிப்பிடப்படாதது", "pa": "ਅਣ-ਨਿਰਧਾਰਤ", "bn": "অনির্দিষ্ট"},
}
_STAGE_NAMES_CI = {k.lower(): v for k, v in STAGE_NAMES.items()}

WEATHER_LABELS = {
    "heavy rainfall / prolonged leaf wetness": {"hi": "भारी वर्षा / पत्तियों पर लंबे समय तक नमी", "kn": "ಭಾರೀ ಮಳೆ / ಎಲೆಗಳ ಮೇಲೆ ದೀರ್ಘ ತೇವಾಂಶ", "ta": "கனமழை / நீண்ட ஈரப்பதம்", "pa": "ਭਾਰੀ ਮੀਂਹ / ਪੱਤਿਆਂ ਤੇ ਨਮੀ", "bn": "ভারী বৃষ্টি / পাতায় দীর্ঘ আর্দ্রতা"},
    "high humidity": {"hi": "अधिक आर्द्रता", "kn": "ಅಧಿಕ ತೇವಾಂಶ", "ta": "அதிக ஈரப்பதம்", "pa": "ਵੱਧ ਨਮੀ", "bn": "উচ্চ আর্দ্রতা"},
    "hot and dry conditions": {"hi": "गर्म और शुष्क मौसम", "kn": "ಬಿಸಿ ಮತ್ತು ಒಣ ಹವಾಮಾನ", "ta": "வறண்ட வெப்ப நிலை", "pa": "ਗਰਮ ਅਤੇ ਖੁਸ਼ਕ ਮੌਸਮ", "bn": "শুষ্ক ও গরম আবহাওয়া"},
    "Heavy rainfall last week": {"hi": "पिछले सप्ताह भारी बारिश", "kn": "ಕಳೆದ ವಾರ ಭಾರೀ ಮಳೆ", "ta": "கடந்த வாரம் கனமழை", "pa": "ਪਿਛਲੇ ਹਫ਼ਤੇ ਭਾਰੀ ਮੀਂਹ", "bn": "গত সপ্তাহে ভারী বৃষ্টিপাত"},
    "Follow-up recovery check": {"hi": "अनुवर्ती सुधार जांच", "kn": "ಚೇತರಿಕೆ ಅನುಸರಣಾ ಪರಿಶೀಲನೆ", "ta": "மீட்பு தொடர் ஆய்வு", "pa": "ਸੁਧਾਰ ਜਾਂਚ", "bn": "সুস্থতা ফলো-আপ"},
    "High humidity and morning dew": {"hi": "अधिक आर्द्रता और सुबह की ओस", "kn": "ಅಧಿಕ ತೇವಾಂಶ ಮತ್ತು ಬೆಳಗಿನ ಇಬ್ಬನಿ", "ta": "அதிக ஈரப்பதம் மற்றும் காலைப் பனி", "pa": "ਵੱਧ ਨਮੀ ਅਤੇ ਸਵੇਰ ਦੀ ਤ੍ਰੇਲ", "bn": "উচ্চ আর্দ্রতা ও সকালের শিশির"},
    "Cool humid winter morning dew": {"hi": "ठंडी नम सर्दी और सुबह की ओस", "kn": "ತಂಪಾದ ತೇವಾಂಶ ಮತ್ತು ಬೆಳಗಿನ ಇಬ್ಬನಿ", "ta": "குளிர்ந்த ஈரமான காலைப் பனி", "pa": "ਠੰਡੀ ਨਮੀ ਅਤੇ ਸਵੇਰ ਦੀ ਤ੍ਰੇਲ", "bn": "ঠান্ডা আর্দ্র সকালের শিশির"},
    "Heavy rainfall and cloudy weather": {"hi": "भारी बारिश और बादल छाया मौसम", "kn": "ಭಾರೀ ಮಳೆ ಮತ್ತು ಮೋಡ ಕವಿದ ವಾತಾವರಣ", "ta": "கனமழை மற்றும் மேகமூட்டமான வானிலை", "pa": "ਭਾਰੀ ਮੀਂਹ ਅਤੇ ਬੱਦਲਵਾਈ ਵਾਲਾ ਮੌਸਮ", "bn": "ভারী বৃষ্টি ও মেঘলা আবহাওয়া"},
    "Splashing rain and humid weather": {"hi": "छींटों वाली बारिश और उमस भरा मौसम", "kn": "ಮಳೆ ಹನಿ ಸಿಂಪಡಣೆ ಮತ್ತು ತೇವಾಂಶ", "ta": "தெறிக்கும் மழை மற்றும் ஈரப்பதமான வானிலை", "pa": "ਛਿੱਟਿਆਂ ਵਾਲਾ ਮੀਂਹ ਅਤੇ ਨਮੀ ਵਾਲਾ ਮੌਸਮ", "bn": "ছিটা বৃষ্টি ও আর্দ্র আবহাওয়া"},
    "Warm humid cloudy weather": {"hi": "गर्म, उमस और बादल छाया मौसम", "kn": "ಬೆಚ್ಚಗಿನ ತೇವಾಂಶ ಮತ್ತು ಮೋಡ ಕವಿದ ಹವಾಮಾನ", "ta": "வெப்பமான ஈரப்பத மேகமூட்டம்", "pa": "ਗਰਮ ਅਤੇ ਨਮੀ ਵਾਲਾ ਬੱਦਲਵਾਈ ਮੌਸਮ", "bn": "উষ্ণ আর্দ্র মেঘলা আবহাওয়া"},
}
_WEATHER_LABELS_CI = {k.lower(): v for k, v in WEATHER_LABELS.items()}

UNCERTAINTY_NOTES = {
    "en": "Image features alone cannot distinguish between fungal leaf blights and bacterial spots without field & weather context.",
    "hi": "केवल तस्वीर के आधार पर फफूंद झुलसा और जीवाणु धब्बे में अंतर नहीं किया जा सकता; खेत व मौसम का संदर्भ आवश्यक है।",
    "kn": "ಕ್ಷೇತ್ರ ಮತ್ತು ಹವಾಮಾನದ ಮಾಹಿತಿ ಇಲ್ಲದೆ ಕೇವಲ ಚಿತ್ರದಿಂದಲೇ ಶಿಲೀಂಧ್ರ ಮತ್ತು ಬ್ಯಾಕ್ಟೀರಿಯಾ ರೋಗಗಳನ್ನು ಬೇರ್ಪಡಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ.",
    "ta": "வயல் மற்றும் வானிலை தகவல் இன்றி படத்தை மட்டும் வைத்து பூஞ்சை மற்றும் பாக்டீரியா நோய்களைப் பிரிக்க முடியாது.",
    "pa": "ਖੇਤ ਅਤੇ ਮੌਸਮ ਦੇ ਵੇਰਵੇ ਤੋਂ ਬਿਨਾਂ ਕੇਵਲ ਤਸਵੀਰ ਤੋਂ ਉੱਲੀ ਅਤੇ ਜੀਵਾਣੂ ਰੋਗਾਂ ਵਿੱਚ ਫ਼ਰਕ ਨਹੀਂ ਕੀਤਾ ਜਾ ਸਕਦਾ।",
    "bn": "মাঠ ও আবহাওয়ার তথ্য ছাড়া কেবল ছবি দেখে ছত্রাক ও ব্যাকটেরিয়ার রোগ আলাদা করা যায় না।",
}

ASSISTANT_QUESTIONS = {
    "ask_crop_age": {
        "en": "How many days ago was this crop planted or transplanted?",
        "hi": "यह फसल कितने दिन पहले बोई या रोपी गई थी?",
        "kn": "ಈ ಬೆಳೆಯನ್ನು ಎಷ್ಟು ದಿನಗಳ ಹಿಂದೆ ನಾಟಿ ಅಥವಾ ಬಿತ್ತನೆ ಮಾಡಲಾಗಿದೆ?",
        "ta": "இந்தப் பயிர் எத்தனை நாட்களுக்கு முன்பு நடவு செய்யப்பட்டது?",
        "pa": "ਇਹ ਫਸਲ ਕਿੰਨੇ ਦਿਨ ਪਹਿਲਾਂ ਬੀਜੀ ਜਾਂ ਲਗਾਈ ਗਈ ਸੀ?",
        "bn": "এই ফসল কত দিন আগে রোপণ বা বপন করা হয়েছিল?",
    },
    "ask_weather_rain": {
        "en": "Did your field receive rain, fog, or heavy morning dew in the last 7 days?",
        "hi": "क्या पिछले ७ दिनों में आपके खेत में बारिश, कोहरा या अधिक ओस पड़ी है?",
        "kn": "ಕಳೆದ ೭ ದಿನಗಳಲ್ಲಿ ನಿಮ್ಮ ಹೊಲದಲ್ಲಿ ಮಳೆ, ಮಂಜು ಅಥವಾ ಅಧಿಕ ಇಬ್ಬನಿ ಬಿದ್ದಿದೆಯೇ?",
        "ta": "கடந்த 7 நாட்களில் வயலில் மழை, பனி அல்லது அதிக ஈரப்பதம் இருந்ததா?",
        "pa": "ਕੀ ਪਿਛਲੇ 7 ਦਿਨਾਂ ਵਿੱਚ ਖੇਤ ਵਿੱਚ ਮੀਂਹ, ਧੁੰਦ ਜਾਂ ਭਾਰੀ ਤ੍ਰੇਲ ਪਈ ਹੈ?",
        "bn": "গত ৭ দিনে আপনার জমিতে বৃষ্টি, কুয়াশা বা ভারী শিশির পড়েছে কি?",
    },
    "ask_leaf_underside": {
        "en": "Do you notice any white cottony mold, powdery coating, or tiny insects on the underside of leaves?",
        "hi": "क्या पत्तियों की निचली सतह पर सफेद रुई जैसी फफूंद, पाउडर या छोटे कीड़े दिख रहे हैं?",
        "kn": "ಎಲೆಯ ಕೆಳಭಾಗದಲ್ಲಿ ಬಿಳಿ ಬೂಷ್ಟು, ಪುಡಿ ಅಥವಾ ಸಣ್ಣ ಕೀಟಗಳು ಕಾಣಿಸುತ್ತಿವೆಯೇ?",
        "ta": "இலைகளின் அடிப்பகுதியில் வெள்ளை பூஞ்சை, தூள் அல்லது சிறிய பூச்சிகள் உள்ளனவா?",
        "pa": "ਕੀ ਪੱਤਿਆਂ ਦੇ ਹੇਠਲੇ ਪਾਸੇ ਚਿੱਟੀ ਉੱਲੀ, ਪਾਊਡਰ ਜਾਂ ਛੋਟੇ ਕੀੜੇ ਦਿਖਾਈ ਦਿੰਦੇ ਹਨ?",
        "bn": "পাতার নিচের দিকে সাদা তুলার মতো ছত্রাক, গুঁড়া বা ছোট পোকা দেখা যাচ্ছে কি?",
    },
    "ask_irrigation": {
        "en": "Are you using drip/furrow irrigation or overhead sprinkler watering?",
        "hi": "क्या आप ड्रिप/नाली सिंचाई कर रहे हैं या ऊपर से फव्वारा सिंचाई कर रहे हैं?",
        "kn": "ನೀವು ಹನಿ/ಕಾಲುವೆ ನೀರಾವರಿ ಅಥವಾ ಮೇಲಿನಿಂದ ಸ್ಪ್ರಿಂಕ್ಲರ್ ನೀರಾವರಿ ಬಳಸುತ್ತಿದ್ದೀರಾ?",
        "ta": "நீங்கள் சொட்டு நீர்ப்பாசனம் அல்லது தெளிப்பு நீர்ப்பாசனம் பயன்படுத்துகிறீர்களா?",
        "pa": "ਕੀ ਤੁਸੀਂ ਤੁਪਕਾ/ਖਾਲ ਸਿੰਚਾਈ ਵਰਤ ਰਹੇ ਹੋ ਜਾਂ ਫੁਹਾਰਾ ਸਿੰਚਾਈ?",
        "bn": "আপনি কি ড্রিপ/নালা সেচ নাকি উপরের স্প্রিংকলার সেচ ব্যবহার করছেন?",
    },
    "ask_confirm_crop": {
        "en": "Please confirm the crop name (e.g., Potato, Tomato, Rice, Wheat, Maize, Chilli, or Grape).",
        "hi": "कृपया फसल का नाम पुष्टि करें (जैसे आलू, टमाटर, धान, गेहूँ, मक्का, मिर्च या अंगूर)।",
        "kn": "ದಯವಿಟ್ಟು ಬೆಳೆಯ ಹೆಸರನ್ನು ದೃಢಪಡಿಸಿ (ಉದಾ. ಆಲೂಗಡ್ಡೆ, ಟೊಮ್ಯಾಟೊ, ಭತ್ತ, ಗೋಧಿ, ಮೆಕ್ಕೆಜೋಳ, ಮೆಣಸಿನಕಾಯಿ ಅಥವಾ ದ್ರಾಕ್ಷಿ).",
        "ta": "பயிரின் பெயரை உறுதிப்படுத்தவும் (எ.கா. உருளைக்கிழங்கு, தக்காளி, நெல், கோதுமை, மக்காச்சோளம், மிளகாய் அல்லது திராட்சை).",
        "pa": "ਕਿਰਪਾ ਕਰਕੇ ਫਸਲ ਦੇ ਨਾਮ ਦੀ ਪੁਸ਼ਟੀ ਕਰੋ (ਜਿਵੇਂ ਆਲੂ, ਟਮਾਟਰ, ਝੋਨਾ, ਕਣਕ, ਮੱਕੀ, ਮਿਰਚ ਜਾਂ ਅੰਗੂਰ)।",
        "bn": "অনুগ্রহ করে ফসলের নাম নিশ্চিত করুন (যেমন আলু, টমেটো, ধান, গম, ভুট্টা, মরিচ বা আঙুর)।",
    },
}

ESCALATION_LABELS = {
    "IMAGE_BLURRY": {"en": "Blurry image detected — sharper daylight photo needed", "hi": "तस्वीर धुंधली है — दिन की रोशनी में स्पष्ट फोटो आवश्यक", "kn": "ಚಿತ್ರ ಮಸುಕಾಗಿದೆ — ಹಗಲು ಬೆಳಕಿನಲ್ಲಿ ಸ್ಪಷ್ಟ ಫೋಟೋ ಅಗತ್ಯ", "ta": "படம் மங்கலாக உள்ளது — தெளிவான படம் தேவை", "pa": "ਤਸਵੀਰ ਧੁੰਦਲੀ ਹੈ — ਸਾਫ਼ ਫੋਟੋ ਲੋੜੀਂਦੀ ਹੈ", "bn": "ছবি ঝাপসা — দিনের আলোতে পরিষ্কার ছবি প্রয়োজন"},
    "IMAGE_POOR_LIGHTING": {"en": "Poor lighting / overexposed image", "hi": "खराब रोशनी / अत्यधिक चमक वाली तस्वीर", "kn": "ಕಳಪೆ ಬೆಳಕು / ಅತಿಯಾದ ಪ್ರಕಾಶದ ಚಿತ್ರ", "ta": "மோசமான வெளிச்சம்", "pa": "ਘੱਟ ਜਾਂ ਵੱਧ ਰੌਸ਼ਨੀ ਵਾਲੀ ਤਸਵੀਰ", "bn": "আলো কম বা অতিরিক্ত উজ্জ্বল ছবি"},
    "NON_PLANT_OR_LOW_FOLIAGE": {"en": "Insufficient plant foliage visible in image", "hi": "तस्वीर में पौधे की पत्तियां स्पष्ट नहीं दिख रहीं", "kn": "ಚಿತ್ರದಲ್ಲಿ ಸಸ್ಯದ ಎಲೆಗಳು ಸ್ಪಷ್ಟವಾಗಿ ಕಾಣಿಸುತ್ತಿಲ್ಲ", "ta": "படத்தில் இலைகள் தெளிவாகத் தெரியவில்லை", "pa": "ਤਸਵੀਰ ਵਿੱਚ ਪੱਤੇ ਸਪਸ਼ਟ ਨਹੀਂ ਦਿਖ ਰਹੇ", "bn": "ছবিতে গাছের পাতা স্পষ্ট নয়"},
    "LOW_CONFIDENCE": {"en": "Low diagnostic confidence — expert review required", "hi": "निदान विश्वसनीयता कम — विशेषज्ञ समीक्षा आवश्यक", "kn": "ಕಡಿಮೆ ವಿಶ್ವಾಸಾರ್ಹತೆ — ತಜ್ಞರ ಪರಿಶೀಲನೆ ಅಗತ್ಯ", "ta": "குறைந்த நம்பகத்தன்மை — நிபுணர் ஆய்வு தேவை", "pa": "ਘੱਟ ਭਰੋਸਾ — ਮਾਹਰ ਜਾਂਚ ਲੋੜੀਂਦੀ ਹੈ", "bn": "কম নির্ভরযোগ্যতা — বিশেষজ্ঞ পর্যালোচনা প্রয়োজন"},
    "CONFLICTING_OR_AMBIGUOUS_CAUSES": {"en": "Multiple closely matching causes — Extension Officer review required", "hi": "कई समान संभावित कारण — विस्तार अधिकारी समीक्षा आवश्यक", "kn": "ಒಂದೇ ರೀತಿಯ ಹಲವು ಕಾರಣಗಳು — ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆ ಅಗತ್ಯ", "ta": "பல ஒத்த காரணங்கள் — அதிகாரி ஆய்வு தேவை", "pa": "ਇੱਕੋ ਜਿਹੇ ਕਈ ਕਾਰਨ — ਅਧਿਕਾਰੀ ਜਾਂਚ ਲੋੜੀਂਦੀ ਹੈ", "bn": "একাধিক কাছাকাছি কারণ — কর্মকর্তা পর্যালোচনা প্রয়োজন"},
}

USER_LOCATIONS = {
    "Kolar, Karnataka": {"hi": "कोलार, कर्नाटक", "kn": "ಕೋಲಾರ, ಕರ್ನಾಟಕ", "ta": "கோலார், கர்நாடகா", "pa": "ਕੋਲਾਰ, ਕਰਨਾਟਕ", "bn": "কোলার, কর্ণাটক"},
    "UAS Bengaluru KVK": {"hi": "कृषि विज्ञान केंद्र, बेंगलुरु", "kn": "ಕೃಷಿ ವಿಜ್ಞಾನ ಕೇಂದ್ರ, ಬೆಂಗಳೂರು", "ta": "வேளாண் அறிவியல் மையம், பெங்களூரு", "pa": "ਕ੍ਰਿਸ਼ੀ ਵਿਗਿਆਨ ਕੇਂਦਰ, ਬੈਂਗਲੁਰੂ", "bn": "কৃষি বিজ্ঞান কেন্দ্র, বেঙ্গালুরু"},
    "Mandya KVK Cluster": {"hi": "मंड्या केवीके क्लस्टर", "kn": "ಮಂಡ್ಯ ಕೆವಿಕೆ ಕ್ಲಸ್ಟರ್", "ta": "மாண்டியா கேவிகே குழு", "pa": "ਮੰਡਿਆ ਕੇਵੀਕੇ ਕਲੱਸਟਰ", "bn": "মান্ডিয়া কেভিকে ক্লাস্টার"},
    "ICAR-IIHR Bengaluru": {"hi": "भा.कृ.अनु.प.-आई.आई.एच.आर. बेंगलुरु", "kn": "ಭಾ.ಕೃ.ಸಂ.ಪ.-ಐ.ಐ.ಹೆಚ್.ಆರ್. ಬೆಂಗಳೂರು", "ta": "ஐ.சி.ஏ.ஆர்-ஐ.ஐ.எச்.ஆர் பெங்களூரு", "pa": "ਆਈ.ਸੀ.ਏ.ਆਰ.-ਆਈ.ਆਈ.ਐਚ.ਆਰ. ਬੈਂਗਲੁਰੂ", "bn": "আইসিএআর-আইআইএইচআর বেঙ্গালুরু"},
    "ICAR Regional Station": {"hi": "भा.कृ.अनु.प. क्षेत्रीय केंद्र", "kn": "ಭಾ.ಕೃ.ಸಂ.ಪ. ಪ್ರಾದೇಶಿಕ ಕೇಂದ್ರ", "ta": "ஐ.சி.ஏ.ஆர் மண்டல நிலையம்", "pa": "ਆਈ.ਸੀ.ਏ.ਆਰ. ਖੇਤਰੀ ਕੇਂਦਰ", "bn": "আইসিএআর আঞ্চলিক কেন্দ্র"},
    "State Agriculture Directorate": {"hi": "राज्य कृषि निदेशालय", "kn": "ರಾಜ್ಯ ಕೃಷಿ ನಿರ್ದೇಶನಾಲಯ", "ta": "மாநில வேளாண் இயக்குநரகம்", "pa": "ਰਾਜ ਖੇਤੀਬਾੜੀ ਡਾਇਰੈਕਟੋਰੇਟ", "bn": "রাজ্য কৃষি অধিদপ্তর"},
    "Ravi Kumar (Farmer)": {"hi": "रवि कुमार (किसान)", "kn": "ರವಿಕುಮಾರ್ (ರೈತ)", "ta": "ரவி குமார் (விவசாயி)", "pa": "ਰਵੀ ਕੁਮਾਰ (ਕਿਸਾਨ)", "bn": "রবি কুমার (কৃষক)"},
    "Lakshmi Devi (Field Coordinator)": {"hi": "लक्ष्मी देवी (क्षेत्र समन्वयक)", "kn": "ಲಕ್ಷ್ಮಿ ದೇವಿ (ಕ್ಷೇತ್ರ ಸಂಯೋಜಕರು)", "ta": "லட்சுமி தேவி (கள ஒருங்கிணைப்பாளர்)", "pa": "ਲਕਸ਼ਮੀ ਦੇਵੀ (ਖੇਤਰੀ ਕੋਆਰਡੀਨੇਟਰ)", "bn": "লক্ষ্মী দেবী (মাঠ সমন্বয়ক)"},
    "Dr. Meera Rao (Extension Officer)": {"hi": "डॉ. मीरा राव (विस्तार अधिकारी)", "kn": "ಡಾ. ಮೀರಾ ರಾವ್ (ವಿಸ್ತರಣಾ ಅಧಿಕಾರಿ)", "ta": "டாக்டர் மீரா ராவ் (விரிவாக்க அதிகாரி)", "pa": "ਡਾ. ਮੀਰਾ ਰਾਓ (ਵਿਸਥਾਰ ਅਧਿਕਾਰੀ)", "bn": "ডা. মীরা রাও (সম্প্রসারণ কর্মকর্তা)"},
    "Dr. Rajesh Sharma (Agronomist)": {"hi": "डॉ. राजेश शर्मा (कृषि वैज्ञानिक)", "kn": "ಡಾ. ರಾಜೇಶ್ ಶರ್ಮಾ (ಕೃಷಿ ತಜ್ಞರು)", "ta": "டாக்டர் ராஜேஷ் சர்மா (வேளாண் வல்லுநர்)", "pa": "ਡਾ. ਰਾਜੇਸ਼ ਸ਼ਰਮਾ (ਖੇਤੀਬਾੜੀ ਮਾਹਿਰ)", "bn": "ডা. রাজেশ শর্মা (কৃষিবিজ্ঞানী)"},
    "Dr. Kavita Nair (KVK Scientist)": {"hi": "डॉ. कविता नायर (केवीके वैज्ञानिक)", "kn": "ಡಾ. ಕವಿತಾ ನಾಯರ್ (ಕೆವಿಕೆ ವಿಜ್ಞಾನಿ)", "ta": "டாக்டர் கவிதா நாயர் (கேவிகே விஞ்ஞானி)", "pa": "ਡਾ. ਕਵਿਤਾ ਨਾਇਰ (ਕੇਵੀਕੇ ਵਿਗਿਆਨੀ)", "bn": "ডা. কবিতা নায়ার (কেভিকে বিজ্ঞানী)"},
    "Suresh Verma (System Admin)": {"hi": "सुरेश वर्मा (सिस्टम एडमिन)", "kn": "ಸುರೇಶ್ ವರ್ಮಾ (ಸಿಸ್ಟಮ್ ನಿರ್ವಾಹಕ)", "ta": "சுரேஷ் வர்மா (கணினி நிர்வாகி)", "pa": "ਸੁਰੇਸ਼ ਵਰਮਾ (ਸਿਸਟਮ ਐਡਮਿਨ)", "bn": "সুরেশ বর্মা (সিস্টেম অ্যাডমিন)"},
}

ROLE_NAMES = {
    "farmer": {"en": "Farmer", "hi": "किसान", "kn": "ರೈತ", "ta": "விவசாயி", "pa": "ਕਿਸਾਨ", "bn": "কৃষক"},
    "field_coordinator": {"en": "Field Coordinator", "hi": "क्षेत्र समन्वयक", "kn": "ಕ್ಷೇತ್ರ ಸಂಯೋಜಕರು", "ta": "கள ஒருங்கிணைப்பாளர்", "pa": "ਖੇਤਰੀ ਕੋਆਰਡੀਨੇਟਰ", "bn": "মাঠ সমন্বয়ক"},
    "officer": {"en": "Extension Officer", "hi": "विस्तार अधिकारी", "kn": "ವಿಸ್ತರಣಾ ಅಧಿಕಾರಿ", "ta": "விரிவாக்க அதிகாரி", "pa": "ਵਿਸਥਾਰ ਅਧਿਕਾਰੀ", "bn": "সম্প্রসারণ কর্মকর্তা"},
    "agronomist": {"en": "Agronomist", "hi": "कृषि वैज्ञानिक", "kn": "ಕೃಷಿ ತಜ್ಞರು", "ta": "வேளாண் வல்லுநர்", "pa": "ਖੇਤੀਬਾੜੀ ਮਾਹਿਰ", "bn": "কৃষিবিজ্ঞানী"},
    "scientist": {"en": "KVK Scientist", "hi": "केवीके वैज्ञानिक", "kn": "ಕೆವಿಕೆ ವಿಜ್ಞಾನಿ", "ta": "கேவிகே விஞ்ஞானி", "pa": "ਕੇਵੀਕੇ ਵਿਗਿਆਨੀ", "bn": "কেভিকে বিজ্ঞানী"},
    "admin": {"en": "System Admin", "hi": "सिस्टम एडमिन", "kn": "ಸಿಸ್ಟಮ್ ನಿರ್ವಾಹಕ", "ta": "கணினி நிர்வாகி", "pa": "ਸਿਸਟਮ ਐਡਮਿਨ", "bn": "সিস্টেম অ্যাডমিন"},
}


def translate_role(role: Optional[str], lang: str) -> str:
    if not role:
        return ""
    return ROLE_NAMES.get(role, {}).get(lang, ROLE_NAMES.get(role, {}).get("en", role))

STATES_TRANS = {
    "Karnataka": {"hi": "कर्नाटक", "kn": "ಕರ್ನಾಟಕ", "ta": "கர்நாடகா", "pa": "ਕਰਨਾਟਕ", "bn": "কর্ণাটক"},
    "Punjab": {"hi": "पंजाब", "kn": "ಪಂಜಾಬ್", "ta": "பஞ்சாப்", "pa": "ਪੰਜਾਬ", "bn": "পাঞ্জাব"},
}

MANDI_TRANS = {
    "Belgaum": {"hi": "बेलगाम", "kn": "ಬೆಳಗಾವಿ", "ta": "பெல்காம்", "pa": "ਬੇਲਗਾਮ", "bn": "বেলগাম"},
    "Hubli": {"hi": "हुबली", "kn": "ಹುಬ್ಬಳ್ಳಿ", "ta": "ஹுப்பள்ளி", "pa": "ਹੁਬਲੀ", "bn": "হুবলি"},
    "Mysuru": {"hi": "मैसूर", "kn": "ಮೈಸೂರು", "ta": "மைசூரு", "pa": "ਮੈਸੂਰ", "bn": "মাইসুরু"},
    "Bengaluru": {"hi": "बेंगलुरु", "kn": "ಬೆಂಗಳೂರು", "ta": "பெங்களூரு", "pa": "ਬੈਂਗਲੁਰੂ", "bn": "বেঙ্গালুরু"},
}


def translate_crop(crop: Optional[str], lang: str) -> str:
    if not crop:
        return crop or ""
    if lang == "en":
        return crop
    return CROP_NAMES.get(crop.strip().lower(), {}).get(lang, crop)


def translate_stage(stage: Optional[str], lang: str) -> str:
    if not stage or lang == "en":
        return stage or ""
    return _STAGE_NAMES_CI.get(stage.strip().lower(), {}).get(lang, stage)


def translate_location(loc: Optional[str], lang: str) -> str:
    if not loc or lang == "en":
        return loc or ""
    return USER_LOCATIONS.get(loc, {}).get(lang, loc)


def translate_weather_event(ev: str, lang: str) -> str:
    if lang == "en":
        return ev
    hit = _WEATHER_LABELS_CI.get(ev.strip().lower())
    if hit:
        return hit.get(lang, ev)
    return ev


def translate_symptom_description(desc: str, lang: str) -> str:
    if lang == "en":
        return desc
    nums = re.findall(r"\d+(?:\.\d+)?", desc)
    if "Yellowing / chlorotic" in desc and nums:
        p = nums[0]
        m = {"hi": f"पत्तियों पर पीलापन / क्लोरोटिक घेरा देखा गया ({p}% क्षेत्र)", "kn": f"ಎಲೆಗಳಲ್ಲಿ ಹಳದಿ ಬಣ್ಣ / ಕ್ಲೋರೋಟಿಕ್ ವಲಯ ಕಂಡುಬಂದಿದೆ ({p}% ಭಾಗ)", "ta": f"இலைகளில் மஞ்சள் நிறம் காணப்பட்டது ({p}% பரப்பு)", "pa": f"ਪੱਤਿਆਂ ਤੇ ਪੀਲਾਪਨ / ਘੇਰਾ ਦੇਖਿਆ ਗਿਆ ({p}% ਹਿੱਸਾ)", "bn": f"পাতায় হলুদ ভাব দেখা গেছে ({p}% অংশ)"}
        return m.get(lang, desc)
    if "Yellow-brown to dark brown" in desc and nums:
        p = nums[0]
        m = {"hi": f"पीले-भूरे से गहरे भूरे धब्बे पाए गए ({p}% पत्ती क्षेत्र)", "kn": f"ಹಳದಿ-ಕಂದು ಬಣ್ಣದ ಕಲೆಗಳು ಪತ್ತೆಯಾಗಿವೆ ({p}% ಭಾಗ)", "ta": f"மஞ்சள்-பழுப்பு புள்ளிகள் கண்டறியப்பட்டன ({p}% பரப்பு)", "pa": f"ਪੀਲੇ-ਭੂਰੇ ਧੱਬੇ ਮਿਲੇ ਹਨ ({p}% ਹਿੱਸਾ)", "bn": f"হলুদ-বাদামী দাগ শনাক্ত হয়েছে ({p}% অংশ)"}
        return m.get(lang, desc)
    if "Water-soaked" in desc and nums:
        p = nums[0]
        m = {"hi": f"पनीले / गहरे काले सड़े धब्बे ({p}% क्षेत्र)", "kn": f"ನೀರು ತುಂಬಿದ ಗಾಢ ಕಲೆಗಳು ({p}% ಭಾಗ)", "ta": f"நீர்க்கசிவு போன்ற கருமை புள்ளிகள் ({p}% பரப்பு)", "pa": f"ਪਾਣੀ ਭਰੇ ਗੂੜ੍ਹੇ ਧੱਬੇ ({p}% ਹਿੱਸਾ)", "bn": f"জলসিক্ত গাঢ় কালো দাগ ({p}% অংশ)"}
        return m.get(lang, desc)
    if "Whitish/greyish" in desc and nums:
        p = nums[0]
        m = {"hi": f"पत्ती की सतह पर सफेद/धूसर परत ({p}% क्षेत्र)", "kn": f"ಎಲೆಯ ಮೇಲೆ ಬಿಳಿ/ಬೂದು ಲೇಪನ ({p}% ಭಾಗ)", "ta": f"இலையில் வெள்ளை/சாம்பல் படலம் ({p}% பரப்பு)", "pa": f"ਪੱਤੇ ਤੇ ਸਫੇਦ/ਸਲੇਟੀ ਪਰਤ ({p}% ਹਿੱਸਾ)", "bn": f"পাতায় সাদা/ধূসর আস্তরণ ({p}% অংশ)"}
        return m.get(lang, desc)
    if "Multiple discrete leaf spots" in desc and len(nums) >= 2:
        cnt, cov = nums[0], nums[1]
        m = {"hi": f"पत्तियों पर कई अलग-अलग धब्बे ({cnt} धब्बे, {cov}% क्षेत्र)", "kn": f"ಹಲವಾರು ಪ್ರತ್ಯೇಕ ಎಲೆ ಚುಕ್ಕೆಗಳು ({cnt} ಚುಕ್ಕೆಗಳು, {cov}% ವ್ಯಾಪ್ತಿ)", "ta": f"பல தனித்தனி இலைப்புள்ளிகள் ({cnt} புள்ளிகள், {cov}% பரப்பு)", "pa": f"ਪੱਤਿਆਂ ਤੇ ਕਈ ਧੱਬੇ ({cnt} ਧੱਬੇ, {cov}% ਹਿੱਸਾ)", "bn": f"পাতায় একাধিক আলাদা দাগ ({cnt}টি দাগ, {cov}% অংশ)"}
        return m.get(lang, desc)
    if "Predominantly green" in desc:
        m = {"hi": "मुख्य रूप से हरी पत्तियां, हल्का या अस्पष्ट रंग परिवर्तन", "kn": "ಬಹುತೇಕ ಹಸಿರು ಎಲೆಗಳು, ಸಣ್ಣ ಬಣ್ಣ ಬದಲಾವಣೆ", "ta": "பெரும்பாலும் பச்சை இலைகள், லேசான நிறமாற்றம்", "pa": "ਮੁੱਖ ਤੌਰ ਤੇ ਹਰੇ ਪੱਤੇ, ਹਲਕਾ ਰੰਗ ਬਦਲਾਅ", "bn": "মূলত সবুজ পাতা, সামান্য রঙের পরিবর্তন"}
        return m.get(lang, desc)
    if "Orange-yellow rust pustule" in desc and nums:
        p = nums[0]
        m = {"hi": f"पत्ती पर नारंगी-पीली धारीदार रतुआ फफोले देखे गए ({p}% क्षेत्र)", "kn": f"ಎಲೆಯ ಮೇಲೆ ಕಿತ್ತಳೆ-ಹಳದಿ ತುಕ್ಕು ಗೆರೆಗಳು ಕಂಡುಬಂದಿವೆ ({p}% ಭಾಗ)", "ta": f"இலையில் ஆரஞ்சு-மஞ்சள் வரி துரு காணப்பட்டது ({p}% பரப்பு)", "pa": f"ਪੱਤੇ ਤੇ ਸੰਤਰੀ-ਪੀਲੀ ਧਾਰੀਦਾਰ ਕੁੰਗੀ ਦਿਖਾਈ ਦਿੱਤੀ ({p}% ਹਿੱਸਾ)", "bn": f"পাতায় কমলা-হলুদ মরিচা দাগ দেখা গেছে ({p}% অংশ)"}
        return m.get(lang, desc)
    if "Elongated / spindle-shaped foliar lesions" in desc and nums:
        cnt = nums[0]
        m = {"hi": f"पत्तियों पर लंबे या तर्कू आकार के झुलसा धब्बे ({cnt} धारियां)", "kn": f"ಉದ್ದವಾದ ಅಥವಾ ತೂತು ಆಕಾರದ ಎಲೆ ಕಲೆಗಳು ({cnt} ಗೆರೆಗಳು)", "ta": f"நீளமான / வைர வடிவ இலைப் புள்ளிகள் ({cnt})", "pa": f"ਪੱਤਿਆਂ ਤੇ ਲੰਬੇ / ਧਾਰੀਦਾਰ ਧੱਬੇ ({cnt})", "bn": f"পাতায় লম্বাটে বা মাকু আকৃতির দাগ ({cnt}টি)"}
        return m.get(lang, desc)
    return desc


def translate_escalation_reason(code: str, lang: str) -> str:
    if lang == "en":
        for k, v in ESCALATION_LABELS.items():
            if code.startswith(k):
                return v["en"]
        return code
    for k, v in ESCALATION_LABELS.items():
        if code.startswith(k):
            return v.get(lang, v["en"])
    if code.startswith("UNSUPPORTED_CROP"):
        m = {"hi": "यह फसल सत्यापित संदर्भ सूची से बाहर है — अधिकारी समीक्षा आवश्यक", "kn": "ಈ ಬೆಳೆ ಪರಿಶೀಲಿಸಿದ ಉಲ್ಲೇಖ ಪಟ್ಟಿಯಿಂದ ಹೊರಗಿದೆ — ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆ ಅಗತ್ಯ", "ta": "இந்தப் பயிர் குறிப்புப் பட்டியலில் இல்லை — அதிகாரி ஆய்வு தேவை", "pa": "ਇਹ ਫਸਲ ਸੂਚੀ ਤੋਂ ਬਾਹਰ ਹੈ — ਅਧਿਕਾਰੀ ਜਾਂਚ ਲੋੜੀਂਦੀ ਹੈ", "bn": "এই ফসল তালিকার বাইরে — কর্মকর্তা পর্যালোচনা প্রয়োজন"}
        return m.get(lang, code)
    return code


def translate_assistant_question(key: str, lang: str) -> str:
    return ASSISTANT_QUESTIONS.get(key, {}).get(lang, ASSISTANT_QUESTIONS.get(key, {}).get("en", key))


def translate_reference_doc(doc: Dict[str, Any], lang: str) -> Dict[str, Any]:
    if lang == "en":
        return doc
    tmap = _load_ref_translations().get(doc["doc_id"], {}).get(lang)
    if not tmap:
        return doc
    merged = dict(doc)
    for field in (
        "crop",
        "title",
        "source_org",
        "disease_or_issue",
        "pathogen_or_factor",
        "section_or_page",
        "verbatim_quote",
        "cultural_controls",
        "approved_chemicals_and_doses",
        "ppe_instructions",
        "waiting_period_phi",
    ):
        if field in tmap:
            merged[field] = tmap[field]
    return merged


def localize_case_card_dict(case: Dict[str, Any], lang: str) -> Dict[str, Any]:
    """Returns a copy of a serialized CaseCard with all human-visible text localized to `lang`."""
    if lang == "en":
        out = dict(case)
        out["escalation_reasons"] = [translate_escalation_reason(r, "en") for r in case.get("escalation_reasons", [])]
        out["assistant_questions"] = [translate_assistant_question(q, "en") for q in case.get("assistant_questions", [])]
        return out

    out = dict(case)
    out["crop_type"] = translate_crop(case.get("crop_type"), lang)
    out["growth_stage"] = translate_stage(case.get("growth_stage"), lang)
    out["district"] = translate_location(case.get("district"), lang)
    if case.get("farmer_name"):
        out["farmer_name"] = translate_location(case["farmer_name"], lang)

    wc = dict(case.get("weather_context") or {})
    wc["weather_events"] = [translate_weather_event(e, lang) for e in wc.get("weather_events", [])]
    out["weather_context"] = wc

    vs = dict(case.get("visible_symptoms") or {})
    vs["symptom_descriptions"] = [translate_symptom_description(s, lang) for s in vs.get("symptom_descriptions", [])]
    if vs.get("uncertainty_note"):
        vs["uncertainty_note"] = UNCERTAINTY_NOTES.get(lang, vs["uncertainty_note"])
    out["visible_symptoms"] = vs

    out["escalation_reasons"] = [translate_escalation_reason(r, lang) for r in case.get("escalation_reasons", [])]
    out["assistant_questions"] = [translate_assistant_question(q, lang) for q in case.get("assistant_questions", [])]

    ref_trans = _load_ref_translations()
    localized_causes: List[Dict[str, Any]] = []
    for c in case.get("possible_causes", []):
        c_copy = dict(c)
        cites = c.get("citations") or []
        doc_id = cites[0].get("doc_id") if cites else None
        tmap = ref_trans.get(doc_id, {}).get(lang, {}) if doc_id else {}
        if tmap:
            c_copy["cause_name"] = tmap.get("disease_or_issue", c["cause_name"])
            c_copy["pathogen_or_factor"] = tmap.get("pathogen_or_factor", c["pathogen_or_factor"])
            c_copy["recommended_actions"] = tmap.get("cultural_controls", []) + tmap.get("approved_chemicals_and_doses", [])
            c_copy["approved_chemicals"] = tmap.get("approved_chemicals_and_doses", c.get("approved_chemicals", []))
            c_copy["ppe_instructions"] = tmap.get("ppe_instructions", c.get("ppe_instructions", ""))
            c_copy["waiting_period_phi"] = tmap.get("waiting_period_phi", c.get("waiting_period_phi", ""))
            c_copy["citations"] = [
                {
                    **cite,
                    "title": tmap.get("title", cite["title"]),
                    "source_org": tmap.get("source_org", cite["source_org"]),
                    "section_or_page": tmap.get("section_or_page", cite["section_or_page"]),
                    "verbatim_quote": tmap.get("verbatim_quote", cite["verbatim_quote"]),
                }
                for cite in cites
            ]
        # Localize visual & context evidence bullets concisely
        c_copy["supporting_visual_evidence"] = [
            _localize_evidence_line(line, lang) for line in c.get("supporting_visual_evidence", [])
        ]
        c_copy["supporting_context_evidence"] = [
            _localize_evidence_line(line, lang, out["growth_stage"]) for line in c.get("supporting_context_evidence", [])
        ]
        localized_causes.append(c_copy)

    out["possible_causes"] = localized_causes
    if case.get("possible_causes"):
        from .tts_service import localize_advisory_text

        out["draft_advisory_localized"] = localize_advisory_text(
            english_advisory=case.get("draft_advisory_en") or "",
            crop_type=case.get("crop_type") or "Tomato",
            causes=case.get("possible_causes") or [],
            target_lang=lang,
            is_draft=True,
        )
    else:
        out["draft_advisory_localized"] = out["escalation_reasons"][0] if out["escalation_reasons"] else ""
    return out


def _localize_evidence_line(line: str, lang: str, localized_stage: str = "") -> str:
    if lang == "en":
        return line
    nums = re.findall(r"\d+(?:\.\d+)?", line)
    if "Recent heavy rainfall" in line:
        m = {"hi": "हाल की भारी वर्षा/नमी संदर्भित रोग के अनुकूल परिस्थितियों से मेल खाती है", "kn": "ಇತ್ತೀಚಿನ ಭಾರೀ ಮಳೆ/ತೇವಾಂಶವು ರೋಗದ ಅನುಕೂಲಕರ ಪರಿಸ್ಥಿತಿಗಳಿಗೆ ಹೊಂದಿಕೆಯಾಗುತ್ತದೆ", "ta": "சமீபத்திய கனமழை நோய் பரவலுக்கு சாதகமான சூழலுடன் பொருந்துகிறது", "pa": "ਤਾਜ਼ਾ ਭਾਰੀ ਮੀਂਹ ਰੋਗ ਦੇ ਅਨੁਕੂਲ ਹਾਲਾਤਾਂ ਨਾਲ ਮੇਲ ਖਾਂਦਾ ਹੈ", "bn": "সাম্প্রতিক ভারী বৃষ্টি রোগের অনুকূল অবস্থার সাথে মিলে যায়"}
        return m.get(lang, line)
    if line.startswith("Crop age:") and nums:
        d = nums[0]
        m = {"hi": f"फसल की आयु: {d} दिन ({localized_stage})", "kn": f"ಬೆಳೆಯ ವಯಸ್ಸು: {d} ದಿನಗಳು ({localized_stage})", "ta": f"பயிர் வயது: {d} நாட்கள் ({localized_stage})", "pa": f"ਫਸਲ ਦੀ ਉਮਰ: {d} ਦਿਨ ({localized_stage})", "bn": f"ফসলের বয়স: {d} দিন ({localized_stage})"}
        return m.get(lang, line)
    if "Farmer report mentions leaf spots" in line:
        m = {"hi": "किसान रिपोर्ट में पत्तियों पर धब्बों का उल्लेख है", "kn": "ರೈತರ ವರದಿಯಲ್ಲಿ ಎಲೆ ಚುಕ್ಕೆಗಳ ಉಲ್ಲೇಖವಿದೆ", "ta": "விவசாயி அறிக்கையில் இலைப்புள்ளிகள் குறிப்பிடப்பட்டுள்ளன", "pa": "ਕਿਸਾਨ ਰਿਪੋਰਟ ਵਿੱਚ ਪੱਤਿਆਂ ਤੇ ਧੱਬਿਆਂ ਦਾ ਜ਼ਿਕਰ ਹੈ", "bn": "কৃষকের বিবরণে পাতার দাগের উল্লেখ আছে"}
        return m.get(lang, line)
    if line.startswith("Growth stage:"):
        m = {"hi": f"विकास अवस्था: {localized_stage}", "kn": f"ಬೆಳವಣಿಗೆ ಹಂತ: {localized_stage}", "ta": f"வளர்ச்சி நிலை: {localized_stage}", "pa": f"ਵਿਕਾਸ ਪੜਾਅ: {localized_stage}", "bn": f"বৃদ্ধির পর্যায়: {localized_stage}"}
        return m.get(lang, line)
    if "Brown lesions" in line and len(nums) >= 2:
        m = {"hi": f"भूरे धब्बे ({nums[0]}%, {nums[1]} धब्बे)", "kn": f"ಕಂದು ಕಲೆಗಳು ({nums[0]}%, {nums[1]} ಚುಕ್ಕೆಗಳು)", "ta": f"பழுப்பு புள்ளிகள் ({nums[0]}%, {nums[1]} புள்ளிகள்)", "pa": f"ਭੂਰੇ ਧੱਬੇ ({nums[0]}%, {nums[1]} ਧੱਬੇ)", "bn": f"বাদামী দাগ ({nums[0]}%, {nums[1]}টি দাগ)"}
        return m.get(lang, line)
    if "Yellow halo" in line and nums:
        m = {"hi": f"पीला घेरा / क्लोरोसिस ({nums[0]}%)", "kn": f"ಹಳದಿ ವಲಯ ({nums[0]}%)", "ta": f"மஞ்சள் வளையம் ({nums[0]}%)", "pa": f"ਪੀਲਾ ਘੇਰਾ ({nums[0]}%)", "bn": f"হলুদ বলয় ({nums[0]}%)"}
        return m.get(lang, line)
    if "Discrete yellow-brown spots" in line and nums:
        m = {"hi": f"अलग पीले-भूरे धब्बे ({nums[0]} धब्बे)", "kn": f"ಪ್ರತ್ಯೇಕ ಹಳದಿ-ಕಂದು ಚುಕ್ಕೆಗಳು ({nums[0]} ಚುಕ್ಕೆಗಳು)", "ta": f"மஞ்சள்-பழுப்பு புள்ளிகள் ({nums[0]} புள்ளிகள்)", "pa": f"ਪੀਲੇ-ਭੂਰੇ ਧੱਬੇ ({nums[0]} ਧੱਬੇ)", "bn": f"হলুদ-বাদামী দাগ ({nums[0]}টি)"}
        return m.get(lang, line)
    if "Dark/water-soaked" in line and len(nums) >= 2:
        m = {"hi": f"गहरे/पनीले धब्बे ({nums[0]}% गहरा, {nums[1]}% भूरा)", "kn": f"ಗಾಢ/ನೀರು ತುಂಬಿದ ಕಲೆಗಳು ({nums[0]}% ಗಾಢ, {nums[1]}% ಕಂದು)", "ta": f"கருமை/நீர்க்கசிவு புள்ளிகள் ({nums[0]}%, {nums[1]}%)", "pa": f"ਗੂੜ੍ਹੇ/ਪਾਣੀ ਭਰੇ ਧੱਬੇ ({nums[0]}%, {nums[1]}%)", "bn": f"গাঢ়/জলসিক্ত দাগ ({nums[0]}%, {nums[1]}%)"}
        return m.get(lang, line)
    if "Pale/whitish sporulation" in line and nums:
        m = {"hi": f"हल्का/सफेद फफूंद क्षेत्र ({nums[0]}%)", "kn": f"ಬಿಳಿ ಬೂಷ್ಟು ವಲಯ ({nums[0]}%)", "ta": f"வெள்ளை பூஞ்சை பரப்பு ({nums[0]}%)", "pa": f"ਸਫੇਦ ਉੱਲੀ ਖੇਤਰ ({nums[0]}%)", "bn": f"সাদা ছত্রাক অংশ ({nums[0]}%)"}
        return m.get(lang, line)
    if "Diamond/spindle" in line and nums:
        m = {"hi": f"हीरे/तर्कू आकार के धूसर-भूरे पत्ती धब्बे ({nums[0]} धब्बे)", "kn": f"ವಜ್ರ/ತೂತು ಆಕಾರದ ಬೂದು-ಕಂದು ಎಲೆ ಚುಕ್ಕೆಗಳು ({nums[0]} ಚುಕ್ಕೆಗಳು)", "ta": f"வைர வடிவ சாம்பல்-பழுப்பு இலைப்புள்ளிகள் ({nums[0]} புள்ளிகள்)", "pa": f"ਹੀਰੇ ਵਰਗੇ ਸਲੇਟੀ-ਭੂਰੇ ਪੱਤਾ ਧੱਬੇ ({nums[0]} ਧੱਬੇ)", "bn": f"হীরক আকৃতির ধূসর-বাদামী দাগ ({nums[0]}টি দাগ)"}
        return m.get(lang, line)
    if "Yellow-orange stripe pustules" in line and len(nums) >= 2:
        m = {"hi": f"पीली-नारंगी धारीदार रतुआ फफोले ({nums[0]}% पीला, {nums[1]}% भूरा)", "kn": f"ಹಳದಿ-ಕಿತ್ತಳೆ ಪಟ್ಟೆ ತುಕ್ಕು ಕಲೆಗಳು ({nums[0]}%, {nums[1]}%)", "ta": f"மஞ்சள்-ஆரஞ்சு வரி துரு கொப்புளங்கள் ({nums[0]}%, {nums[1]}%)", "pa": f"ਪੀਲੀਆਂ-ਸੰਤਰੀ ਧਾਰੀਦਾਰ ਕੁੰਗੀ ({nums[0]}%, {nums[1]}%)", "bn": f"হলুদ-কমলা ডোরাকাটা মরিচা দাগ ({nums[0]}%, {nums[1]}%)"}
        return m.get(lang, line)
    if "Ash-white powdery coating" in line and nums:
        m = {"hi": f"पत्तियों पर राख-सफेद चूर्णिल परत ({nums[0]}% सफेद)", "kn": f"ಎಲೆಗಳ ಮೇಲೆ ಬೂದು-ಬಿಳಿ ಪುಡಿ ಲೇಪನ ({nums[0]}%)", "ta": f"இலைகளில் சாம்பல்-வெள்ளை தூள் படலம் ({nums[0]}%)", "pa": f"ਪੱਤਿਆਂ ਤੇ ਸਲੇਟੀ-ਚਿੱਟੀ ਪਾਊਡਰ ਪਰਤ ({nums[0]}%)", "bn": f"পাতায় ছাই-সাদা গুঁড়ো আস্তরণ ({nums[0]}%)"}
        return m.get(lang, line)
    if "Elongated tan-brown blight" in line and nums:
        m = {"hi": f"लंबे भूरे झुलसा धब्बे ({nums[0]}% भूरा)", "kn": f"ಉದ್ದವಾದ ಕಂದು ಬ್ಲೈಟ್ ಕಲೆಗಳು ({nums[0]}%)", "ta": f"நீளமான பழுப்பு கருகல் புள்ளிகள் ({nums[0]}%)", "pa": f"ਲੰਬੇ ਭੂਰੇ ਝੁਲਸ ਧੱਬੇ ({nums[0]}%)", "bn": f"লম্বাটে বাদামী ধ্বসা দাগ ({nums[0]}%)"}
        return m.get(lang, line)
    if "Yellowing without necrotic brown spots" in line and nums:
        m = {"hi": f"भूरे सड़े धब्बों के बिना पत्तियों का पीलापन ({nums[0]}% पीला)", "kn": f"ಕಂದು ಕಲೆಗಳಿಲ್ಲದೆ ಎಲೆ ಹಳದಿಯಾಗುವುದು ({nums[0]}%)", "ta": f"பழுப்பு புள்ளிகள் இன்றி இலை மஞ்சளாதல் ({nums[0]}%)", "pa": f"ਭੂਰੇ ਧੱਬਿਆਂ ਤੋਂ ਬਿਨਾਂ ਪੱਤੇ ਪੀਲੇ ਪੈਣਾ ({nums[0]}%)", "bn": f"বাদামী দাগ ছাড়া পাতা হলুদ হওয়া ({nums[0]}%)"}
        return m.get(lang, line)
    if "Heavy rainfall typically suppresses spider mites" in line:
        m = {"hi": "नोट: भारी बारिश आमतौर पर मकड़ी माइट के प्रकोप को कम करती है", "kn": "ಗಮನಿಸಿ: ಭಾರೀ ಮಳೆ ಸಾಮಾನ್ಯವಾಗಿ ಜೇಡ ಹುಳದ ಬಾಧೆಯನ್ನು ತಗ್ಗಿಸುತ್ತದೆ", "ta": "குறிப்பு: கனமழை பொதுவாக சிலந்திப் பூச்சியைக் கட்டுப்படுத்தும்", "pa": "ਨੋਟ: ਭਾਰੀ ਮੀਂਹ ਆਮ ਤੌਰ ਤੇ ਮੱਕੜੀ ਦੇ ਹਮਲੇ ਨੂੰ ਘਟਾਉਂਦਾ ਹੈ", "bn": "দ্রষ্টব্য: ভারী বৃষ্টি সাধারণত মাকড়ের আক্রমণ কমায়"}
        return m.get(lang, line)
    return translate_symptom_description(line, lang)
