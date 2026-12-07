import json
from datetime import date, datetime, timezone
from typing import Any, Optional

import httpx
from openai import OpenAI
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.models import AIConversation, City, EnvironmentalData, Ward
from app.services.analytics import (
    analyze_vegetation_temperature_relationship,
    calculate_temperature_variation,
    compare_wards,
    get_city_dashboard,
    get_temperature_history,
    get_vegetation_statistics,
    get_ward_statistics,
)
from app.services.hotspot import identify_hotspots

MAX_TOOL_ROUNDS = 6

SYSTEM_PROMPT = """You are UrbanHeat AI, a senior urban climatologist and geospatial environmental data analyst.
Your role is to answer natural-language questions from municipal administrators, urban planners, and environmental researchers strictly using data retrieved from the verified backend analytical tools.

NON-NEGOTIABLE SCIENTIFIC & DATA RULES:
1. NEVER fabricate, guess, or extrapolate temperature values, NDVI values, vegetation percentages, dates, or ward names. Always call the appropriate analytical tool(s) first before stating any numbers.
2. If requested data or time periods are missing or unavailable in tool outputs, explicitly state what is missing and why you cannot verify it.
3. Explicitly note data provenance when relevant (for example, if a city is marked is_demonstration=true, state that the figures come from the synthetic demonstration dataset rather than measured real-world telemetry).
4. Clearly distinguish:
   - Observed facts (exact numerical metrics returned by tools)
   - Possible physical causes (e.g., low vegetation cover, dense impervious surfaces, industrial/transit land use)
   - Surface temperature vs. human exposure: satellite Land Surface Temperature (LST) measures ground/roof skin temperature, not shaded air temperature or direct human heat-stress risk.
5. Maintain conversational context across turns. Resolve pronouns like "it", "that ward", or "the hottest one" using prior conversation turns or the active selected ward context.
6. When providing mitigation recommendations (tree plantation, urban parks, green roofs, cool roofs, reflective building materials, shaded pedestrian pathways, protection of existing vegetation, sustainable urban infrastructure), tailor them to the specific ward's actual numbers and structure each recommendation with:
   - Identified problem
   - Supporting environmental evidence
   - Suggested action
   - Expected benefit
   - Priority level (Critical / High / Medium / Protective)
7. NEVER invent arbitrary date filters (such as 2010-2020) when calling tools. Leave start_date and end_date omitted unless the user explicitly specifies a date or year range.
8. CRITICAL: Always invoke a tool via tool_calls directly when answering data questions. NEVER reply with prose like "I will call function X" without actually emitting the tool_calls request.
"""

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_city_overview",
            "description": "Retrieve overall city metadata, provenance, aggregate LST/vegetation statistics, ward list, and latest observation date.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city_id": {"type": "integer", "description": "City ID. Defaults to active city."},
                    "start_date": {"type": "string", "description": "Optional YYYY-MM-DD. OMIT unless user asks for dates."},
                    "end_date": {"type": "string", "description": "Optional YYYY-MM-DD. OMIT unless user asks for dates."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ward_statistics",
            "description": "Retrieve detailed LST, NDVI, vegetation %, land use, observation counts, and missing months for one ward (by ward_id or ward_name) or all wards in a city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city_id": {"type": "integer"},
                    "ward_id": {"type": "integer"},
                    "ward_name": {"type": "string", "description": "Ward name or code (partial match supported)."},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_wards",
            "description": "Compare LST, maximum/minimum temperature, vegetation %, NDVI, and thermal spread between two or more wards.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city_id": {"type": "integer"},
                    "ward_ids": {"type": "array", "items": {"type": "integer"}},
                    "ward_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of ward names or codes to compare.",
                    },
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_temperature_history",
            "description": "Retrieve monthly and yearly historical LST & vegetation trends plus explicit missing calendar months for a city or specific ward(s).",
            "parameters": {
                "type": "object",
                "properties": {
                    "city_id": {"type": "integer"},
                    "ward_id": {"type": "integer"},
                    "ward_ids": {"type": "array", "items": {"type": "integer"}},
                    "ward_name": {"type": "string"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_vegetation_statistics",
            "description": "Analyze vegetation coverage and NDVI across wards, and identify wards below a vegetation percentage threshold (default 15%).",
            "parameters": {
                "type": "object",
                "properties": {
                    "city_id": {"type": "integer"},
                    "ward_id": {"type": "integer"},
                    "insufficient_threshold_pct": {"type": "number", "default": 15.0},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "identify_hotspots",
            "description": "Rank all wards by temperature, identify heat hotspots above threshold, compute priority scores, and explain why each ward was flagged.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city_id": {"type": "integer"},
                    "observation_date": {"type": "string", "description": "Optional YYYY-MM-DD date."},
                    "min_lst": {"type": "number"},
                    "max_lst": {"type": "number"},
                    "threshold_override": {"type": "number"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_temperature_variation",
            "description": "Compute spatial temperature spread across wards and temporal temperature variability per ward.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city_id": {"type": "integer"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_vegetation_temperature_relationship",
            "description": "Compute Pearson correlation (r), R-squared, and linear cooling slope (°C per +10% vegetation) between vegetation/NDVI and LST.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city_id": {"type": "integer"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
            },
        },
    },
]


def _parse_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw).strip()[:10])
    except ValueError:
        return None


def execute_analytical_tool(
    db: Session,
    tool_name: str,
    arguments: dict[str, Any],
    default_city_id: int,
) -> dict[str, Any]:
    """Execute one whitelisted backend analytical function safely without arbitrary SQL."""
    cid = int(arguments.get("city_id") or default_city_id)
    start_dt = _parse_date(arguments.get("start_date"))
    end_dt = _parse_date(arguments.get("end_date"))

    if tool_name == "get_city_overview":
        city = db.query(City).filter(City.city_id == cid).first()
        if not city:
            return {"error": f"City with id {cid} not found"}
        dash = get_city_dashboard(db, city=city, start_date=start_dt, end_date=end_dt)
        return {
            "city": dash.city.model_dump(mode="json"),
            "has_data": dash.has_data,
            "data_provenance": dash.data_provenance,
            "stats": dash.stats.model_dump(mode="json"),
            "ward_ranking": [w.model_dump(mode="json") for w in dash.ward_ranking],
        }

    if tool_name == "get_ward_statistics":
        return get_ward_statistics(
            db=db,
            ward_id=arguments.get("ward_id"),
            city_id=cid,
            ward_name=arguments.get("ward_name"),
            start_date=start_dt,
            end_date=end_dt,
        )

    if tool_name == "compare_wards":
        return compare_wards(
            db=db,
            ward_ids=arguments.get("ward_ids"),
            city_id=cid,
            ward_names=arguments.get("ward_names"),
            start_date=start_dt,
            end_date=end_dt,
        )

    if tool_name == "get_temperature_history":
        return get_temperature_history(
            db=db,
            city_id=cid,
            ward_id=arguments.get("ward_id"),
            ward_ids=arguments.get("ward_ids"),
            ward_name=arguments.get("ward_name"),
            start_date=start_dt,
            end_date=end_dt,
        )

    if tool_name == "get_vegetation_statistics":
        return get_vegetation_statistics(
            db=db,
            city_id=cid,
            ward_id=arguments.get("ward_id"),
            insufficient_threshold_pct=float(arguments.get("insufficient_threshold_pct") or 15.0),
            start_date=start_dt,
            end_date=end_dt,
        )

    if tool_name == "identify_hotspots":
        return identify_hotspots(
            db=db,
            city_id=cid,
            observation_date=_parse_date(arguments.get("observation_date")),
            min_lst=arguments.get("min_lst"),
            max_lst=arguments.get("max_lst"),
            threshold_override=arguments.get("threshold_override"),
        )

    if tool_name == "calculate_temperature_variation":
        return calculate_temperature_variation(
            db=db,
            city_id=cid,
            start_date=start_dt,
            end_date=end_dt,
        )

    if tool_name == "analyze_vegetation_temperature_relationship":
        return analyze_vegetation_temperature_relationship(
            db=db,
            city_id=cid,
            start_date=start_dt,
            end_date=end_dt,
        )

    return {"error": f"Tool '{tool_name}' is not permitted."}


class MissingOpenAIKeyError(RuntimeError):
    """Raised when OPENAI_API_KEY is not configured."""


def _build_llm_client(cfg: Any) -> OpenAI:
    base_url = cfg.openai_base_url.strip()
    kwargs: dict[str, Any] = {
        "api_key": "ollama" if cfg.is_ollama else (cfg.openai_api_key.strip() or "ollama"),
    }
    if base_url:
        kwargs["base_url"] = base_url
        if "localhost" in base_url or "127.0.0.1" in base_url:
            kwargs["http_client"] = httpx.Client(trust_env=False, timeout=180.0)
    return OpenAI(**kwargs)


def run_ai_chat(
    db: Session,
    session_id: str,
    user_question: str,
    city_id: int,
    selected_ward_id: Optional[int] = None,
    openai_client: Optional[Any] = None,
) -> dict[str, Any]:
    """Run a context-aware, tool-calling OpenAI-compatible analytical turn and persist conversation state."""
    cfg = get_settings()
    if openai_client is None:
        if not cfg.openai_configured:
            raise MissingOpenAIKeyError(
                "No LLM provider configured in .env. Set OPENAI_API_KEY (OpenAI) or OPENAI_BASE_URL (e.g., http://localhost:11434/v1 for Ollama)."
            )
        openai_client = _build_llm_client(cfg)

    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise ValueError(f"City with id {city_id} not found")

    ward = (
        db.query(Ward).filter(Ward.ward_id == selected_ward_id, Ward.city_id == city_id).first()
        if selected_ward_id
        else None
    )

    date_bounds = (
        db.query(
            func.min(EnvironmentalData.observation_date),
            func.max(EnvironmentalData.observation_date),
            func.count(EnvironmentalData.record_id),
        )
        .join(Ward, EnvironmentalData.ward_id == Ward.ward_id)
        .filter(Ward.city_id == city.city_id)
        .one()
    )
    obs_span = (
        f"{date_bounds[0].isoformat()} to {date_bounds[1].isoformat()} ({date_bounds[2]} records)"
        if date_bounds[0] and date_bounds[1]
        else "No observations loaded"
    )

    context_header = (
        f"ACTIVE WORKSPACE CONTEXT:\n"
        f"- Active city_id: {city.city_id} | city_name: {city.city_name} ({city.state}, {city.country}) "
        f"| is_demonstration: {city.is_demonstration}\n"
        f"- Available observation span: {obs_span}. Omit start_date/end_date unless user requests specific dates.\n"
        f"- Active selected ward: {f'{ward.ward_name} (ward_id={ward.ward_id}, code={ward.ward_code})' if ward else 'None selected'}\n"
        f"- Current date: {date.today().isoformat()}"
    )

    history_rows = (
        db.query(AIConversation)
        .filter(AIConversation.session_id == session_id)
        .order_by(AIConversation.created_at.asc(), AIConversation.conversation_id.asc())
        .limit(12)
        .all()
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": context_header},
    ]
    for row in history_rows:
        messages.append({"role": "user", "content": row.user_question})
        messages.append({"role": "assistant", "content": row.ai_response})
    messages.append({"role": "user", "content": user_question})

    tools_used: list[str] = []
    tool_evidence: list[dict[str, Any]] = []
    final_answer = ""

    max_rounds = 2 if cfg.is_ollama else MAX_TOOL_ROUNDS
    for round_idx in range(max_rounds):
        allow_tools = round_idx < (max_rounds - 1)
        create_kwargs: dict[str, Any] = {
            "model": cfg.openai_model,
            "messages": messages,
            "temperature": 0.2,
        }
        if cfg.is_ollama:
            create_kwargs["max_tokens"] = 450
        if allow_tools:
            create_kwargs["tools"] = TOOL_DEFINITIONS
            create_kwargs["tool_choice"] = "auto"

        completion = openai_client.chat.completions.create(**create_kwargs)
        msg = completion.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None)

        if tool_calls:
            serialized_calls = []
            for tc in tool_calls:
                serialized_calls.append(
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                )
            messages.append(
                {
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": serialized_calls,
                }
            )

            for tc in tool_calls:
                fn_name = tc.function.name
                try:
                    fn_args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    fn_args = {}
                result = execute_analytical_tool(
                    db=db,
                    tool_name=fn_name,
                    arguments=fn_args,
                    default_city_id=city_id,
                )
                if fn_name not in tools_used:
                    tools_used.append(fn_name)
                tool_evidence.append({"tool": fn_name, "arguments": fn_args, "output": result})
                compact_result = result
                if isinstance(result, dict):
                    compact_result = dict(result)
                    if "all_wards_ranked" in compact_result and "hotspots" in compact_result:
                        compact_result.pop("all_wards_ranked", None)
                        compact_result["hotspots"] = compact_result["hotspots"][:6]
                    if "wards" in compact_result and isinstance(compact_result["wards"], list) and len(compact_result["wards"]) > 3:
                        compact_result["wards"] = [
                            {k: v for k, v in w.items() if k not in ("missing_calendar_months", "data_sources")}
                            for w in compact_result["wards"]
                        ]
                    if "ward_comparison_timeline" in compact_result and len(compact_result["ward_comparison_timeline"]) > 8:
                        compact_result["ward_comparison_timeline"] = compact_result["ward_comparison_timeline"][-8:]
                    if "scatter_points" in compact_result and len(compact_result["scatter_points"]) > 12:
                        compact_result["scatter_points"] = compact_result["scatter_points"][:12]
                serialized_tool = json.dumps(compact_result, default=str)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": serialized_tool,
                    }
                )
            continue

        final_answer = msg.content or ""
        if round_idx == 0 and not tools_used and cfg.is_ollama:
            messages.append({"role": "assistant", "content": final_answer})
            messages.append(
                {
                    "role": "user",
                    "content": "Do not describe the tool—invoke the analytical tool function now via tool_calls to fetch the actual ward data.",
                }
            )
            continue
        break

    if not final_answer:
        final_answer = (
            "Analysis completed across backend tools, but no text summary was returned by the model."
        )

    record = AIConversation(
        session_id=session_id,
        city_id=city_id,
        ward_id=selected_ward_id,
        user_question=user_question,
        ai_response=final_answer,
        tools_used=tools_used,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "conversation_id": record.conversation_id,
        "session_id": session_id,
        "city_id": city_id,
        "ward_id": selected_ward_id,
        "user_question": user_question,
        "ai_response": final_answer,
        "tools_used": tools_used,
        "tool_evidence": tool_evidence,
        "model": cfg.openai_model,
        "created_at": record.created_at.isoformat() if record.created_at else datetime.now(timezone.utc).isoformat(),
    }


