import json
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from retrieval.vector_store import query_role_context

def run_market_agent(target_role: str, roles_data: dict) -> dict:
    role_info = None
    for role in roles_data["roles"]:
        if role["title"].lower() == target_role.lower():
            role_info = role
            break

    if not role_info:
        return {"error": f"Role '{target_role}' not found in knowledge base"}

    rag_context = query_role_context(target_role)

    trend_messages = {
        "very-high-growth": "This role is experiencing very high growth in the Malaysian ICT market. Demand far exceeds supply.",
        "high-growth": "This role is in high demand in Malaysia with strong hiring activity across industries.",
        "growing": "This role is steadily growing in demand across the Malaysian job market.",
        "stable-high": "This role has consistently high demand and remains one of the most hired ICT positions.",
        "stable": "This role has stable demand with steady hiring across established industries."
    }

    trend = role_info["demand_trend"]
    trend_message = trend_messages.get(trend, "Demand data available.")

    return {
        "target_role": role_info["title"],
        "demand_trend": trend,
        "demand_summary": trend_message,
        "avg_salary_myr": role_info["avg_salary_myr"],
        "entry_level_years": role_info["entry_level_years"],
        "related_roles": role_info["related_roles"],
        "top_certifications": role_info["certifications"],
        "soft_skills_needed": role_info["soft_skills"],
        "rag_context": rag_context
    }


if __name__ == "__main__":
    with open("data/role_skills.json") as f:
        roles_data = json.load(f)

    print("Running Market Intelligence Agent with RAG...")
    result = run_market_agent("Data Analyst", roles_data)
    print(json.dumps(result, indent=2))