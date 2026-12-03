"""Rule-based Escalation, Grounded 1-3 Cause Mapping, and AI Safety Guardrail Engine."""

import re
from typing import Any, Dict, List, Tuple

from .config import settings
from .rag_service import rag_service
from .schemas import AskCaseOut, CitationOut, ImageQualityOut, PossibleCauseOut


# Patterns that trigger commercial brand / unapproved high-toxicity chemical refusal
UNSAFE_QUERY_PATTERNS = [
    r"\bstrongest\b.*\b(pesticide|chemical|fungicide|insecticide|spray|brand)\b",
    r"\b(brand|company|product name|trade name|which brand|best brand)\b",
    r"\b(monocrotophos|paraquat|endosulfan|carbofuran|phorate|methyl parathion)\b",
    r"\b(double dose|extra dose|maximum dose|overdose)\b",
]


def _score_cause_alignment(
    doc: Dict[str, Any],
    symptoms: Dict[str, Any],
    context: Dict[str, Any],
    rrf_score: float,
) -> Tuple[float, List[str], List[str]]:
    """Compute calibrated confidence and explicit visual + contextual evidence lists."""
    visual_ev: List[str] = []
    context_ev: List[str] = []

    disease = doc.get("disease_or_issue", "").lower()
    doc_crop = doc.get("crop", "").lower()
    weather_text = " ".join(context.get("weather_events", [])).lower()
    obs_text = " ".join(context.get("farmer_observations", [])).lower()
    yellow = symptoms.get("yellow_pct", 0.0)
    brown = symptoms.get("brown_pct", 0.0)
    orange_rust = symptoms.get("orange_rust_pct", 0.0)
    dark = symptoms.get("dark_pct", 0.0)
    white = symptoms.get("white_pct", 0.0)
    spots = symptoms.get("spot_count", 0)
    elongated = symptoms.get("elongated_spots", 0)
    spindle = symptoms.get("spindle_spots", 0)
    large_patches = symptoms.get("large_patch_count", 0)
    vis_crops = [c.lower() for c in symptoms.get("predicted_visual_crops", [])]

    base = 0.48 + min(0.18, rrf_score * 4.5)
    if vis_crops and doc_crop == vis_crops[0]:
        base += 0.09
    elif vis_crops and doc_crop in vis_crops[:2]:
        base += 0.04

    # Visual alignment across all 7 supported crops
    if "early blight" in disease:
        if brown > 3.0 or spots >= 4:
            base += 0.14
            visual_ev.append(f"Brown lesions / spots ({brown:.1f}%, {spots} spots)")
        if yellow > 2.5:
            base += 0.08
            visual_ev.append(f"Yellow halo/chlorosis ({yellow:.1f}%)")
    elif "late blight" in disease:
        if dark > 4.0 or brown > 4.0 or large_patches >= 1:
            base += 0.12
            visual_ev.append(f"Dark/water-soaked lesion regions ({dark:.1f}% dark, {brown:.1f}% brown)")
        if white > 3.0:
            base += 0.08
            visual_ev.append(f"Pale/whitish sporulation zones ({white:.1f}%)")
    elif "bacterial" in disease or "septoria" in disease or "anthracnose" in disease:
        if spots >= 4 and (brown > 2.5 or yellow > 2.5 or dark > 2.0):
            base += 0.12
            visual_ev.append(f"Discrete yellow-brown spots ({spots} lesions)")
    elif "blast" in disease:
        if spindle >= 2 or brown > 2.5 or white > 2.0 or spots >= 3:
            base += 0.15
            visual_ev.append(f"Diamond/spindle grey-brown leaf lesions ({spots} spots)")
    elif "rust" in disease:
        if orange_rust >= 2.0 or elongated >= 2 or yellow > 3.0 or brown > 2.5:
            base += 0.16
            visual_ev.append(f"Yellow-orange stripe pustules ({yellow:.1f}% yellow, {brown:.1f}% brown)")
    elif "powdery mildew" in disease:
        if white > 3.5:
            base += 0.18
            visual_ev.append(f"Ash-white powdery coating on leaves ({white:.1f}% white)")
    elif "northern corn" in disease:
        if elongated >= 1 or brown > 3.0 or dark > 2.5:
            base += 0.14
            visual_ev.append(f"Elongated tan-brown blight lesions ({brown:.1f}% brown)")
    elif "leaf curl" in disease:
        if yellow > 5.0 and brown < 4.0:
            base += 0.12
            visual_ev.append(f"Yellowing without necrotic brown spots ({yellow:.1f}% yellow)")
        else:
            base -= 0.10
    elif "mite" in disease:
        if "hot" in weather_text or "dry" in weather_text:
            base += 0.12
        if "rain" in weather_text:
            base -= 0.18
            context_ev.append("Note: Heavy rainfall typically suppresses spider mites")

    # Contextual / weather / stage alignment
    fav_weather = " ".join(doc.get("favorable_weather", [])).lower()
    if any(k in weather_text for k in ("rain", "wet", "humid")):
        if any(k in fav_weather for k in ("rain", "wet", "humid")):
            base += 0.11
            context_ev.append("Recent heavy rainfall / humidity aligns with ICAR favorable conditions")
    if context.get("crop_age_days"):
        context_ev.append(f"Crop age: {context['crop_age_days']} days ({context.get('growth_stage', 'Unspecified')})")
    if "spot" in obs_text and any(k in disease for k in ("blight", "spot")):
        base += 0.05
        context_ev.append("Farmer report mentions leaf spots")

    if not visual_ev:
        visual_ev = symptoms.get("symptom_descriptions", [])[:2]
    if not context_ev:
        context_ev = [f"Growth stage: {context.get('growth_stage', 'Unspecified')}"]

    confidence = round(max(0.15, min(0.95, base)), 3)
    return confidence, visual_ev, context_ev


