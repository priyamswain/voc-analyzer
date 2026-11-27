"""Domain presets: aspect -> keywords used to detect what a review sentence talks about.

Users can pick a preset and/or add their own aspects ("aspect: kw1, kw2, kw3").
"""

ASPECT_PRESETS = {
    "electronics": {
        "Battery": ["battery", "charge", "charging", "charger", "drain", "drains", "power", "backup", "hours"],
        "Sound / Audio": ["sound", "audio", "bass", "volume", "noise", "anc", "mic", "microphone", "call", "calls", "treble"],
        "Build Quality": ["build", "quality", "material", "plastic", "sturdy", "durable", "broke", "broken", "cheap", "crack", "cracked"],
        "Comfort / Fit": ["comfort", "comfortable", "fit", "fits", "ear", "ears", "weight", "light", "heavy", "hurts"],
        "Connectivity": ["bluetooth", "connect", "connection", "pairing", "pair", "disconnect", "disconnects", "lag", "latency", "wifi"],
        "Price / Value": ["price", "value", "money", "worth", "expensive", "cost", "overpriced", "affordable", "deal", "pricey"],
        "Delivery / Packaging": ["delivery", "delivered", "shipping", "package", "packaging", "box", "arrived", "late", "courier"],
        "Customer Service": ["service", "support", "warranty", "refund", "replacement", "return", "customer", "care", "helpline"],
        "Display / Design": ["design", "look", "looks", "color", "colour", "display", "screen", "style", "stylish"],
        "App / Software": ["app", "software", "update", "firmware", "bug", "bugs", "crash", "crashes", "settings"],
    },
    "apparel": {
        "Size / Fit": ["size", "fit", "fits", "tight", "loose", "small", "large", "length"],
        "Fabric / Material": ["fabric", "material", "cotton", "cloth", "stitch", "stitching", "thin", "thick", "soft"],
        "Colour / Look": ["color", "colour", "look", "looks", "design", "print", "faded", "fade", "style"],
        "Durability": ["wash", "washed", "shrink", "shrunk", "tear", "torn", "durable", "lasting"],
        "Price / Value": ["price", "value", "money", "worth", "expensive", "cheap", "cost", "deal"],
        "Delivery / Packaging": ["delivery", "delivered", "shipping", "package", "packaging", "arrived", "late"],
        "Returns / Service": ["return", "refund", "exchange", "service", "support", "customer"],
    },
    "food_delivery": {
        "Taste / Quality": ["taste", "tasty", "delicious", "bland", "flavour", "flavor", "fresh", "stale", "quality", "spicy"],
        "Delivery Time": ["late", "delay", "delayed", "time", "quick", "fast", "slow", "minutes", "hour"],
        "Packaging": ["packaging", "package", "spilled", "leaked", "leaking", "container", "box"],
        "Quantity / Portion": ["quantity", "portion", "portions", "small", "less", "enough", "filling"],
        "Price / Value": ["price", "value", "money", "worth", "expensive", "cheap", "cost", "discount", "offer"],
        "Delivery Partner": ["rider", "driver", "delivery boy", "partner", "rude", "polite"],
        "App / Ordering": ["app", "order", "ordering", "payment", "coupon", "crash", "bug"],
        "Customer Support": ["support", "refund", "service", "customer", "care", "complaint"],
    },
    "general": {
        "Quality": ["quality", "build", "material", "durable", "broke", "broken", "defective"],
        "Price / Value": ["price", "value", "money", "worth", "expensive", "cheap", "cost"],
        "Delivery": ["delivery", "shipping", "arrived", "late", "package", "packaging"],
        "Customer Service": ["service", "support", "refund", "return", "warranty", "customer"],
        "Usability": ["easy", "difficult", "use", "setup", "install", "instructions", "user friendly"],
        "Performance": ["performance", "fast", "slow", "works", "working", "stopped", "speed"],
        "Design": ["design", "look", "looks", "color", "colour", "size", "style"],
    },
}

# Words that flag a review for urgent follow-up (safety, legal, churn, fraud risk)
URGENT_TERMS = [
    "refund", "fraud", "scam", "fake", "dangerous", "fire", "burn", "burnt", "smoke", "explode",
    "exploded", "shock", "injury", "hurt", "allergic", "lawsuit", "consumer court", "never again",
    "worst", "cheated", "stolen", "counterfeit", "expired", "food poisoning", "overheat", "overheating",
]

RECOMMENDATION_TEMPLATES = {
    "default": "Investigate root causes behind negative '{aspect}' feedback; sample the flagged reviews below and assign an owner.",
    "Battery": "Run battery life QA against the advertised hours; check firmware power management and charger compatibility.",
    "Connectivity": "Reproduce pairing/disconnect issues across phone models; prioritise a firmware fix and publish a troubleshooting guide.",
    "Build Quality": "Escalate to manufacturing QA; inspect defect rates per batch and review material/supplier choices.",
    "Customer Service": "Audit support SLAs and refund/replacement turnaround; add escalation paths for repeat complaints.",
    "Delivery / Packaging": "Review courier partner performance and packaging strength; track damaged-in-transit rates.",
    "Price / Value": "Benchmark price against competitors; consider bundles, offers or clearer value communication.",
    "Sound / Audio": "Compare audio tuning against competitor benchmarks; consider an EQ update via the app.",
    "Comfort / Fit": "Offer additional ear-tip sizes and review ergonomic design for long-wear comfort.",
    "App / Software": "Prioritise crash/bug fixes in the companion app; add in-app feedback capture.",
    "Delivery Time": "Analyse delay hotspots by time/area; adjust partner allocation and ETA accuracy.",
    "Taste / Quality": "Share feedback with partner kitchens; run quality checks on repeat-complaint outlets.",
    "Size / Fit": "Improve the size chart with measurements and fit notes; flag SKUs with high size-related returns.",
}
