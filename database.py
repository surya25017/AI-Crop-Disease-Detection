"""Database initialization, MySQL connectivity handling, and agricultural seed data."""

from __future__ import annotations

import logging
from pathlib import Path

from flask import Flask
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from models import Crop, Disease, DiseaseTreatment, User, db

logger = logging.getLogger(__name__)

SAFETY_NOTE_EN = (
    "Always verify disease diagnosis with your local agricultural extension officer or university "
    "plant clinic before applying chemical products. Read and follow the registered product label "
    "for your region, wear appropriate personal protective equipment (PPE), and observe pre-harvest "
    "intervals. Never mix unapproved chemicals or exceed label recommendations."
)

SAFETY_NOTE_TA = (
    "இரசாயனப் பொருட்களைப் பயன்படுத்துவதற்கு முன்பு எப்போதும் உங்கள் உள்ளூர் வேளாண் விரிவாக்க அலுவலர் "
    "அல்லது வேளாண்மைப் பல்கலைக்கழகப் பயிர் மருத்துவமனையில் நோயை உறுதி செய்யவும். உங்கள் பகுதிக்குப் பதிவு "
    "செய்யப்பட்ட தயாரிப்பு லேபிளைப் படித்துப் பின்பற்றவும், பாதுகாப்பு உபகரணங்களை அணியவும், அறுவடைக்கு "
    "முந்தைய காத்திருப்பு காலத்தைப் பின்பற்றவும்."
)

SEED_CROPS = [
    {
        "name": "Tomato",
        "name_ta": "தக்காளி",
        "scientific_name": "Solanum lycopersicum",
        "description": (
            "One of the most widely cultivated horticultural crops worldwide. Susceptible to "
            "fungal, bacterial, viral, and mite issues especially under humid or warm conditions."
        ),
        "description_ta": (
            "உலகம் முழுவதும் அதிகமாகப் பயிரிடப்படும் முக்கியக் காய்கறிப் பயிர். ஈரப்பதம் மற்றும் வெப்பமான "
            "சூழ்நிலைகளில் பூஞ்சை, பாக்டீரியா, வைரஸ் மற்றும் சிலந்தி நோய்களால் எளிதில் பாதிக்கப்படலாம்."
        ),
        "season": "Kharif, Rabi & Summer",
        "climate": "Warm (20–30°C), moderate humidity, well-drained loamy soil",
        "image_icon": "fa-apple-whole",
    },
    {
        "name": "Potato",
        "name_ta": "உருளைக்கிழங்கு",
        "scientific_name": "Solanum tuberosum",
        "description": (
            "A staple tuber crop grown in cool to moderate climates. Foliar blights can rapidly "
            "reduce canopy area and tuber yield when left unmanaged."
        ),
        "description_ta": (
            "குளிர் மற்றும் மிதமான காலநிலையில் வளரும் முக்கிய கிழங்குப் பயிர். இலைக்கருகல் நோய்களை "
            "நேரத்தில் கட்டுப்படுத்தாவிட்டால் மகசூல் கடுமையாகக் குறையும்."
        ),
        "season": "Rabi / Cool Season",
        "climate": "Cool (15–22°C), well-aerated sandy loam soil",
        "image_icon": "fa-seedling",
    },
    {
        "name": "Pepper (Bell)",
        "name_ta": "குடைமிளகாய்",
        "scientific_name": "Capsicum annuum",
        "description": (
            "High-value vegetable crop cultivated in open fields and protected structures. "
            "Prone to bacterial spot during warm, rainy weather with splashing irrigation."
        ),
        "description_ta": (
            "திறந்தவெளி மற்றும் பசுமைக் குடில்களில் பயிரிடப்படும் அதிக மதிப்புடைய காய்கறிப் பயிர். "
            "மழைக்காலத்திலும் தெளிப்பு நீர்ப்பாசனத்திலும் பாக்டீரியா புள்ளி நோய் எளிதில் பரவும்."
        ),
        "season": "Year-round (protected) / Kharif & Rabi",
        "climate": "Warm-temperate (20–28°C), fertile well-drained soil",
        "image_icon": "fa-pepper-hot",
    },
]