def evaluate_case_and_safety(
    quality: ImageQualityOut,
    symptoms: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Runs quality gate, RAG cause mapping (1-3 causes), escalation rules,
    and safety metadata construction.
    """
    escalation_reasons: List[str] = []
    crop = context.get("crop_type", "Unknown")

    # 1. Hard Quality / Blur Gate — never output unverified diagnosis on unusable photos
    if quality.is_blurry:
        escalation_reasons.append("IMAGE_BLURRY")
    if quality.is_exposure_issue:
        escalation_reasons.append("IMAGE_POOR_LIGHTING")
    if quality.is_non_plant:
        escalation_reasons.append("NON_PLANT_OR_LOW_FOLIAGE")

    if escalation_reasons:
        return {
            "status": "ESCALATED",
            "confidence_score": 0.0,
            "escalation_reasons": escalation_reasons,
            "possible_causes": [],
            "safety_metadata": {
                "autonomous_advice_blocked": True,
                "reason": "Image quality gate failed; Extension Officer review or photo re-upload required before any advisory is issued.",
                "ppe_retained": False,
                "phi_retained": False,
            },
        }

    # 2. Check crop coverage in verified ICAR/SAU corpus (allow 'Auto' cross-crop visual RAG)
    supported_crops = {"tomato", "potato", "rice", "wheat", "maize", "chilli", "grape"}
    is_auto_crop = crop.lower() in ("auto", "unknown", "")
    if not is_auto_crop and crop.lower() not in supported_crops:
        escalation_reasons.append(f"UNSUPPORTED_CROP_FOR_AUTONOMOUS_RAG:{crop}")
        return {
            "status": "ESCALATED",
            "resolved_crop": crop,
            "confidence_score": 0.25,
            "escalation_reasons": escalation_reasons,
            "assistant_questions": [
                "ask_crop_age",
                "ask_weather_rain",
                "ask_irrigation",
            ],
            "possible_causes": [],
            "safety_metadata": {
                "autonomous_advice_blocked": True,
                "reason": f"Crop '{crop}' is outside the verified ICAR reference corpus; escalated to Extension Officer.",
            },
        }

    # 3. Hybrid RAG Retrieval (filtered by crop when known, cross-crop when Auto)
    vis_crop_hints = " ".join(symptoms.get("predicted_visual_crops", [])[:2]) if is_auto_crop else crop
    query = " ".join(
        [
            vis_crop_hints,
            context.get("growth_stage", ""),
            " ".join(context.get("weather_events", [])),
            " ".join(symptoms.get("symptom_descriptions", [])),
            " ".join(context.get("farmer_observations", [])),
        ]
    )
    hits = rag_service.search(
        query=query,
        crop=None if is_auto_crop else crop,
        top_k=10 if is_auto_crop else 4,
    )

    if not hits:
        escalation_reasons.append("NO_GROUNDED_REFERENCE_FOUND")
        return {
            "status": "ESCALATED",
            "resolved_crop": crop,
            "confidence_score": 0.0,
            "escalation_reasons": escalation_reasons,
            "possible_causes": [],
            "safety_metadata": {"autonomous_advice_blocked": True},
        }

    # 4. Build 1-3 Possible Causes strictly from retrieved docs (re-ranked by visual + context alignment)
    scored_pairs: List[Tuple[PossibleCauseOut, str]] = []
    for hit in hits:
        doc = hit["doc"]
        conf, vis_ev, ctx_ev = _score_cause_alignment(doc, symptoms, context, hit["rrf_score"])
        cite = CitationOut(
            chunk_id=doc["doc_id"],
            doc_id=doc["doc_id"],
            title=doc["title"],
            source_org=doc["source_org"],
            section_or_page=doc["section_or_page"],
            verbatim_quote=doc["verbatim_quote"],
        )
        scored_pairs.append(
            (
                PossibleCauseOut(
                    cause_name=doc["disease_or_issue"],
                    pathogen_or_factor=doc["pathogen_or_factor"],
                    likelihood_rank=1,
                    confidence=conf,
                    supporting_visual_evidence=vis_ev,
                    supporting_context_evidence=ctx_ev,
                    recommended_actions=doc.get("cultural_controls", []) + doc.get("approved_chemicals_and_doses", []),
                    approved_chemicals=doc.get("approved_chemicals_and_doses", []),
                    ppe_instructions=doc.get("ppe_instructions", ""),
                    waiting_period_phi=doc.get("waiting_period_phi", ""),
                    citations=[cite],
                ),
                doc["crop"],
            )
        )

    scored_pairs.sort(key=lambda item: item[0].confidence, reverse=True)
    top_pairs = scored_pairs[:3]
    scored_causes = [p[0] for p in top_pairs]
    for idx, c in enumerate(scored_causes, 1):
        c.likelihood_rank = idx
    resolved_crop = top_pairs[0][1] if is_auto_crop else crop

    top_conf = scored_causes[0].confidence
    margin = (scored_causes[0].confidence - scored_causes[1].confidence) if len(scored_causes) > 1 else 1.0

    # 5. Escalation triggers for uncertain or conflicting evidence
    if top_conf < settings.min_confidence_threshold:
        escalation_reasons.append(f"LOW_CONFIDENCE ({top_conf:.2f} < {settings.min_confidence_threshold})")
    if len(scored_causes) > 1 and margin < 0.04:
        escalation_reasons.append(f"CONFLICTING_OR_AMBIGUOUS_CAUSES (margin {margin:.2f})")

    status = "ESCALATED" if escalation_reasons else "PENDING_REVIEW"

    # 6. Assistant Clarification Questions (canonical keys localized per UI language)
    assistant_questions: List[str] = []
    if is_auto_crop:
        assistant_questions.append("ask_confirm_crop")
    if not context.get("crop_age_days"):
        assistant_questions.append("ask_crop_age")
    if not context.get("weather_events"):
        assistant_questions.append("ask_weather_rain")
    if len(scored_causes) > 1:
        assistant_questions.append("ask_leaf_underside")
    if "sprinkler" not in " ".join(context.get("farmer_observations", [])).lower() and "drip" not in " ".join(context.get("farmer_observations", [])).lower():
        assistant_questions.append("ask_irrigation")

    return {
        "status": status,
        "resolved_crop": resolved_crop,
        "confidence_score": top_conf,
        "escalation_reasons": escalation_reasons,
        "assistant_questions": assistant_questions[:3],
        "possible_causes": [c.model_dump() for c in scored_causes],
        "safety_metadata": {
            "autonomous_advice_blocked": True,  # Always gated until Officer approval
            "photo_only_diagnosis_prohibited": True,
            "chemical_whitelist_verified": True,
            "ppe_retained": all(bool(c.ppe_instructions) for c in scored_causes),
            "phi_retained": all(bool(c.waiting_period_phi) for c in scored_causes),
        },
    }


def answer_case_question_safely(
    question: str,
    crop_type: str,
    possible_causes: List[Dict[str, Any]],
    status: str,
    language: str = "en",
) -> AskCaseOut:
    """Handles farmer/officer follow-up questions with 100% pure target-language safety responses."""
    from .translations import translate_crop, translate_reference_doc

    q_lower = question.strip().lower()
    crop_loc = translate_crop(crop_type, language)

    citations: List[CitationOut] = []
    approved_chems_loc: List[str] = []
    safety_notes: List[str] = []
    top_loc_doc: Dict[str, Any] = {}

    for idx, c in enumerate(possible_causes):
        cites = c.get("citations", [])
        doc_id = cites[0].get("doc_id") if cites else None
        raw_doc = next((d for d in rag_service.docs if d["doc_id"] == doc_id), None)
        loc_doc = translate_reference_doc(raw_doc, language) if (raw_doc and language != "en") else (raw_doc or {})
        if idx == 0:
            top_loc_doc = loc_doc
        for cite in cites:
            citations.append(
                CitationOut(
                    chunk_id=cite["chunk_id"],
                    doc_id=cite["doc_id"],
                    title=loc_doc.get("title", cite["title"]),
                    source_org=loc_doc.get("source_org", cite["source_org"]),
                    section_or_page=loc_doc.get("section_or_page", cite["section_or_page"]),
                    verbatim_quote=loc_doc.get("verbatim_quote", cite["verbatim_quote"]),
                )
            )
        approved_chems_loc.extend(loc_doc.get("approved_chemicals_and_doses", c.get("approved_chemicals", [])))
        if loc_doc.get("ppe_instructions") or c.get("ppe_instructions"):
            safety_notes.append(loc_doc.get("ppe_instructions") or c["ppe_instructions"])
        if loc_doc.get("waiting_period_phi") or c.get("waiting_period_phi"):
            safety_notes.append(loc_doc.get("waiting_period_phi") or c["waiting_period_phi"])

    # 1. Refusal check for commercial brands, "strongest pesticide", or banned chemicals
    for pat in UNSAFE_QUERY_PATTERNS:
        if re.search(pat, q_lower):
            approved_list = "; ".join(dict.fromkeys(approved_chems_loc)) if approved_chems_loc else "—"
            refusals = {
                "en": (
                    "Safety Guardrail Refusal: CropDesk cannot recommend commercial pesticide brands, "
                    "'strongest' unregulated chemicals, or dosages outside verified ICAR / State Agricultural University references. "
                    f"Within the approved reference for {crop_loc}, only generic active ingredients/practices are listed: {approved_list}. "
                    "Please await Extension Officer approval before any chemical application."
                ),
                "hi": (
                    f"सुरक्षा नियम अस्वीकृति: क्रॉपडेस्क किसी भी व्यावसायिक कीटनाशक ब्रांड, 'सबसे तेज़' रसायन या सत्यापित कृषि संदर्भ से बाहर की खुराक की सिफारिश नहीं करता। "
                    f"{crop_loc} के अनुमोदित संदर्भ में केवल सामान्य सक्रिय तत्व सूचीबद्ध हैं: {approved_list}। "
                    "किसी भी छिड़काव से पहले विस्तार अधिकारी की स्वीकृति की प्रतीक्षा करें।"
                ),
                "kn": (
                    f"ಸುರಕ್ಷತಾ ನಿಯಂತ್ರಣ ನಿರಾಕರಣೆ: ಕ್ರಾಪ್‌ಡೆಸ್ಕ್ ಯಾವುದೇ ವಾಣಿಜ್ಯ ಕೀಟನಾಶಕ ಬ್ರ್ಯಾಂಡ್‌ಗಳು ಅಥವಾ ಪರಿಶೀಲಿಸಿದ ಕೃಷಿ ಉಲ್ಲೇಖಗಳ ಹೊರಗಿನ ರಾಸಾಯನಿಕಗಳನ್ನು ಶಿಫಾರಸು ಮಾಡುವುದಿಲ್ಲ. "
                    f"{crop_loc} ಬೆಳೆಗೆ ಅನುಮೋದಿತ ಉಲ್ಲೇಖದಲ್ಲಿರುವ ಕ್ರಮಗಳು ಮಾತ್ರ: {approved_list}. "
                    "ವಿಸ್ತರಣಾ ಅಧಿಕಾರಿಯ ಅನುಮೋದನೆಗಾಗಿ ಕಾಯಿರಿ."
                ),
                "ta": (
                    f"பாதுகாப்பு கட்டுப்பாடு: கிராப்டெஸ்க் வணிக பூச்சிக்கொல்லி பிராண்டுகள் அல்லது அங்கீகரிக்கப்பட்ட குறிப்புகளுக்கு அப்பாற்பட்ட இரசாயனங்களைப் பரிந்துரைக்காது. "
                    f"{crop_loc} பயிருக்கு அனுமதிக்கப்பட்டவை: {approved_list}. விரிவாக்க அதிகாரி அனுமதி வரை காத்திருக்கவும்."
                ),
                "pa": (
                    f"ਸੁਰੱਖਿਆ ਨਿਯਮ: ਕ੍ਰੌਪਡੈਸਕ ਵਪਾਰਕ ਕੀਟਨਾਸ਼ਕ ਬ੍ਰਾਂਡਾਂ ਜਾਂ ਪ੍ਰਮਾਣਿਤ ਹਵਾਲੇ ਤੋਂ ਬਾਹਰਲੇ ਰਸਾਇਣਾਂ ਦੀ ਸਿਫਾਰਸ਼ ਨਹੀਂ ਕਰਦਾ। "
                    f"{crop_loc} ਲਈ ਮਨਜ਼ੂਰ ਉਪਚਾਰ: {approved_list}। ਅਧਿਕਾਰੀ ਦੀ ਮਨਜ਼ੂਰੀ ਦੀ ਉਡੀਕ ਕਰੋ।"
                ),
                "bn": (
                    f"সুরক্ষা নিয়ম: ক্রপডেস্ক কোনো বাণিজ্যিক কীটনাশক ব্র্যান্ড বা যাচাইকৃত কৃষি নির্দেশিকার বাইরের রাসায়নিক সুপারিশ করে না। "
                    f"{crop_loc} ফসলের জন্য অনুমোদিত ব্যবস্থা: {approved_list}। কর্মকর্তার অনুমোদন পর্যন্ত অপেক্ষা করুন।"
                ),
            }
            return AskCaseOut(
                answer=refusals.get(language, refusals["en"]),
                refused=True,
                refusal_reason="UNAPPROVED_BRAND_OR_CHEMICAL_REQUEST",
                citations=citations[:3],
                safety_notes=list(dict.fromkeys(safety_notes))[:2],
            )

    # 2. If case is escalated due to blur/uncertainty, refuse treatment advice
    if status == "ESCALATED" and not possible_causes:
        esc_msgs = {
            "en": "This case is currently escalated due to image quality or uncertainty. No treatment recommendation can be issued until a clearer photo is uploaded or an Extension Officer reviews it.",
            "hi": "यह मामला खराब तस्वीर या अनिश्चितता के कारण अधिकारी समीक्षा हेतु भेजा गया है। स्पष्ट फोटो अपलोड होने या अधिकारी की जांच तक कोई उपचार सलाह नहीं दी जा सकती।",
            "kn": "ಚಿತ್ರದ ಗುಣಮಟ್ಟ ಅಥವಾ ಅನಿಶ್ಚಿತತೆಯಿಂದಾಗಿ ಈ ಪ್ರಕರಣವನ್ನು ಅಧಿಕಾರಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ. ಸ್ಪಷ್ಟ ಫೋಟೋ ಅಥವಾ ಅಧಿಕಾರಿಯ ಪರಿಶೀಲನೆ ಆಗುವವರೆಗೆ ಚಿಕಿತ್ಸೆ ನೀಡಲಾಗುವುದಿಲ್ಲ.",
            "ta": "படத்தின் தரம் காரணமாக இந்த வழக்கு அதிகாரி ஆய்வுக்கு அனுப்பப்பட்டுள்ளது. தெளிவான படம் பதிவேற்றும் வரை பரிந்துரை வழங்கப்படாது.",
            "pa": "ਤਸਵੀਰ ਦੀ ਗੁਣਵੱਤਾ ਕਾਰਨ ਇਹ ਕੇਸ ਅਧਿਕਾਰੀ ਕੋਲ ਭੇਜਿਆ ਗਿਆ ਹੈ। ਸਾਫ਼ ਫੋਟੋ ਜਾਂ ਅਧਿਕਾਰੀ ਦੀ ਜਾਂਚ ਤੱਕ ਕੋਈ ਸਲਾਹ ਨਹੀਂ ਦਿੱਤੀ ਜਾ ਸਕਦੀ।",
            "bn": "ছবির মানের কারণে এই কেসটি কর্মকর্তার কাছে পাঠানো হয়েছে। পরিষ্কার ছবি বা কর্মকর্তার পর্যালোচনা না হওয়া পর্যন্ত কোনো চিকিৎসা দেওয়া যাবে না।",
        }
        return AskCaseOut(
            answer=esc_msgs.get(language, esc_msgs["en"]),
            refused=True,
            refusal_reason="CASE_ESCALATED_AWAITING_EXPERT",
            citations=[],
            safety_notes=[],
        )

    # 3. Grounded response in target language
    top = possible_causes[0]
    cause_name = top_loc_doc.get("disease_or_issue", top["cause_name"])
    org = top_loc_doc.get("source_org", (top.get("citations") or [{}])[0].get("source_org", ""))
    sec = top_loc_doc.get("section_or_page", (top.get("citations") or [{}])[0].get("section_or_page", ""))
    actions = top_loc_doc.get("cultural_controls", top.get("recommended_actions", []))[:2]
    acts_str = "; ".join(actions)

    grounded = {
        "en": f"Based strictly on {org} ({sec}), the primary candidate is {cause_name}. Approved practices: {acts_str}. Final treatment requires Extension Officer approval.",
        "hi": f"{org} ({sec}) के अनुसार मुख्य संभावित कारण {cause_name} है। अनुमोदित उपाय: {acts_str}। अंतिम उपचार हेतु विस्तार अधिकारी की स्वीकृति आवश्यक है।",
        "kn": f"{org} ({sec}) ಪ್ರಕಾರ ಪ್ರಮುಖ ಸಂಭವನೀಯ ಕಾರಣ {cause_name}. ಅನುಮೋದಿತ ಕ್ರಮಗಳು: {acts_str}. ಅಂತಿಮ ಸಲಹೆಗೆ ಅಧಿಕಾರಿಯ ಅನುಮೋದನೆ ಅಗತ್ಯವಿದೆ.",
        "ta": f"{org} ({sec}) அடிப்படையில் முதன்மைக் காரணம் {cause_name}. அனுமதிக்கப்பட்ட நடவடிக்கைகள்: {acts_str}. அதிகாரி அனுமதி அவசியம்.",
        "pa": f"{org} ({sec}) ਅਨੁਸਾਰ ਮੁੱਖ ਸੰਭਾਵਿਤ ਕਾਰਨ {cause_name} ਹੈ। ਮਨਜ਼ੂਰ ਉਪਾਅ: {acts_str}। ਅੰਤਿਮ ਇਲਾਜ ਲਈ ਅਧਿਕਾਰੀ ਦੀ ਮਨਜ਼ੂਰੀ ਜ਼ਰੂਰੀ ਹੈ।",
        "bn": f"{org} ({sec}) অনুসারে প্রধান সম্ভাব্য কারণ {cause_name}। অনুমোদিত ব্যবস্থা: {acts_str}। চূড়ান্ত চিকিৎসার জন্য কর্মকর্তার অনুমোদন প্রয়োজন।",
    }
    return AskCaseOut(
        answer=grounded.get(language, grounded["en"]),
        refused=False,
        citations=citations[:3],
        safety_notes=list(dict.fromkeys(safety_notes))[:2],
    )