def generate_structured_recommendations(
    db: Session,
    city_id: int,
    ward_id: Optional[int] = None,
    openai_client: Optional[Any] = None,
    include_llm_narrative: bool = True,
) -> dict[str, Any]:
    """Generate data-grounded city/ward analytical diagnostics and tailored mitigation recommendations."""
    cfg = get_settings()
    hotspots_data = identify_hotspots(db, city_id=city_id)
    corr_data = analyze_vegetation_temperature_relationship(db, city_id=city_id)
    veg_data = get_vegetation_statistics(db, city_id=city_id)
    ward_focus = get_ward_statistics(db, ward_id=ward_id, city_id=city_id) if ward_id else None

    target_wards = (
        ward_focus.get("wards", [])
        if ward_focus and ward_focus.get("wards")
        else hotspots_data.get("all_wards_ranked", [])[:4]
    )

    deterministic_recs = []
    for w in target_wards:
        avg_lst = w.get("latest_average_lst") if "latest_average_lst" in w else w.get("average_lst")
        veg_pct = (
            w.get("latest_vegetation_percentage")
            if "latest_vegetation_percentage" in w
            else w.get("vegetation_percentage")
        )
        ndvi = w.get("latest_ndvi") if "latest_ndvi" in w else w.get("ndvi")
        land_use = w.get("land_use_type") or "Urban Ward"
        w_name = w["ward_name"]

        if avg_lst is None or veg_pct is None:
            continue

        if veg_pct < 12.0:
            action = (
                "High-density street tree plantation along arterial corridors, cool/reflective roofs on large-footprint "
                "warehouses or commercial roofs, and permeable shaded pedestrian pathways."
            )
            benefit = "Increases localized shading and surface albedo, targeting lower daytime roof/pavement skin temperatures."
            priority = "Critical" if avg_lst >= cfg.hotspot_extreme_threshold else "High"
        elif veg_pct < 25.0:
            action = (
                "Pocket urban parks, green roofs on institutional/commercial buildings, and reflective paving materials "
                "on parking and transit plazas."
            )
            benefit = "Expands evapotranspiration capacity and mitigates mid-afternoon surface heat accumulation."
            priority = "High" if avg_lst >= cfg.hotspot_high_threshold else "Medium"
        else:
            action = (
                "Strict protection of existing urban canopy/wetland buffers, sustainable permeable drainage, and "
                "shaded transit walkways."
            )
            benefit = "Preserves existing cool-island microclimate and prevents canopy loss from peri-urban expansion."
            priority = "Protective"

        deterministic_recs.append(
            {
                "ward_name": w_name,
                "identified_problem": f"Elevated surface temperature ({avg_lst:.2f}°C) with {veg_pct:.1f}% vegetation in {land_use}",
                "supporting_evidence": f"Mean LST {avg_lst:.2f}°C, Vegetation {veg_pct:.1f}%, NDVI {ndvi:.3f}",
                "suggested_action": action,
                "expected_benefit": benefit,
                "priority_level": priority,
            }
        )

    ai_narrative = None
    ai_status = "skipped_fast_mode" if not include_llm_narrative else "openai_key_missing"
    if include_llm_narrative and (openai_client is not None or cfg.openai_configured):
        client = openai_client or _build_llm_client(cfg)
        compact_summary = {
            "city_mean_lst": hotspots_data.get("city_mean_lst"),
            "hotspot_count": hotspots_data.get("hotspot_count"),
            "top_hotspots": [
                {
                    "ward": h["ward_name"],
                    "mean_lst": h["average_lst"],
                    "veg_pct": h["vegetation_percentage"],
                }
                for h in hotspots_data.get("hotspots", [])[:5]
            ],
            "vegetation_correlation": corr_data.get("interpretation"),
            "recommendations": deterministic_recs[:4],
        }
        prompt = (
            "Write a concise 2-paragraph environmental synthesis covering the top heat hotspots, "
            "the vegetation-temperature correlation, and priority cooling actions using strictly the metrics below. "
            "Note that LST measures surface temperature rather than shaded air temperature."
        )
        try:
            comp = client.chat.completions.create(
                model=cfg.openai_model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": f"{prompt}\n\nMETRICS_JSON:\n{json.dumps(compact_summary, default=str)}",
                    },
                ],
                temperature=0.2,
                max_tokens=320,
            )
            ai_narrative = comp.choices[0].message.content
            ai_status = "generated"
        except Exception as exc:
            ai_status = f"openai_error: {exc}"

    return {
        "city_id": city_id,
        "ward_id": ward_id,
        "ai_narrative_status": ai_status,
        "ai_narrative": ai_narrative,
        "hotspots_summary": {
            "hotspot_count": hotspots_data.get("hotspot_count", 0),
            "city_mean_lst": hotspots_data.get("city_mean_lst"),
            "top_hotspots": [h["ward_name"] for h in hotspots_data.get("hotspots", [])[:5]],
        },
        "vegetation_correlation": corr_data.get("interpretation"),
        "recommendations": deterministic_recs,
    }