SEED_DISEASES = [
    # --- Bell Pepper ---
    {
        "crop": "Pepper (Bell)",
        "model_class_name": "Pepper__bell___Bacterial_spot",
        "name": "Bell Pepper Bacterial Spot",
        "name_ta": "குடைமிளகாய் பாக்டீரியா புள்ளி நோய்",
        "is_healthy": False,
        "severity_level": "High",
        "description": (
            "Bacterial spot caused by Xanthomonas species produces water-soaked spots on leaves "
            "and fruits that later turn dark brown or necrotic, leading to severe defoliation and "
            "reduced marketable fruit quality."
        ),
        "description_ta": (
            "சாந்தோமோனாஸ் (Xanthomonas) பாக்டீரியாவால் ஏற்படும் இந்நோய் இலைகள் மற்றும் காய்களில் நீர்க்கசிவான "
            "புள்ளிகளை உருவாக்கி பின்னர் கருமை நிறப் புள்ளிகளாக மாறி இலை உதிர்வை ஏற்படுத்தும்."
        ),
        "symptoms": (
            "Small, water-soaked circular spots on lower leaves that enlarge and turn dark brown "
            "with yellow halos; raised, corky scabs on fruits; premature leaf yellowing and drop."
        ),
        "symptoms_ta": (
            "கீழ் இலைகளில் சிறிய நீர்க்கசிவான வட்டப் புள்ளிகள் தோன்றி மஞ்சள் வளையத்துடன் அடர் பழுப்பாக மாறும்; "
            "காய்களில் சொரசொரப்பான புள்ளிகள்; முன்கூட்டியே இலைகள் மஞ்சளாகி உதிர்தல்."
        ),
        "causes": (
            "Xanthomonas euvesicatoria / X. perforans bacteria spread via contaminated seed, "
            "rain splash, overhead irrigation, and infected crop debris in warm, humid weather."
        ),
        "causes_ta": (
            "நோயுற்ற விதைகள், மழைநீர் தெறிப்பு, மேல்நிலை நீர்ப்பாசனம் மற்றும் முந்தைய பயிர் கழிவுகள் வழியாக "
            "வெப்பமும் ஈரப்பதமும் அதிகமான சூழலில் பரவுகிறது."
        ),
        "prevention_methods": (
            "Use certified disease-free seed and resistant cultivars, practice a 2–3 year rotation "
            "away from solanaceous crops, avoid working in wet fields, and switch to drip irrigation."
        ),
        "prevention_methods_ta": (
            "சான்றளிக்கப்பட்ட நோயற்ற விதைகள் மற்றும் எதிர்ப்புத் திறன் கொண்ட ரகங்களைப் பயன்படுத்தவும்; "
            "2–3 ஆண்டுகள் பயிர் சுழற்சி செய்யவும்; சொட்டு நீர்ப்பாசனத்தைத் தேர்வு செய்யவும்."
        ),
        "treatment": {
            "management_practices": (
                "Immediately remove and destroy severely infected leaves or plants away from the field. "
                "Sanitize pruning tools and stakes between rows. Maintain wide plant spacing to speed "
                "foliage drying after dew or rain."
            ),
            "management_practices_ta": (
                "கடுமையாகப் பாதிக்கப்பட்ட இலைகள் மற்றும் செடிகளை உடனடியாக அகற்றி அழிக்கவும். "
                "கத்தரிப்பு கருவிகளை சுத்தம் செய்யவும். காற்றோட்டம் கிடைக்கப் போதிய இடைவெளி பராமரிக்கவும்."
            ),
            "organic_treatment": (
                "Apply preventive biologicals such as Bacillus subtilis-based bio-fungicides/bactericides "
                "or copper-based organic protectants permitted by local organic certification rules. "
                "Neem oil sprays can help reduce secondary pest vectors but do not cure bacterial infections."
            ),
            "organic_treatment_ta": (
                "பாசில்லஸ் சப்டிலிஸ் (Bacillus subtilis) உயிரியல் கட்டுப்பாட்டுப் பொருட்களைத் தடுப்பு நடவடிக்கையாகப் "
                "பயன்படுத்தலாம். உள்ளூர் இயற்கை வேளாண்மை விதிமுறைகளுக்கு உட்பட்ட செம்பு அடிப்படையிலான தடுப்பான்களை "
                "ஆலோசனையுடன் பயன்படுத்தவும்."
            ),
            "chemical_guidance": (
                "Fixed copper bactericides (FRAC M01) are commonly used as protective sprays during "
                "high-risk wet weather; resistance management recommends pairing with authorized protectants "
                "per local extension advice. Never rely on antibiotics unless legally authorized in your "
                "jurisdiction. Follow the registered product label rather than informal dosage advice."
            ),
            "chemical_guidance_ta": (
                "மழை மற்றும் ஈரப்பதம் அதிகமான காலங்களில் உள்ளூர் வேளாண் ஆலோசனைப்படி செம்பு (Copper, FRAC M01) "
                "அடிப்படையிலான பாதுகாப்புத் தெளிப்புகள் பரிந்துரைக்கப்படுகின்றன. பதிவு செய்யப்பட்ட லேபிள் "
                "அறிவுரைகளை மட்டுமே பின்பற்றவும்."
            ),
            "preventive_practices": (
                "Rotate away from tomato, potato, and pepper for at least 3 years; clear nightshade weeds; "
                "use plastic or organic mulch to stop soil splash onto lower leaves."
            ),
            "preventive_practices_ta": (
                "தக்காளி, உருளைக்கிழங்கு மற்றும் மிளகாய் ஆகியவற்றுடன் 3 ஆண்டுகளுக்குத் தொடர்ந்து பயிரிடுவதைத் "
                "தவிர்க்கவும்; களைகளை அகற்றி மூடாக்கு இடவும்."
            ),
            "irrigation_care": (
                "Use drip or furrow irrigation at the base of the plants instead of overhead sprinklers. "
                "Water early in the morning so any incidental moisture evaporates rapidly."
            ),
            "irrigation_care_ta": (
                "மேல்நிலை தெளிப்பு நீர்ப்பாசனத்தைத் தவிர்த்து சொட்டு நீர்ப்பாசனம் செய்யவும். "
                "காலை வேளையில் நீர் பாய்ச்சுவதால் ஈரப்பதம் விரைவாகக் காயும்."
            ),
            "reviewed_source": "University Extension Solanaceae IPM Guide (USDA / TNAU-aligned principles)",
        },
    },
    {
        "crop": "Pepper (Bell)",
        "model_class_name": "Pepper__bell___healthy",
        "name": "Healthy Bell Pepper",
        "name_ta": "ஆரோக்கியமான குடைமிளகாய்",
        "is_healthy": True,
        "severity_level": "None",
        "description": (
            "The uploaded bell pepper leaf shows normal green coloration and structure with no "
            "visible signs of foliar disease or pest injury."
        ),
        "description_ta": (
            "இந்தக் குடைமிளகாய் இலை ஆரோக்கியமான பச்சை நிறத்துடன் உள்ளது; நோய்க் குறிகளோ பூச்சித் "
            "தாக்குதல் அறிகுறிகளோ காணப்படவில்லை."
        ),
        "symptoms": "Uniform deep-green leaf blade, smooth edges, healthy turgor, no lesions or spots.",
        "symptoms_ta": "சீரான அடர் பச்சை நிற இலை, மென்மையான விளிம்புகள், புள்ளிகள் அல்லது வாடல் இல்லை.",
        "causes": "No pathogen detected. Good field hygiene, balanced nutrition, and proper irrigation.",
        "causes_ta": "நோய்க்கிருமி இல்லை. நல்ல வயல் சுகாதாரம், சமச்சீர் ஊட்டச்சத்து மற்றும் சரியான நீர்ப்பாசனம்.",
        "prevention_methods": (
            "Continue routine weekly scouting, maintain balanced NPK and calcium nutrition, "
            "and sustain clean mulched beds."
        ),
        "prevention_methods_ta": (
            "வாராந்திர பயிர் கண்காணிப்பைத் தொடரவும், சமச்சீர் ஊட்டச்சத்து மற்றும் தூய்மையான மூடாக்கைப் "
            "பராமரிக்கவும்."
        ),
        "treatment": {
            "management_practices": "No disease treatment required. Continue monitoring lower leaves and undersides weekly.",
            "management_practices_ta": "சிகிச்சை தேவையில்லை. வாரம் ஒருமுறை கீழ் இலைகளையும் அடிப்பகுதியையும் கண்காணிக்கவும்.",
            "organic_treatment": "Apply compost or vermicompost top-dressing to maintain soil microbial vigor and plant resilience.",
            "organic_treatment_ta": "மண் வளத்தைக் காக்க மண்புழு உரம் அல்லது தொழு உரம் இடலாம்.",
            "chemical_guidance": "No chemical sprays are needed on healthy foliage. Avoid unnecessary preventive pesticide applications.",
            "chemical_guidance_ta": "ஆரோக்கியமான பயிருக்கு இரசாயனத் தெளிப்பு தேவையில்லை.",
            "preventive_practices": "Keep pathways weed-free, prune lower senescing leaves gently, and disinfect tools between plots.",
            "preventive_practices_ta": "களைகளை நீக்கி சுத்தமாகப் பராமரிக்கவும்; கருவிகளை சுத்தமாக வைத்திருக்கவும்.",
            "irrigation_care": "Maintain consistent soil moisture using drip irrigation to prevent blossom-end rot and leaf stress.",
            "irrigation_care_ta": "சொட்டு நீர்ப்பாசனம் மூலம் சீரான மண் ஈரப்பதத்தைப் பராமரிக்கவும்.",
            "reviewed_source": "Good Agricultural Practices (GAP) Reference",
        },
    },
    # --- Potato ---
    {
        "crop": "Potato",
        "model_class_name": "Potato___Early_blight",
        "name": "Potato Early Blight",
        "name_ta": "உருளைக்கிழங்கு ஆரம்ப இலைக்கருகல் நோய்",
        "is_healthy": False,
        "severity_level": "Moderate",
        "description": (
            "A common fungal disease caused by Alternaria solani that typically appears on older, "
            "lower leaves first, producing classic concentric target-like dark brown rings."
        ),
        "description_ta": (
            "ஆல்டர்நேரியா சொலானி (Alternaria solani) பூஞ்சையால் ஏற்படும் இந்நோய் முதலில் பழைய கீழ் "
            "இலைகளில் வட்ட வளையங்களுடன் கூடிய அடர் பழுப்புப் புள்ளிகளாகத் தோன்றும்."
        ),
        "symptoms": (
            "Dark brown circular lesions with concentric 'bullseye' rings on older foliage, "
            "surrounded by yellow chlorotic tissue. Severe cases cause leaf blight and premature death."
        ),
        "symptoms_ta": (
            "வயதான இலைகளில் வட்ட வளையங்களுடன் (bullseye) கூடிய பழுப்புப் புள்ளிகள், சுற்றிலும் மஞ்சள் "
            "நிறம்; கடுமையானால் இலைகள் கருகி உலர்ந்துவிடும்."
        ),
        "causes": (
            "Alternaria solani surviving in crop residue and soil; favored by warm temperatures "
            "(24–29°C), alternating wet and dry periods, and plant nutrient stress."
        ),
        "causes_ta": (
            "மண் மற்றும் பயிர் கழிவுகளில் வாழும் Alternaria solani பூஞ்சை; வெப்பமான மற்றும் "
            "ஈரப்பதம்-வறட்சி மாறிவரும் சூழலிலும் ஊட்டச்சத்துக் குறைபாட்டிலும் பரவுகிறது."
        ),
        "prevention_methods": (
            "Plant certified seed tubers, maintain adequate nitrogen and potassium fertility, "
            "remove post-harvest vines, and rotate crops for 2–3 years."
        ),
        "prevention_methods_ta": (
            "சான்றளிக்கப்பட்ட விதைக் கிழங்குகளைப் பயன்படுத்தவும், சமச்சீர் தழைச்சத்து-சாம்பல் சத்து அளிக்கவும், "
            "பயிர் சுழற்சியைப் பின்பற்றவும்."
        ),
        "treatment": {
            "management_practices": (
                "Scout older lower foliage weekly starting before row closure. Remove heavily blighted "
                "lower leaves to lower spore load and improve canopy ventilation."
            ),
            "management_practices_ta": (
                "பயிர் வளர்ச்சியின் ஆரம்பத்திலிருந்து கீழ் இலைகளைக் கண்காணிக்கவும். அதிகமாகக் கருகிய "
                "இலைகளை அகற்றி காற்றோட்டத்தை மேம்படுத்தவும்."
            ),
            "organic_treatment": (
                "Preventive sprays of Trichoderma viride or Bacillus subtilis bio-fungicides and "
                "permitted copper-based protectants help slow lesion spread in organic fields."
            ),
            "organic_treatment_ta": (
                "டிரைக்கோடெர்மா விரிடி (Trichoderma viride) அல்லது பாசில்லஸ் சப்டிலிஸ் உயிரியல் பூஞ்சைக் "
                "கொல்லிகளைத் தடுப்புத் தெளிப்பாகப் பயன்படுத்தலாம்."
            ),
            "chemical_guidance": (
                "Protectant fungicides (e.g., FRAC M03 or M05 classes) or locally registered systemic "
                "fungicides rotated across different FRAC modes of action may be recommended when disease "
                "thresholds are reached. Consult local agricultural extension services and strictly obey "
                "registered product labels."
            ),
            "chemical_guidance_ta": (
                "நோய் தீவிரம் அதிகரிக்கும்போது, எதிர்ப்புத் திறன் உருவாவதைத் தவிர்க்க வெவ்வேறு FRAC குழுப் "
                "பூஞ்சைக் கொல்லிகளை வேளாண் அலுவலர் ஆலோசனைப்படி சுழற்சி முறையில் பயன்படுத்தவும்."
            ),
            "preventive_practices": (
                "Avoid planting potatoes adjacent to tomato fields; bury or compost diseased foliage away "
                "from seed beds; ensure tubers are fully cured before storage."
            ),
            "preventive_practices_ta": (
                "தக்காளி வயல்களுக்கு அருகில் உருளைக்கிழங்கு பயிரிடுவதைத் தவிர்க்கவும்; நோயுற்ற கழிவுகளை "
                "அகற்றவும்; சேமிப்பிற்கு முன் கிழங்குகளை நன்கு உலர்த்தவும்."
            ),
            "irrigation_care": (
                "Minimize prolonged leaf wetness by irrigating at soil level in the morning. Avoid "
                "drought stress, which increases susceptibility to Alternaria."
            ),
            "irrigation_care_ta": (
                "இலைகளில் ஈரப்பதம் நீண்ட நேரம் தங்காதவாறு காலை வேளையில் மண் மட்டத்தில் நீர்ப்பாசனம் "
                "செய்யவும்; வறட்சி அழுத்தத்தைத் தவிர்க்கவும்."
            ),
            "reviewed_source": "CIP & University Extension Potato Disease Management Guidelines",
        },
    },
    {
        "crop": "Potato",
        "model_class_name": "Potato___Late_blight",
        "name": "Potato Late Blight",
        "name_ta": "உருளைக்கிழங்கு பின்பருவ இலைக்கருகல் நோய்",
        "is_healthy": False,
        "severity_level": "Critical",
        "description": (
            "A devastating water-mold (oomycete) disease caused by Phytophthora infestans. Under cool, "
            "wet conditions it can destroy entire potato canopies within days and infect tubers."
        ),
        "description_ta": (
            "பைட்டோப்தோரா இன்பெஸ்டான்ஸ் (Phytophthora infestans) என்ற நீர்-பூஞ்சையால் ஏற்படும் மிக "
            "ஆபத்தான நோய். குளிரும் ஈரமும் உள்ள சூழலில் சில நாட்களிலேயே முழுப் பயிரையும் அழித்துவிடும்."
        ),
        "symptoms": (
            "Pale green to dark water-soaked irregular blotches starting at leaf tips or edges, "
            "rapidly turning brown-black; delicate white fuzzy spore growth on leaf undersides in "
            "humid mornings; firm reddish-brown rot inside tubers."
        ),
        "symptoms_ta": (
            "இலை நுனி மற்றும் விளிம்புகளில் வெளிர் பச்சையிலிருந்து கருமை நிற நீர்க்கசிவான திட்டுகள்; "
            "ஈரமான காலை வேளைகளில் இலை அடிப்பகுதியில் வெள்ளைப் பூஞ்சை வளர்ச்சி; கிழங்குகளில் பழுப்பு அழுகல்."
        ),
        "causes": (
            "Phytophthora infestans thriving in cool (12–20°C), foggy, rainy, or heavily dewy weather; "
            "windborne spores travel long distances between fields."
        ),
        "causes_ta": (
            "குளிர் (12–20°C), மூடுபனி மற்றும் தொடர் மழைக் காலங்களில் காற்றின் மூலம் நீண்ட தூரம் "
            "பரவும் Phytophthora infestans கிருமி."
        ),
        "prevention_methods": (
            "Use certified disease-free seed tubers and late-blight-resistant cultivars; eliminate "
            "volunteer potatoes and cull piles; hill soil well over tubers; monitor local blight alerts."
        ),
        "prevention_methods_ta": (
            "நோயற்ற சான்றளிக்கப்பட்ட விதைக் கிழங்குகள் மற்றும் எதிர்ப்புத் திறன் கொண்ட ரகங்களைப் பயன்படுத்தவும்; "
            "கிழங்குகள் மண்ணிற்குள் நன்கு மூடும்படி மண் அணைக்கவும்."
        ),
        "treatment": {
            "management_practices": (
                "Act urgently: remove and bag/destroy isolated infected plants immediately to halt spore "
                "dispersal. Alert neighboring growers and local extension services because late blight "
                "spreads rapidly by wind."
            ),
            "management_practices_ta": (
                "உடனடி நடவடிக்கை அவசியம்: பாதிக்கப்பட்ட செடிகளை அகற்றி பாதுகாப்பாக அழிக்கவும். "
                "காற்றால் வேகமாகப் பரவும் என்பதால் அருகிலுள்ள விவசாயிகளுக்கும் தகவல் அளிக்கவும்."
            ),
            "organic_treatment": (
                "Preventive organic copper protectants applied ahead of cool wet periods may offer "
                "partial suppression where legally allowed. Biologicals alone rarely control active "
                "outbreaks under severe weather."
            ),
            "organic_treatment_ta": (
                "குளிர் மற்றும் மழைக்காலம் தொடங்கும் முன்பு அனுமதிக்கப்பட்ட செம்பு அடிப்படையிலான இயற்கைத் "
                "தடுப்பான்கள் ஓரளவு பாதுகாப்பை அளிக்கலாம்."
            ),
            "chemical_guidance": (
                "Regional agricultural extension bulletins specify registered oomycete-targeted fungicides "
                "(protectant and curative FRAC groups) for active late blight risk. Alternate modes of "
                "action to delay resistance and follow official local labels strictly — do not use "
                "unverified dosage recipes."
            ),
            "chemical_guidance_ta": (
                "அங்கீகரிக்கப்பட்ட வேளாண் விரிவாக்க அறிவிப்புகளின்படி நீர்-பூஞ்சைக்கு எதிரான (oomycete-targeted) "
                "பூஞ்சைக் கொல்லிகளை FRAC சுழற்சி முறையிலும் தயாரிப்பு லேபிள் வழிகாட்டுதலின்படியும் பயன்படுத்தவும்."
            ),
            "preventive_practices": (
                "Destroy cull piles before planting; maintain good soil drainage; desiccate vines before "
                "harvest if blight is present to avoid tuber contamination."
            ),
            "preventive_practices_ta": (
                "விதைப்பிற்கு முன் கழிவுக் கிழங்குகளை அழிக்கவும்; நல்ல வடிகால் வசதியை ஏற்படுத்தவும்; "
                "நோய் இருந்தால் அறுவடைக்கு முன் தண்டுகளை அகற்றவும்."
            ),
            "irrigation_care": (
                "Avoid overhead irrigation during cool or overcast conditions. Schedule drip irrigation "
                "only when foliage dries rapidly."
            ),
            "irrigation_care_ta": (
                "குளிர் மற்றும் மேகமூட்டமான நாட்களில் மேல்நிலை நீர்ப்பாசனத்தை முற்றிலும் தவிர்க்கவும்."
            ),
            "reviewed_source": "International Potato Center (CIP) & Extension Late Blight Alert Protocols",
        },
    },
    {
        "crop": "Potato",
        "model_class_name": "Potato___healthy",
        "name": "Healthy Potato",
        "name_ta": "ஆரோக்கியமான உருளைக்கிழங்கு",
        "is_healthy": True,
        "severity_level": "None",
        "description": (
            "The potato leaf appears vigorous and free from early blight, late blight, or obvious "
            "nutrient deficiency lesions."
        ),
        "description_ta": (
            "இந்த உருளைக்கிழங்கு இலை ஆரோக்கியமாக உள்ளது; ஆரம்ப அல்லது பின்பருவ இலைக்கருகல் நோய்க் "
            "குறிகள் இல்லை."
        ),
        "symptoms": "Rich green compound leaflets, firm petioles, no dark rings or water-soaked patches.",
        "symptoms_ta": "வளமான பச்சை இலைகள், உறுதியான காம்புகள், கருப்பு வளையங்கள் அல்லது நீர்க்கசிவான புள்ளிகள் இல்லை.",
        "causes": "No pathogen detected. Strong canopy management and balanced moisture.",
        "causes_ta": "நோய்க்கிருமி இல்லை. நல்ல பயிர் பராமரிப்பு மற்றும் சீரான ஈரப்பதம்.",
        "prevention_methods": (
            "Continue hilling tubers to protect them from light and spores, scout regularly during "
            "cool wet weather, and follow a balanced fertilization plan."
        ),
        "prevention_methods_ta": (
            "கிழங்குகளைப் பாதுகாக்க மண் அணைத்தலைத் தொடரவும்; மழைக்காலங்களில் வழக்கமாகக் கண்காணிக்கவும்."
        ),
        "treatment": {
            "management_practices": "No treatment needed. Maintain routine weekly inspections for blight symptoms.",
            "management_practices_ta": "சிகிச்சை தேவையில்லை. வாரம் ஒருமுறை இலைக்கருகல் அறிகுறிகளைப் பரிசோதிக்கவும்.",
            "organic_treatment": "Maintain soil organic matter with well-rotted compost between crop cycles.",
            "organic_treatment_ta": "பயிர் சுழற்சியின்போது நன்கு மக்கிய தொழு உரத்தை இடவும்.",
            "chemical_guidance": "No fungicide needed while foliage stays healthy and local blight risk remains low.",
            "chemical_guidance_ta": "பயிர் ஆரோக்கியமாகவும் நோய் அபாயம் குறைவாகவும் இருக்கும்போது பூஞ்சைக் கொல்லி தேவையில்லை.",
            "preventive_practices": "Keep fields weed-free and ensure well-drained ridges.",
            "preventive_practices_ta": "வயலைக் களையின்றி வைத்து, நல்ல வடிகால் கொண்ட பார்களைப் பராமரிக்கவும்.",
            "irrigation_care": "Provide steady root-zone moisture without waterlogging the ridges.",
            "irrigation_care_ta": "நீர் தேங்காமல் வேர்ப் பகுதியில் சீரான ஈரப்பதத்தை வழங்கவும்.",
            "reviewed_source": "Good Agricultural Practices (GAP) Reference",
        },
    },
    # --- Tomato ---
    {
        "crop": "Tomato",
        "model_class_name": "Tomato_Bacterial_spot",
        "name": "Tomato Bacterial Spot",
        "name_ta": "தக்காளி பாக்டீரியா புள்ளி நோய்",
        "is_healthy": False,
        "severity_level": "High",
        "description": (
            "A serious bacterial disease affecting tomato leaves, stems, and fruits. Heavy defoliation "
            "exposes fruits to sunscald and markedly cuts yield."
        ),
        "description_ta": (
            "தக்காளி இலைகள், தண்டுகள் மற்றும் காய்களைப் பாதிக்கும் முக்கிய பாக்டீரியா நோய். "
            "அதிக இலை உதிர்வால் காய்கள் வெயிலால் பாதிக்கப்பட்டு மகசூல் குறையும்."
        ),
        "symptoms": (
            "Numerous small, dark, water-soaked spots on leaves that may coalesce into scorched patches "
            "with yellow margins; dark scabby raised spots on green fruits."
        ),
        "symptoms_ta": (
            "இலைகளில் சிறிய கருமையான நீர்க்கசிவான புள்ளிகள் தோன்றி மஞ்சள் விளிம்புடன் கருகிய பகுதிகளாக "
            "இணையும்; பச்சைக் காய்களில் சொரசொரப்பான கருப்புப் புள்ளிகள்."
        ),
        "causes": "Xanthomonas bacteria spread by seed, rain splash, wind-driven moisture, and contaminated tools.",
        "causes_ta": "நோயுற்ற விதை, மழைநீர் தெறிப்பு மற்றும் சுத்தமில்லாத கருவிகள் மூலம் பரவும் Xanthomonas பாக்டீரியா.",
        "prevention_methods": (
            "Use disease-free transplants, resistant varieties where available, drip irrigation, and "
            "strict sanitation with 3-year crop rotation."
        ),
        "prevention_methods_ta": (
            "நோயற்ற நாற்றுகள், சொட்டு நீர்ப்பாசனம், தூய்மையான கருவிகள் மற்றும் 3 ஆண்டு பயிர் சுழற்சியைப் பின்பற்றவும்."
        ),
        "treatment": {
            "management_practices": "Remove infected lower leaves and severely affected plants early; avoid pruning or harvesting when plants are wet.",
            "management_practices_ta": "பாதிக்கப்பட்ட கீழ் இலைகளை உடனே அகற்றவும்; இலைகள் ஈரமாக இருக்கும்போது வேலை செய்வதைத் தவிர்க்கவும்.",
            "organic_treatment": "Preventive applications of Bacillus subtilis bio-protectants and permitted organic copper sprays help slow spread.",
            "organic_treatment_ta": "பாசில்லஸ் சப்டிலிஸ் மற்றும் அனுமதிக்கப்பட்ட இயற்கை செம்புத் தடுப்பான்களைத் தடுப்பு முறையில் பயன்படுத்தலாம்.",
            "chemical_guidance": "Extension specialists generally recommend protective copper-based products (FRAC M01) in high-risk humid weather following local label instructions. Avoid unverified mixes.",
            "chemical_guidance_ta": "ஈரப்பதம் அதிகமான காலங்களில் வேளாண் அலுவலர் ஆலோசனைப்படி செம்பு (FRAC M01) பாதுகாப்புத் தெளிப்புகளை லேபிள் வழிகாட்டுதலுடன் பயன்படுத்தவும்.",
            "preventive_practices": "Mulch beds to reduce soil splash; stake and prune for airflow; clear all solanaceous crop debris after harvest.",
            "preventive_practices_ta": "மண் தெறிப்பைத் தவிர்க்க மூடாக்கு இடவும்; செடிகளுக்குக் குச்சி ஊன்றி காற்றோட்டம் அளிக்கவும்.",
            "irrigation_care": "Switch strictly to drip irrigation at the soil surface and water in the morning.",
            "irrigation_care_ta": "சொட்டு நீர்ப்பாசனத்தை மட்டும் காலை வேளையில் பயன்படுத்தவும்.",
            "reviewed_source": "University Extension Tomato IPM Handbook",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato_Early_blight",
        "name": "Tomato Early Blight",
        "name_ta": "தக்காளி ஆரம்ப இலைக்கருகல் நோய்",
        "is_healthy": False,
        "severity_level": "Moderate",
        "description": (
            "Caused by Alternaria solani, early blight produces dark target-like lesions starting on "
            "lower older leaves and can progress upward, reducing fruit yield and causing collar rot."
        ),
        "description_ta": (
            "Alternaria solani பூஞ்சையால் ஏற்படும் இந்நோய் முதலில் பழைய கீழ் இலைகளில் வட்ட "
            "வளையப் புள்ளிகளை ஏற்படுத்தி படிப்படியாக மேல் நோக்கிப் பரவும்."
        ),
        "symptoms": "Circular dark brown spots with concentric rings ('target spots'), surrounding yellow halo, yellowing and dropping of older lower leaves.",
        "symptoms_ta": "வட்ட வளையங்களுடன் கூடிய அடர் பழுப்புப் புள்ளிகள், சுற்றிலும் மஞ்சள் நிறம், கீழ் இலைகள் மஞ்சளாகி உதிர்தல்.",
        "causes": "Fungal spores surviving in soil and debris; favored by warm humid weather and heavy fruiting stress.",
        "causes_ta": "மண் மற்றும் பயிர் கழிவுகளில் உள்ள பூஞ்சை வித்துக்கள்; வெப்பமும் ஈரப்பதமும் அதிகமான சூழல்.",
        "prevention_methods": "Stake plants, apply mulch, rotate away from solanaceous crops, and maintain balanced plant nutrition.",
        "prevention_methods_ta": "பந்தல் அல்லது குச்சி ஊன்றுதல், மூடாக்கு இடுதல், பயிர் சுழற்சி மற்றும் சமச்சீர் உர நிர்வாகம்.",
        "treatment": {
            "management_practices": "Prune the bottom 15–30 cm of leaves once established to keep foliage off the soil and enhance airflow.",
            "management_practices_ta": "கீழ் இலைகள் மண்ணைத் தொடாதவாறு கத்தரித்து காற்றோட்டத்தை அதிகரிக்கவும்.",
            "organic_treatment": "Use Trichoderma-enriched compost, neem-based botanicals for stress support, and Bacillus subtilis or permitted copper protectants.",
            "organic_treatment_ta": "டிரைக்கோடெர்மா செறிவூட்டப்பட்ட உரம் மற்றும் பாசில்லஸ் சப்டிலிஸ் உயிரியல் தெளிப்புகளைப் பயன்படுத்தலாம்.",
            "chemical_guidance": "Protectant or locally registered rotating fungicides (different FRAC groups) may be used when environmental risk is high. Follow registered local product labels and pre-harvest intervals.",
            "chemical_guidance_ta": "நோய் அபாயம் அதிகமாக இருக்கும்போது வெவ்வேறு FRAC குழுப் பூஞ்சைக் கொல்லிகளை வேளாண் ஆலோசனைப்படி சுழற்சி முறையில் பயன்படுத்தவும்.",
            "preventive_practices": "Space plants properly, remove infected crop residue at season's end, and select tolerant hybrids.",
            "preventive_practices_ta": "சரியான இடைவெளி விட்டு நடவும்; அறுவடைக்குப் பின் நோயுற்ற செடிகளை அகற்றவும்.",
            "irrigation_care": "Water consistently at the root zone in the morning; avoid wetting the foliage.",
            "irrigation_care_ta": "காலை வேளையில் வேர்ப் பகுதியில் சீராக நீர் பாய்ச்சவும்; இலைகளை நனைப்பதைத் தவிர்க்கவும்.",
            "reviewed_source": "University Extension Tomato Early Blight Guide",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato_Late_blight",
        "name": "Tomato Late Blight",
        "name_ta": "தக்காளி பின்பருவ இலைக்கருகல் நோய்",
        "is_healthy": False,
        "severity_level": "Critical",
        "description": (
            "A rapidly spreading oomycete disease caused by Phytophthora infestans. In cool, wet "
            "conditions it destroys leaves, stems, and fruits within days."
        ),
        "description_ta": (
            "Phytophthora infestans என்ற நீர்-பூஞ்சையால் மிக வேகமாகப் பரவும் ஆபத்தான நோய். "
            "குளிர் மற்றும் மழைக்காலங்களில் இலை, தண்டு மற்றும் காய்களைச் சில நாட்களில் அழித்துவிடும்."
        ),
        "symptoms": "Large irregular pale green to dark water-soaked patches on leaves; white downy growth under leaves in humid weather; dark greasy firm rot on green fruits.",
        "symptoms_ta": "இலைகளில் பெரிய ஒழுங்கற்ற நீர்க்கசிவான திட்டுகள்; ஈரமான சூழலில் இலை அடிப்பகுதியில் வெள்ளைப் பூஞ்சை; பச்சைக் காய்களில் அடர் பழுப்பு அழுகல்.",
        "causes": "Phytophthora infestans spores carried by wind and rain in cool, humid weather.",
        "causes_ta": "குளிர் மற்றும் ஈரப்பதமான காலநிலையில் காற்று மற்றும் மழையால் பரவும் Phytophthora infestans.",
        "prevention_methods": "Plant resistant varieties, avoid overhead watering, ensure wide spacing, and monitor regional late blight advisories.",
        "prevention_methods_ta": "எதிர்ப்புத் திறன் கொண்ட ரகங்களைப் பயிரிடவும்; மேல்நிலை நீர்ப்பாசனத்தைத் தவிர்க்கவும்.",
        "treatment": {
            "management_practices": "Immediately remove and seal infected plants in bags before spores blow to healthy crops. Do not compost late-blight material.",
            "management_practices_ta": "நோயுற்ற செடிகளை உடனே பிடுங்கிப் பாதுகாப்பாக அழிக்கவும்; அவற்றை உரமாக்க வேண்டாம்.",
            "organic_treatment": "Preventive organic copper protectants may slow onset before rain; active outbreaks require prompt sanitation and professional advice.",
            "organic_treatment_ta": "மழைக்கு முன் அனுமதிக்கப்பட்ட இயற்கை செம்புத் தடுப்பான்கள் ஓரளவு உதவலாம்; உடனடி வயல் சுத்தம் மிக அவசியம்.",
            "chemical_guidance": "Follow regional agricultural extension alerts for registered oomycete fungicides with FRAC rotation. Strict adherence to local labels and pre-harvest intervals is essential.",
            "chemical_guidance_ta": "வேளாண் விரிவாக்க அறிவிப்புகளின்படி அங்கீகரிக்கப்பட்ட நீர்-பூஞ்சைக் கொல்லிகளை FRAC சுழற்சி முறையில் லேபிள் வழிகாட்டுதலின்படி பயன்படுத்தவும்.",
            "preventive_practices": "Keep fields separate from potato plots; clean stakes and cages thoroughly between seasons.",
            "preventive_practices_ta": "உருளைக்கிழங்கு வயல்களிலிருந்து தள்ளிப் பயிரிடவும்; கம்பு மற்றும் கூண்டுகளை சுத்தம் செய்யவும்.",
            "irrigation_care": "Use drip irrigation exclusively; avoid evening watering.",
            "irrigation_care_ta": "சொட்டு நீர்ப்பாசனத்தை மட்டுமே பயன்படுத்தவும்; மாலை நேரத்தில் நீர் பாய்ச்சுவதைத் தவிர்க்கவும்.",
            "reviewed_source": "USDA / Extension Late Blight Management Network",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato_Leaf_Mold",
        "name": "Tomato Leaf Mold",
        "name_ta": "தக்காளி இலைப் பூஞ்சை நோய்",
        "is_healthy": False,
        "severity_level": "Moderate",
        "description": (
            "Fungal disease caused by Passalora fulva, especially common in greenhouses, polyhouses, "
            "and humid fields with poor air circulation."
        ),
        "description_ta": (
            "பசுமைக் குடில்கள் மற்றும் காற்றோட்டம் குறைவான ஈரப்பதமான வயல்களில் Passalora fulva "
            "பூஞ்சையால் ஏற்படும் நோய்."
        ),
        "symptoms": "Pale green to yellow patches on upper leaf surfaces; olive-green to grayish velvety mold directly underneath on the lower leaf surface.",
        "symptoms_ta": "இலையின் மேல் பகுதியில் வெளிர் பச்சை-மஞ்சள் திட்டுகள்; நேர் அடிப்பகுதியில் ஆலிவ் பச்சை அல்லது சாம்பல் நிறப் பூஞ்சைப் படலம்.",
        "causes": "High relative humidity (above 85%), warm temperatures, and stagnant airflow inside dense canopies.",
        "causes_ta": "85%-க்கும் அதிகமான ஈரப்பதம், வெப்பம் மற்றும் அடர்ந்த செடிகளில் காற்றோட்டமின்மை.",
        "prevention_methods": "Choose resistant cultivars, maximize greenhouse ventilation, reduce night humidity, and prune suckers to open the canopy.",
        "prevention_methods_ta": "எதிர்ப்பு ரகங்களைத் தேர்வு செய்யவும்; பசுமைக் குடிலில் நல்ல காற்றோட்டத்தையும் குறைந்த ஈரப்பதத்தையும் பராமரிக்கவும்.",
        "treatment": {
            "management_practices": "Lower humidity using vents or fans, prune overcrowded leaves, and remove infected foliage carefully to limit spore release.",
            "management_practices_ta": "காற்றோட்டத்தை அதிகரித்து ஈரப்பதத்தைக் குறைக்கவும்; அதிகமாகப் பாதிக்கப்பட்ட இலைகளை மெதுவாக அகற்றவும்.",
            "organic_treatment": "Potassium bicarbonate or Bacillus subtilis products approved for organic production can suppress early leaf mold growth.",
            "organic_treatment_ta": "இயற்கை வேளாண்மைக்கு அனுமதிக்கப்பட்ட பொட்டாசியம் பைகார்பனேட் அல்லது பாசில்லஸ் சப்டிலிஸ் பயன்படுத்தலாம்.",
            "chemical_guidance": "When cultural humidity control is insufficient, locally registered fungicides targeting leaf mold may be considered per extension advice, rotating FRAC groups to prevent resistance.",
            "chemical_guidance_ta": "ஈரப்பதக் கட்டுப்பாடு போதாதபோது உள்ளூர் வேளாண் அலுவலர் ஆலோசனைப்படி பதிவு செய்யப்பட்ட பூஞ்சைக் கொல்லிகளைப் பயன்படுத்தவும்.",
            "preventive_practices": "Sanitize polyhouse benches, trellises, and floors between crops; maintain wider plant spacing.",
            "preventive_practices_ta": "பயிர் சுழற்சியின்போது குடில் மற்றும் கம்புகளைக் கிருமிநீக்கம் செய்யவும்.",
            "irrigation_care": "Avoid overhead misting; irrigate strictly at the base in early morning hours.",
            "irrigation_care_ta": "மேல்நிலை தெளிப்பு நீர்ப்பாசனத்தைத் தவிர்த்து காலை நேரத்தில் அடிப்பகுதியில் நீர் பாய்ச்சவும்.",
            "reviewed_source": "Protected Cultivation Tomato Disease Management Guide",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato_Septoria_leaf_spot",
        "name": "Tomato Septoria Leaf Spot",
        "name_ta": "தக்காளி செப்டோரியா இலைப் புள்ளி நோய்",
        "is_healthy": False,
        "severity_level": "Moderate",
        "description": (
            "One of the most destructive foliar fungal diseases of tomato, caused by Septoria lycopersici. "
            "It rarely affects fruit directly but strips foliage, weakening plants and exposing fruits to sunscald."
        ),
        "description_ta": (
            "Septoria lycopersici பூஞ்சையால் ஏற்படும் தீவிர இலைப்புள்ளி நோய். இலைகள் அதிகமாக உதிர்வதால் "
            "செடிகள் பலவீனமடைந்து காய்கள் வெயிலால் பாதிக்கப்படும்."
        ),
        "symptoms": "Numerous small circular spots with grayish-white centers, dark brown borders, and tiny black fungal specks (pycnidia) visible in the center.",
        "symptoms_ta": "சாம்பல்-வெள்ளை மையமும் அடர் பழுப்பு விளிம்பும் கொண்ட பல சிறிய வட்டப் புள்ளிகள்; மையத்தில் மிகச் சிறிய கருப்புப் புள்ளிகள் (pycnidia).",
        "causes": "Septoria lycopersici overwintering on plant residue and weeds; splashed onto lower leaves by rain or watering.",
        "causes_ta": "பயிர் கழிவுகளிலும் களைகளிலும் வாழும் பூஞ்சை மழைநீர் மற்றும் நீர்ப்பாசனத் தெறிப்பு மூலம் பரவுகிறது.",
        "prevention_methods": "Mulch heavily, remove lower leaves touching soil, rotate away from tomato for 2–3 years, and control horsenettle/nightshade weeds.",
        "prevention_methods_ta": "மூடாக்கு இடவும், கீழ் இலைகளை அகற்றவும், 2–3 ஆண்டு பயிர் சுழற்சி மற்றும் களைக் கட்டுப்பாட்டைப் பின்பற்றவும்.",
        "treatment": {
            "management_practices": "Strip infected lower leaves promptly and discard them away from the garden or field; sanitize pruning shears after each plant.",
            "management_practices_ta": "பாதிக்கப்பட்ட கீழ் இலைகளை உடனே அகற்றி தூரத்தில் அழிக்கவும்; கத்தரிக்கோலைச் சுத்தம் செய்யவும்.",
            "organic_treatment": "Preventive sprays of permitted copper or sulfur-free organic protectants and Bacillus subtilis help reduce secondary spread.",
            "organic_treatment_ta": "அனுமதிக்கப்பட்ட இயற்கை செம்புத் தடுப்பான்கள் மற்றும் பாசில்லஸ் சப்டிலிஸ் தெளிப்புகளைத் தடுப்பு முறையில் பயன்படுத்தலாம்.",
            "chemical_guidance": "Protectant fungicides (e.g., FRAC M03/M05) or registered rotated fungicides recommended by local extension services help control outbreaks when applied early per label instructions.",
            "chemical_guidance_ta": "ஆரம்ப நிலையிலேயே வேளாண் ஆலோசனைப்படி அங்கீகரிக்கப்பட்ட பாதுகாப்புப் பூஞ்சைக் கொல்லிகளை லேபிள் வழிகாட்டுதலின்படி பயன்படுத்தவும்.",
            "preventive_practices": "Stake and trellis vertically for airflow; clean up all dead tomato vines after harvest.",
            "preventive_practices_ta": "செடிகளைக் குச்சி ஊன்றி வளர்க்கவும்; அறுவடைக்குப் பின் கழிவுகளை முழுமையாக அகற்றவும்.",
            "irrigation_care": "Water only at the soil line using drip lines or soaker hoses.",
            "irrigation_care_ta": "சொட்டு நீர்ப்பாசனம் மூலம் மண் மட்டத்தில் மட்டுமே நீர் பாய்ச்சவும்.",
            "reviewed_source": "University Extension Septoria Management Bulletin",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato_Spider_mites_Two_spotted_spider_mite",
        "name": "Two-Spotted Spider Mite Damage",
        "name_ta": "இரண்டு புள்ளி சிலந்திப் பேன் தாக்குதல்",
        "is_healthy": False,
        "severity_level": "Moderate",
        "description": (
            "Damage caused by Tetranychus urticae sap-feeding mites that thrive in hot, dry, dusty "
            "conditions. Heavy infestations lead to bronzed leaves, webbing, and plant decline."
        ),
        "description_ta": (
            "வெப்பம், வறட்சி மற்றும் தூசி நிறைந்த சூழலில் பெருகும் Tetranychus urticae சிலந்திப் பேன்களால் "
            "ஏற்படும் பாதிப்பு. அதிகத் தாக்குதலில் இலைகள் வெண்கல நிறமாக மாறி சிலந்தி வலைகள் தோன்றும்."
        ),
        "symptoms": "Tiny yellow or pale stippling dots across upper leaf surfaces, fine silky webbing on leaf undersides and tips, curled dusty bronzed leaves.",
        "symptoms_ta": "இலை மேல் பகுதியில் சிறிய மஞ்சள் புள்ளிகள், அடிப்பகுதியில் நுண்ணிய சிலந்தி வலைகள், இலைகள் சுருண்டு வெண்கல நிறமாதல்.",
        "causes": "Hot, dry weather, dust on leaves, drought stress, and broad-spectrum insecticide use that kills natural predators.",
        "causes_ta": "வெப்பமும் வறட்சியும், இலைகளில் தூசி, வறட்சி அழுத்தம் மற்றும் நன்மை செய்யும் பூச்சிகளை அழிக்கும் தேவையற்ற மருந்துத் தெளிப்பு.",
        "prevention_methods": "Conserve predatory mites and lady beetles, reduce field dust, avoid unnecessary broad-spectrum insecticides, and maintain steady moisture.",
        "prevention_methods_ta": "இயற்கை எதிரிப் பூச்சிகளைப் பாதுகாக்கவும், தூசியைக் குறைக்கவும், தேவையற்ற பூச்சிக்கொல்லிகளைத் தவிர்க்கவும்.",
        "treatment": {
            "management_practices": "Inspect leaf undersides with a hand lens. Prune heavily webbed terminals and wash dust off small plantings using gentle water mist early in the day.",
            "management_practices_ta": "இலை அடிப்பகுதியை உருப்பெருக்கியுடன் பரிசோதிக்கவும். வலை அதிகம் உள்ள பகுதிகளை அகற்றவும்.",
            "organic_treatment": "Insecticidal soap, horticultural oil, or neem-oil-based products targeting mites (sprayed thoroughly on leaf undersides in cool hours) plus biological releases of predatory mites (Phytoseiulus persimilis).",
            "organic_treatment_ta": "வேப்பெண்ணெய் அல்லது பூச்சிக்கொல்லி சோப்புக் கரைசலை குளிர்ந்த நேரத்தில் இலை அடிப்பகுதியில் நன்கு தெளிக்கலாம்; இயற்கை எதிரிச் சிலந்திகளைப் பயன்படுத்தலாம்.",
            "chemical_guidance": "If economic thresholds are exceeded, selective miticides (IRAC groups registered for mites) should be rotated under extension guidance to protect beneficial insects and prevent resistance.",
            "chemical_guidance_ta": "பாதிப்பு அதிகமானால் நன்மை செய்யும் பூச்சிகளுக்குப் பாதுகாப்பான தேர்ந்தெடுக்கப்பட்ட சிலந்தி மருந்துகளை வேளாண் அலுவலர் ஆலோசனைப்படி சுழற்சி முறையில் பயன்படுத்தவும்.",
            "preventive_practices": "Keep weeds around field borders trimmed; use mulch to reduce dust kicked up by wind.",
            "preventive_practices_ta": "வயல் வரப்புக் களைகளைக் கட்டுப்படுத்தவும்; தூசியைக் குறைக்க மூடாக்கு இடவும்.",
            "irrigation_care": "Avoid water-stressing plants during heatwaves; consistent drip irrigation improves plant resilience.",
            "irrigation_care_ta": "வெயில் காலங்களில் வறட்சி அழுத்தம் ஏற்படாமல் சீரான சொட்டு நீர்ப்பாசனம் செய்யவும்.",
            "reviewed_source": "Integrated Pest Management (IPM) Tomato Mite Guidelines",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato__Target_Spot",
        "name": "Tomato Target Spot",
        "name_ta": "தக்காளி இலக்குப் புள்ளி நோய்",
        "is_healthy": False,
        "severity_level": "Moderate",
        "description": (
            "Fungal leaf and fruit disease caused by Corynespora cassiicola. Named for its dark "
            "brown concentric rings, it thrives in warm, humid tropical and subtropical climates."
        ),
        "description_ta": (
            "Corynespora cassiicola பூஞ்சையால் வெப்பமும் ஈரப்பதமும் கொண்ட பகுதிகளில் ஏற்படும் நோய். "
            "அடர் பழுப்பு வட்ட வளையப் புள்ளிகள் இதன் முக்கிய அடையாளம்."
        ),
        "symptoms": "Small pinpoint spots enlarging into circular brown lesions with pale centers and concentric rings; may also cause sunken spots on fruits.",
        "symptoms_ta": "சிறிய புள்ளிகள் பெரிதாகி வெளிர் மையம் மற்றும் வட்ட வளையங்களுடன் அடர் பழுப்புப் புள்ளிகளாக மாறும்; காய்களிலும் குழிவான புள்ளிகள்.",
        "causes": "Corynespora cassiicola spores favored by high humidity, frequent rain, and dense warm foliage.",
        "causes_ta": "அதிக ஈரப்பதம், தொடர் மழை மற்றும் அடர்ந்த வெப்பமான செடி அமைப்பு.",
        "prevention_methods": "Increase spacing, prune dense inner foliage for airflow, rotate crops, and sanitize greenhouse structures.",
        "prevention_methods_ta": "இடைவெளியை அதிகரிக்கவும், அடர்ந்த இலைகளைக் கத்தரிக்கவும், பயிர் சுழற்சி செய்யவும்.",
        "treatment": {
            "management_practices": "Remove infected lower leaves early and keep weeds under control to improve air exchange across rows.",
            "management_practices_ta": "பாதிக்கப்பட்ட கீழ் இலைகளை உடனே அகற்றி, வரிசைகளுக்கு இடையே காற்றோட்டத்தைப் பராமரிக்கவும்.",
            "organic_treatment": "Biological protectants such as Bacillus subtilis or Trichoderma products applied preventively can help suppress spore germination.",
            "organic_treatment_ta": "பாசில்லஸ் சப்டிலிஸ் அல்லது டிரைக்கோடெர்மா உயிரியல் தடுப்பான்களைத் தடுப்பு முறையில் பயன்படுத்தலாம்.",
            "chemical_guidance": "Protectant and registered rotational fungicides targeting Corynespora may be applied according to local agricultural extension guidance and product labels.",
            "chemical_guidance_ta": "உள்ளூர் வேளாண் விரிவாக்க ஆலோசனை மற்றும் லேபிள் வழிகாட்டுதலின்படி பதிவு செய்யப்பட்ட பூஞ்சைக் கொல்லிகளைப் பயன்படுத்தவும்.",
            "preventive_practices": "Dispose of crop debris promptly after final harvest; avoid continuous tomato cropping.",
            "preventive_practices_ta": "அறுவடைக்குப் பின் பயிர் கழிவுகளை உடனே அகற்றவும்; தொடர்ந்து தக்காளி பயிரிடுவதைத் தவிர்க்கவும்.",
            "irrigation_care": "Schedule drip irrigation in the morning to keep nighttime foliage completely dry.",
            "irrigation_care_ta": "இரவு நேரத்தில் இலைகள் உலர்ந்திருக்கும்படி காலை நேரத்தில் சொட்டு நீர்ப்பாசனம் செய்யவும்.",
            "reviewed_source": "University Extension Tropical Vegetable Pathology Guide",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato__Tomato_YellowLeaf__Curl_Virus",
        "name": "Tomato Yellow Leaf Curl Virus (TYLCV)",
        "name_ta": "தக்காளி மஞ்சள் இலைச் சுருட்டு வைரஸ் (TYLCV)",
        "is_healthy": False,
        "severity_level": "Critical",
        "description": (
            "A serious viral disease transmitted by silverleaf whiteflies (Bemisia tabaci). "
            "Infected plants become severely stunted, with curled yellow leaves and dramatic yield loss."
        ),
        "description_ta": (
            "வெள்ளை ஈக்கள் (Bemisia tabaci) மூலம் பரவும் மிகத் தீவிர வைரஸ் நோய். பாதிக்கப்பட்ட செடிகள் "
            "வளர்ச்சி குன்றி, இலைகள் மஞ்சளாகி மேல் நோக்கிச் சுருண்டு மகசூல் பெரிதும் பாதிக்கும்."
        ),
        "symptoms": "Upward curling and cupping of young leaves, pronounced yellowing along leaf margins and interveinal areas, severe stunting, flower drop, very small fruits.",
        "symptoms_ta": "இளம் இலைகள் மேல் நோக்கிச் சுருண்டு கிண்ணம் போல மாறுதல், இலை விளிம்புகள் மஞ்சளாதல், செடி வளர்ச்சி குன்றுதல், பூக்கள் உதிர்தல்.",
        "causes": "Begomovirus (TYLCV) vectored exclusively by feeding whiteflies; NOT transmitted by soil or casual touching.",
        "causes_ta": "வெள்ளை ஈக்கள் சாறு உறிஞ்சுவதால் மட்டுமே பரவும் Begomovirus; மண் அல்லது தொடுவதால் பரவாது.",
        "prevention_methods": "Grow TYLCV-resistant/tolerant tomato varieties, raise seedlings under fine insect-proof netting, use yellow sticky traps, and eliminate infected host weeds.",
        "prevention_methods_ta": "TYLCV எதிர்ப்பு ரகங்களைப் பயிரிடவும்; பூச்சி தடுப்பு வலைக்குள் நாற்றுகளை வளர்க்கவும்; மஞ்சள் ஒட்டும் பொறிகளை வைக்கவும்.",
        "treatment": {
            "management_practices": "There is NO cure for a viral infection once a plant is infected. Immediately uproot, bag, and destroy symptomatic plants early to stop whiteflies from acquiring and spreading the virus.",
            "management_practices_ta": "வைரஸ் தாக்கிய செடிக்கு நேரடி மருந்து இல்லை. வெள்ளை ஈக்கள் மூலம் பிற செடிகளுக்குப் பரவாமல் இருக்க நோயுற்ற செடிகளை உடனே பிடுங்கிப் பாதுகாப்பாக அழிக்கவும்.",
            "organic_treatment": "Focus on vector management: hang yellow sticky traps to monitor whiteflies, use reflective silver mulches, encourage natural enemies, and apply neem-oil/insecticidal soap sprays to reduce whitefly pressure.",
            "organic_treatment_ta": "மஞ்சள் ஒட்டும் பொறிகள், வெள்ளி மூடாக்கு மற்றும் வேப்பெண்ணெய் தெளிப்புகளைப் பயன்படுத்தி வெள்ளை ஈக்களின் எண்ணிக்கையைக் கட்டுப்படுத்தவும்.",
            "chemical_guidance": "Chemical sprays do NOT cure the virus itself. Where whitefly pressure is severe, local extension services may advise targeted vector management rotating approved IRAC modes of action to preserve efficacy and pollinators.",
            "chemical_guidance_ta": "இரசாயனத் தெளிப்புகள் வைரஸைக் குணப்படுத்தாது. வெள்ளை ஈக்களைக் கட்டுப்படுத்த மட்டும் வேளாண் அலுவலர் ஆலோசனைப்படி தேர்ந்தெடுக்கப்பட்ட மருந்துகளைச் சுழற்சி முறையில் பயன்படுத்தவும்.",
            "preventive_practices": "Create a crop-free break period between seasons where feasible; use 40–50 mesh insect-proof nursery nets.",
            "preventive_practices_ta": "பயிர் சுழற்சியில் இடைவெளி விடுங்கள்; நாற்றங்காலில் பூச்சித் தடுப்பு வலை (40–50 mesh) அமைக்கவும்.",
            "irrigation_care": "Maintain healthy root hydration and balanced nutrition so non-infected plants tolerate minor environmental stress.",
            "irrigation_care_ta": "ஆரோக்கியமான செடிகள் வலுவுடன் இருக்க சீரான நீர்ப்பாசனமும் சமச்சீர் ஊட்டச்சத்தும் வழங்கவும்.",
            "reviewed_source": "AVRDC / World Vegetable Center & Extension TYLCV Protocol",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato__Tomato_mosaic_virus",
        "name": "Tomato Mosaic Virus (ToMV)",
        "name_ta": "தக்காளி தேமல் வைரஸ் நோய் (ToMV)",
        "is_healthy": False,
        "severity_level": "High",
        "description": (
            "A highly contagious mechanical virus causing mottled light- and dark-green mosaic patterns "
            "on leaves. It survives for months on tools, stakes, clothing, and plant residue."
        ),
        "description_ta": (
            "இலைகளில் வெளிர் பச்சை மற்றும் அடர் பச்சை நிறத் தேமல் வடிவத்தை உருவாக்கும் மிக எளிதில் "
            "தொற்றக்கூடிய வைரஸ் நோய். கருவிகள், கம்புகள் மற்றும் ஆடைகளில் நீண்ட காலம் உயிர்வாழும்."
        ),
        "symptoms": "Alternating light-green and dark-green mottled mosaic pattern, leaf distortion or fern-like narrowing ('shoestring'), stunted growth, uneven fruit ripening.",
        "symptoms_ta": "வெளிர் மற்றும் அடர் பச்சைத் தேமல் திட்டுகள், இலைகள் சிறுத்துச் சுருங்குதல், வளர்ச்சி குன்றுதல், காய்கள் சீரற்ற முறையில் பழுத்தல்.",
        "causes": "Tomato mosaic virus spread mechanically by human hands, pruning shears, stakes, infected seed coats, and tobacco products.",
        "causes_ta": "கைகள், கத்தரிக்கோல், கம்புகள், நோயுற்ற விதைகள் மற்றும் புகையிலைப் பொருட்கள் மூலம் இயந்திர ரீதியாகப் பரவுகிறது.",
        "prevention_methods": "Select ToMV-resistant hybrids, wash hands thoroughly with soap and water before handling plants, disinfect tools frequently, and avoid tobacco near greenhouses.",
        "prevention_methods_ta": "ToMV எதிர்ப்பு ரகங்களைப் பயன்படுத்தவும்; செடிகளைத் தொடும் முன் சோப்புப் போட்டு கை கழுவவும்; கருவிகளைக் கிருமிநீக்கம் செய்யவும்.",
        "treatment": {
            "management_practices": "No chemical cure exists for plant viruses. Immediately remove and dispose of infected plants (do not compost), and thoroughly sanitize hands, stakes, pots, and shears.",
            "management_practices_ta": "வைரஸுக்கு நேரடி மருந்து இல்லை. பாதிக்கப்பட்ட செடிகளை உடனே அகற்றி அழிக்கவும்; கைகள் மற்றும் கருவிகளை நன்கு கிருமிநீக்கம் செய்யவும்.",
            "organic_treatment": "Use strict sanitation protocols (milk-solution tool dipping or soap-water washing is documented in extension hygiene guides for reducing mechanical spread). Maintain strong compost-fed soil biology.",
            "organic_treatment_ta": "பொருளாதாரச் சுத்திகரிப்பு முறைகளைக் கடுமையாகப் பின்பற்றவும்; கருவிகளை சோப்பு நீர் அல்லது பால் கரைசலில் சுத்தம் செய்வது பரவலைக் குறைக்க உதவும்.",
            "chemical_guidance": "No fungicide or insecticide cures ToMV. Focus entirely on sanitation, certified seed, and resistant cultivars.",
            "chemical_guidance_ta": "ToMV வைரஸிற்கு பூஞ்சைக் கொல்லியோ பூச்சிக்கொல்லியோ பயனளிக்காது. சுத்தம் மற்றும் எதிர்ப்பு ரகங்களே சிறந்த தீர்வு.",
            "preventive_practices": "Use certified heat-treated or tested seed; rotate away from solanaceous crops; designate separate tools for healthy vs. suspect rows.",
            "preventive_practices_ta": "சான்றளிக்கப்பட்ட விதைகளைப் பயன்படுத்தவும்; ஆரோக்கியமான மற்றும் சந்தேகத்திற்குரிய வரிசைகளுக்குத் தனித்தனி கருவிகளைப் பயன்படுத்தவும்.",
            "irrigation_care": "Avoid splashing water between plants; use drip lines and keep foliage dry.",
            "irrigation_care_ta": "செடிகளுக்கு இடையே நீர் தெறிப்பதைத் தவிர்த்து சொட்டு நீர்ப்பாசனம் செய்யவும்.",
            "reviewed_source": "University Extension Tomato Virus Sanitation Guide",
        },
    },
    {
        "crop": "Tomato",
        "model_class_name": "Tomato_healthy",
        "name": "Healthy Tomato",
        "name_ta": "ஆரோக்கியமான தக்காளி",
        "is_healthy": True,
        "severity_level": "None",
        "description": (
            "The uploaded tomato leaf shows vibrant green tissue with healthy venation and no signs "
            "of fungal lesions, bacterial spots, viral mottling, or mite stippling."
        ),
        "description_ta": (
            "இந்தத் தக்காளி இலை ஆரோக்கியமான பச்சை நிறத்துடன் உள்ளது; பூஞ்சை, பாக்டீரியா, வைரஸ் "
            "அல்லது சிலந்தித் தாக்குதல் அறிகுறிகள் எதுவும் இல்லை."
        ),
        "symptoms": "Clean uniform green leaflets, normal shape and spacing, no spots, yellowing, curling, or webbing.",
        "symptoms_ta": "சீரான பச்சை நிற இலைகள், இயல்பான வடிவம், புள்ளிகள், மஞ்சள் நிறம் அல்லது சுருள் இல்லை.",
        "causes": "No disease detected. Balanced nutrition, proper airflow, and good field hygiene.",
        "causes_ta": "நோய் கண்டறியப்படவில்லை. சமச்சீர் ஊட்டச்சத்து, நல்ல காற்றோட்டம் மற்றும் வயல் சுகாதாரம்.",
        "prevention_methods": "Continue weekly scouting, stake vines neatly, apply organic mulch, and irrigate only at the soil surface.",
        "prevention_methods_ta": "வாராந்திர கண்காணிப்பைத் தொடரவும்; குச்சி ஊன்றி மூடாக்கு இட்டு அடிப்பகுதியில் மட்டும் நீர் பாய்ச்சவும்.",
        "treatment": {
            "management_practices": "No disease treatment required. Maintain routine pruning of lower senescent leaves as the plant matures.",
            "management_practices_ta": "சிகிச்சை தேவையில்லை. செடி வளரும்போது பழுத்த கீழ் இலைகளை மட்டும் அகற்றலாம்.",
            "organic_treatment": "Supplement soil with compost or vermicompost and maintain beneficial soil microbes.",
            "organic_treatment_ta": "மண்புழு உரம் அல்லது தொழு உரம் இட்டு மண் வளத்தைக் காக்கவும்.",
            "chemical_guidance": "No pesticides or fungicides needed on healthy tomato plants.",
            "chemical_guidance_ta": "ஆரோக்கியமான தக்காளிச் செடிகளுக்கு மருந்துத் தெளிப்பு தேவையில்லை.",
            "preventive_practices": "Rotate tomato beds annually and keep surrounding borders free from weeds.",
            "preventive_practices_ta": "ஆண்டுதோறும் பயிர் சுழற்சி செய்து வரப்புக் களைகளைக் கட்டுப்படுத்தவும்.",
            "irrigation_care": "Provide steady drip irrigation early in the morning for strong fruit set and minimal leaf wetness.",
            "irrigation_care_ta": "காலை வேளையில் சீரான சொட்டு நீர்ப்பாசனம் செய்யவும்.",
            "reviewed_source": "Good Agricultural Practices (GAP) Reference",
        },
    },
]


def _can_connect_database(uri: str) -> bool:
    """Verify whether SQLAlchemy can open a connection to the configured database."""
    try:
        connect_args = {"connect_timeout": 3} if uri.startswith("mysql") else {}
        test_engine = create_engine(uri, connect_args=connect_args, pool_pre_ping=True)
        with test_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        test_engine.dispose()
        return True
    except Exception as exc:
        logger.warning("Database connection check failed for %s: %s", uri.split("@")[-1], exc)
        return False


def configure_database(app: Flask) -> str:
    """Configure SQLAlchemy URI on the Flask app with optional SQLite fallback for local dev."""
    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    backend = app.config.get("DB_BACKEND", "mysql")

    if backend == "mysql" and not _can_connect_database(uri):
        if app.config.get("ALLOW_SQLITE_FALLBACK", True):
            sqlite_path: Path = app.config["SQLITE_FALLBACK_PATH"]
            sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            fallback_uri = f"sqlite:///{sqlite_path.as_posix()}"
            app.config["SQLALCHEMY_DATABASE_URI"] = fallback_uri
            app.config["DB_BACKEND"] = "sqlite"
            app.config["DB_FALLBACK_ACTIVE"] = True
            app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}
            logger.warning(
                "MySQL server is unreachable. Falling back to local SQLite database at %s. "
                "Start MySQL and import database/schema.sql (or set DB_BACKEND=mysql) for MySQL mode.",
                sqlite_path,
            )
            return "sqlite"
        raise RuntimeError(
            "Unable to connect to MySQL database. Verify DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, "
            "and DB_NAME in .env, or set ALLOW_SQLITE_FALLBACK=true for local development."
        )

    app.config["DB_FALLBACK_ACTIVE"] = False
    if backend == "sqlite":
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}
    return backend


def init_db(app: Flask) -> None:
    """Create all tables and seed initial accounts and agricultural knowledge base."""
    with app.app_context():
        db.create_all()
        seed_initial_data(app)


def seed_initial_data(app: Flask) -> None:
    """Idempotently seed default users, crops, diseases, and treatments."""
    try:
        # 1. Seed default Admin & Demo Farmer accounts
        admin_email = app.config["ADMIN_EMAIL"].strip().lower()
        if not User.query.filter_by(email=admin_email).first():
            admin = User(
                full_name="AgroAI Administrator",
                email=admin_email,
                role="admin",
                phone="+91-9000000001",
                location="Coimbatore, Tamil Nadu",
                preferred_language="en",
                is_active=True,
            )
            admin.set_password(app.config["ADMIN_PASSWORD"])
            db.session.add(admin)

        farmer_email = app.config["DEMO_FARMER_EMAIL"].strip().lower()
        if not User.query.filter_by(email=farmer_email).first():
            farmer = User(
                full_name="Karthik Murugan",
                email=farmer_email,
                role="farmer",
                phone="+91-9000000002",
                location="Erode, Tamil Nadu",
                preferred_language="en",
                is_active=True,
            )
            farmer.set_password(app.config["DEMO_FARMER_PASSWORD"])
            db.session.add(farmer)

        db.session.commit()

        # 2. Seed Crops
        crop_map: dict[str, Crop] = {}
        for crop_data in SEED_CROPS:
            crop = Crop.query.filter_by(name=crop_data["name"]).first()
            if not crop:
                crop = Crop(**crop_data)
                db.session.add(crop)
                db.session.flush()
            crop_map[crop.name] = crop

        db.session.commit()

        # 3. Seed Diseases & Treatments (15 PlantVillage classes)
        for item in SEED_DISEASES:
            existing = Disease.query.filter_by(model_class_name=item["model_class_name"]).first()
            if existing:
                continue
            crop = crop_map[item["crop"]]
            disease = Disease(
                crop_id=crop.id,
                model_class_name=item["model_class_name"],
                name=item["name"],
                name_ta=item["name_ta"],
                is_healthy=item["is_healthy"],
                severity_level=item["severity_level"],
                description=item["description"],
                description_ta=item["description_ta"],
                symptoms=item["symptoms"],
                symptoms_ta=item["symptoms_ta"],
                causes=item["causes"],
                causes_ta=item["causes_ta"],
                prevention_methods=item["prevention_methods"],
                prevention_methods_ta=item["prevention_methods_ta"],
                is_supported=True,
            )
            db.session.add(disease)
            db.session.flush()

            tr_data = item["treatment"]
            treatment = DiseaseTreatment(
                disease_id=disease.id,
                management_practices=tr_data["management_practices"],
                management_practices_ta=tr_data["management_practices_ta"],
                organic_treatment=tr_data["organic_treatment"],
                organic_treatment_ta=tr_data["organic_treatment_ta"],
                chemical_guidance=tr_data["chemical_guidance"],
                chemical_guidance_ta=tr_data["chemical_guidance_ta"],
                preventive_practices=tr_data["preventive_practices"],
                preventive_practices_ta=tr_data["preventive_practices_ta"],
                irrigation_care=tr_data["irrigation_care"],
                irrigation_care_ta=tr_data["irrigation_care_ta"],
                safety_note=SAFETY_NOTE_EN,
                safety_note_ta=SAFETY_NOTE_TA,
                reviewed_source=tr_data.get("reviewed_source"),
            )
            db.session.add(treatment)

        db.session.commit()
    except SQLAlchemyError as exc:
        db.session.rollback()
        logger.error("Failed to seed initial data: %s", exc)
        raise
