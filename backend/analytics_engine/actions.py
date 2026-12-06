"""Recommended actions: plain, explainable rules over forecasts, hotspots, alerts and repeat complaints
(server version of the demo's getRecommendedActions)."""

ACTION_TEXT = {
    "drain_blockage": "Pre-monsoon desilting of side drains",
    "waterlogging": "Preventive drain inspection before forecast rain",
    "pothole": "Schedule pothole patching drive",
    "road_damage": "Road condition survey and patch repair",
    "garbage": "Add an extra garbage collection trip",
    "water_leakage": "Pipeline leak inspection along main line",
    "streetlight": "Streetlight circuit check",
}
ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}


def recommend(forecast_wards, hotspots, alerts, recurrences, ward=None):
    actions = []
    for w in forecast_wards:
        if w.get("risk7") != "High" or not w.get("categories"):
            continue
        cat, c = max(w["categories"].items(), key=lambda kv: kv[1].get("pred7", 0))
        actions.append({"priority": "High", "type": "Forecast", "ward": w["ward"], "wardName": w["wardName"],
                        "category": cat, "action": ACTION_TEXT.get(cat, "Preventive inspection"),
                        "reason": f"7-day forecast {c.get('pred7')} reports vs usual {c.get('p80')} (80th pct.)"})
    for h in hotspots:
        if h["overdueCount"] >= 2:
            reason = f"{h['overdueCount']} overdue of {h['openCount']} open in cluster of {h['count']}"
            actions.append({"priority": "High" if h["overdueCount"] >= 4 else "Medium", "type": "Hotspot",
                            "ward": h["ward"], "wardName": h["wardName"], "category": h["dominantCategory"],
                            "action": f"Clear overdue backlog in hotspot {h['id']}", "reason": reason})
    safety = [a for a in alerts if a["type"] == "Safety" and a["status"] in ("New", "Acknowledged")][:3]
    for a in safety:
        actions.append({"priority": "Critical", "type": "Safety", "ward": a["ward"], "wardName": a["wardName"],
                        "category": a["category"], "action": "Dispatch emergency crew and barricade site",
                        "reason": a["reason"]})
    for r in [r for r in recurrences if r["reviewStatus"] == "Pending"][-3:]:
        actions.append({"priority": "Medium", "type": "Recurrence", "ward": r["ward"], "wardName": r["wardName"],
                        "category": r["category"], "action": f"Quality check of earlier repair ({r['earlierId']})",
                        "reason": f"Reported again {r['gapDays']} days after closure, {r['distanceM']} m away"})
    if ward not in (None, "", "all"):
        actions = [a for a in actions if a["ward"] == int(ward)]
    return sorted(actions, key=lambda a: ORDER[a["priority"]])
