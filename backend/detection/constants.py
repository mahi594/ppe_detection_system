"""Detection labels, class-name maps, and violation text constants."""

# Map model class names to dashboard categories (case-insensitive substring match)
VIOLATION_CLASS_MAP = {
    "no_helmet": [
        "no helmet", "no_helmet", "without helmet", "missing helmet", "helmet off",
        "no-hardhat", "no hardhat", "no_hardhat", "without hardhat",
    ],
    "no_vest": [
        "no vest", "no_vest", "without vest", "missing vest", "vest off", "no safety vest",
        "no-safety vest", "no safety vest", "no_safety_vest", "without safety vest",
    ],
    "no_glasses": [
        "no glasses", "no_glasses", "noglasses", "no glass", "no_glass",
        "without glasses", "without_glasses", "withoutglass", "withoutglasss",
        "missing glasses", "missing_glasses",
        "no goggles", "no_goggles", "without goggles", "goggles off",
        "no eye protection", "no_eye_protection", "without eye protection",
        "no eye", "no_eyes", "no eyewear", "without eyewear",
    ],
    "no_mask": [
        "no mask", "no_mask", "no-mask", "without mask", "missing mask",
        "mask off", "no face mask", "without face mask",
    ],
    "no_gloves": [
        "no gloves", "no_gloves", "without gloves", "missing gloves", "gloves off",
        "no hand protection", "without hand protection", "missing hand protection",
    ],
}

PERSON_CLASS_KEYWORDS = ["person", "human", "worker", "people", "man", "woman"]
VEHICLE_CLASS_KEYWORDS = [
    "machinery", "vehicle", "truck", "car", "bus", "van", "excavator",
    "forklift", "loader", "crane", "bulldozer", "dozer",
]
PERSON_DETECTED_VIOLATION_LABEL = "Violation - person is detected in the restricted area"
VEHICLE_DETECTED_VIOLATION_LABEL = "Vehicle detected"
POSITIVE_HARDHAT_KEYWORDS = ["hardhat", "hard hat", "helmet"]
POSITIVE_VEST_KEYWORDS = ["safety vest", "vest", "high-vis", "high vis"]
NEGATIVE_PPE_KEYWORDS = ["no ", "no-", "no_", "without", "missing"]
POSITIVE_VEST_MIN_CONFIDENCE = 0.4
