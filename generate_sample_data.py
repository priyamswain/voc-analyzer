"""Generate a realistic SYNTHETIC review dataset for demo/testing (wireless earbuds, 3 models, 12 months).

A battery-drain problem is deliberately injected for 'SonicPods Pro' in the last ~45 days so the
"emerging issues" detector has something to find. Usage:  python generate_sample_data.py [n_reviews]
"""
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

random.seed(7)

PRODUCTS = {  # name: (base positivity 0-1, price)
    "SonicPods Pro": (0.70, 4999),
    "SonicPods Lite": (0.58, 1999),
    "BassBeat X2": (0.48, 2999),
}
SNIPPETS = {
    "Battery": (["Battery life is excellent, easily lasts 7 hours", "Charging is super fast with the type-C cable",
                 "Battery backup is great for long flights", "Case holds charge for almost a week"],
                ["Battery drains way too fast, barely 3 hours", "Battery dies after two hours now, very disappointed",
                 "Charging case stopped charging after a month", "Battery backup is poor compared to what was advertised"]),
    "Sound / Audio": (["Sound quality is amazing with deep bass", "Crisp treble and punchy bass, love the audio",
                       "Noise cancellation works really well on the metro", "Mic is clear on calls"],
                      ["Sound is muffled at high volume", "Bass is weak and the audio feels flat",
                       "Mic quality is bad, people can't hear me on calls", "ANC is useless in traffic"]),
    "Comfort / Fit": (["Very comfortable even after hours of use", "Fits perfectly in my ears and feels light"],
                      ["Hurts my ears after 30 minutes", "Keeps falling out of my ears while running"]),
    "Connectivity": (["Bluetooth pairing is instant and seamless", "Connection is stable, no lag while gaming"],
                     ["Keeps disconnecting from my phone", "Bluetooth lag is annoying while watching videos",
                      "Left earbud disconnects randomly, frustrating"]),
    "Build Quality": (["Build quality feels premium and sturdy", "Solid case, feels durable"],
                      ["Feels cheap and plastic", "The case hinge broke within two weeks", "Right earbud cracked after a small fall"]),
    "Price / Value": (["Great value for money at this price", "Totally worth the price"],
                      ["Overpriced for what you get", "Not worth the money at all"]),
    "Delivery / Packaging": (["Delivered a day early in neat packaging", "Quick delivery and nice box"],
                             ["Delivery was late by a week", "Package arrived damaged and the box was open"]),
    "Customer Service": (["Customer support was helpful and replaced the unit quickly", "Warranty claim was smooth"],
                         ["Customer service is pathetic, no response for 10 days", "Asked for a refund and still waiting, feels like a scam",
                          "Support was rude and unhelpful about the replacement"]),
    "App / Software": (["The companion app has a nice EQ", "Firmware update improved the sound"],
                       ["The app crashes every time I open settings", "Firmware update made things worse, buggy"]),
}
OPENERS_POS = ["Loving these!", "Really happy with this purchase.", "Highly recommend.", "", "", "Impressed."]
OPENERS_NEG = ["Very disappointed.", "Not happy.", "Regret buying this.", "", "", "Avoid."]
OPENERS_NEU = ["It's okay.", "Average product.", "Mixed feelings.", ""]
SAFETY = ["The earbud started overheating while charging, dangerous!", "Case got really hot and I smelled smoke, scary."]


def make_review(product, date, end):
    base, _ = PRODUCTS[product]
    injected = product == "SonicPods Pro" and (end - date).days < 45
    aspects = random.sample(list(SNIPPETS), k=random.choice([1, 2, 2, 3]))
    if injected and random.random() < 0.55:
        aspects = ["Battery"] + [a for a in aspects if a != "Battery"][:1]
    parts, pos_n = [], 0
    for a in aspects:
        p = base - (0.6 if (injected and a == "Battery") else 0)
        is_pos = random.random() < p
        pos_n += is_pos
        parts.append(random.choice(SNIPPETS[a][0 if is_pos else 1]))
    if random.random() < 0.012:
        parts.append(random.choice(SAFETY)); pos_n -= 2
    ratio = pos_n / len(aspects)
    if ratio >= 0.67:
        rating = random.choices([5, 4, 3], [0.6, 0.35, 0.05])[0]; opener = random.choice(OPENERS_POS)
    elif ratio <= 0.34:
        rating = random.choices([1, 2, 3], [0.5, 0.35, 0.15])[0]; opener = random.choice(OPENERS_NEG)
    else:
        rating = random.choices([3, 4, 2], [0.5, 0.3, 0.2])[0]; opener = random.choice(OPENERS_NEU)
    if len(parts) >= 2 and random.random() < 0.4:
        text = f"{parts[0]} but {parts[1][0].lower() + parts[1][1:]}." + "".join(f" {p}." for p in parts[2:])
    else:
        text = " ".join(f"{p}." for p in parts)
    if random.random() < 0.03:  # occasional rating/text mismatch (mis-click)
        rating = 6 - rating
    title = (opener or text.split(".")[0])[:60]
    return {"review_date": date.strftime("%Y-%m-%d"), "product_name": product, "rating": rating,
            "review_title": title, "review_text": (opener + " " + text).strip(),
            "source": random.choice(["Amazon", "Flipkart", "Website", "Play Store"]),
            "verified_purchase": random.random() < 0.85}


def main(n=1500, out="data/sample_reviews.csv"):
    end = datetime(2026, 11, 20)
    start = end - timedelta(days=365)
    rows = []
    for _ in range(n):
        d = start + timedelta(days=random.randint(0, 365))
        rows.append(make_review(random.choices(list(PRODUCTS), [0.45, 0.35, 0.2])[0], d, end))
    df = pd.DataFrame(rows).sort_values("review_date").reset_index(drop=True)
    df.insert(0, "review_id", [f"R{i:05d}" for i in range(1, len(df) + 1)])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(f"Wrote {len(df)} synthetic reviews -> {out}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1500)
