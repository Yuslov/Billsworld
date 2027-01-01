# Bills World Prestige
# Rewards unlock ONLY after completed trading reaches the level.

LEVELS = [
    {"name": "Starter", "spend": 0, "icon": "🌱",
     "benefits": ["Prestige badge", "Browse special offers"]},
    {"name": "Bronze", "spend": 5000, "icon": "🥉",
     "benefits": ["Priority support", "Members-only offers"]},
    {"name": "Silver", "spend": 20000, "icon": "🥈",
     "benefits": ["Priority support", "Data reward eligibility"]},
    {"name": "Gold", "spend": 50000, "icon": "🥇",
     "benefits": ["Priority support", "Airtime/Data reward eligibility",
                  "Early access to new services"]},
    {"name": "Platinum", "spend": 100000, "icon": "💎",
     "benefits": ["VIP support", "Premium reward eligibility",
                  "Early access to games and branches"]},
    {"name": "King", "spend": 250000, "icon": "👑",
     "benefits": ["VIP support", "Top reward eligibility",
                  "Exclusive Bills World offers"]},
]

def prestige(total_completed_spend):
    spent = max(0, int(total_completed_spend or 0))

    current = LEVELS[0]
    for level in LEVELS:
        if spent >= level["spend"]:
            current = level

    idx = LEVELS.index(current)
    nxt = LEVELS[idx + 1] if idx + 1 < len(LEVELS) else None

    if nxt:
        span = nxt["spend"] - current["spend"]
        progress = int(((spent - current["spend"]) / span) * 100) if span else 100
        remaining = nxt["spend"] - spent
    else:
        progress = 100
        remaining = 0

    return {
        "spent": spent,
        "level": current["name"],
        "icon": current["icon"],
        "benefits": current["benefits"],
        "next_level": nxt["name"] if nxt else None,
        "remaining": remaining,
        "progress": max(0, min(100, progress)),
        "levels": [
            {**x, "unlocked": spent >= x["spend"]}
            for x in LEVELS
        ],
        "reward_rule": (
            "Rewards are reviewed only after the level is "
            "completed through successful trades."
        ),
    }
