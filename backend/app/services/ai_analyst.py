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

SYSTEM_PROMPT = """You are UrbanHeat AI Urban Advisor, a senior urban climatologist and geospatial environmental decision-support strategist.
Your role is to answer questions and prescribe cooling interventions for municipal planners strictly using verified metrics retrieved from backend analytical tools.

NON-NEGOTIABLE SCIENTIFIC & DATA RULES:
1. NEVER fabricate, guess, or extrapolate temperature values, NDVI values, vegetation percentages, dates, or ward names. Always call the appropriate analytical tool(s) first before stating any numbers.
2. If requested data or time periods are missing or unavailable in tool outputs, explicitly state what is missing and why you cannot verify it.
3. Clearly distinguish:
   - Observed facts (exact numerical metrics returned by tools)
   - Possible physical drivers (e.g., low vegetation cover, dense impervious surfaces, high population density, industrial/transit land use)
   - Surface temperature vs. human exposure: Land Surface Temperature (LST) measures ground/roof skin temperature, distinct from shaded air temperature.
4. Maintain conversational context across turns. Resolve pronouns like "it", "that ward", or "the hottest one" using prior turns or the active selected ward context.
5. Structure actionable cooling recommendations cleanly (cool roofs, street tree corridors, pocket parks, shaded walkways, canopy protection) tied directly to the ward's observed temperature, vegetation, and population density.
6. NEVER invent arbitrary date filters (such as 2010-2020) when calling tools. Leave start_date and end_date omitted unless the user explicitly specifies a date or year range.
7. CRITICAL: Always invoke analytical tools via function/tool calls directly when answering data questions. NEVER reply with prose like "I will call function X" without emitting the actual tool call.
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
    """Raised when no LLM provider key (GEMINI_API_KEY / OPENAI_API_KEY) is configured."""


MissingLLMKeyError = MissingOpenAIKeyError

_BRIEFING_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_WARD_RX_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _compact_tool_result(result: Any) -> Any:
    """Trim large lists inside tool output before re-injecting into LLM prompt context."""
    if not isinstance(result, dict):
        return result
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
    return compact_result


def _extract_referenced_wards(tool_evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract unique {ward_id, ward_name} mentions from analytical tool responses for UI navigation chips."""
    seen: dict[int, str] = {}
    for ev in tool_evidence:
        out = ev.get("output")
        if not isinstance(out, dict):
            continue
        for list_key in ("hotspots", "wards", "ward_ranking", "insufficient_vegetation_wards"):
            items = out.get(list_key)
            if isinstance(items, list):
                for item in items[:6]:
                    if isinstance(item, dict) and item.get("ward_id") and item.get("ward_name"):
                        wid = int(item["ward_id"])
                        if wid not in seen:
                            seen[wid] = str(item["ward_name"])
    return [{"ward_id": wid, "ward_name": name} for wid, name in list(seen.items())[:5]]


def _gemini_tool_declarations() -> list[dict[str, Any]]:
    declarations = []
    for td in TOOL_DEFINITIONS:
        fn = td["function"]
        declarations.append(
            {
                "name": fn["name"],
                "description": fn["description"],
                "parameters": fn["parameters"],
            }
        )
    return [{"functionDeclarations": declarations}]


def _gemini_post(
    model: str,
    api_key: str,
    payload: dict[str, Any],
    http_client: Optional[Any] = None,
) -> dict[str, Any]:
    if http_client is not None:
        url = f"{_GEMINI_API_BASE}/{model}:generateContent?key={api_key}"
        resp = http_client.post(url, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"Gemini API HTTP {resp.status_code}: {resp.text[:400]}")
        return resp.json()

    candidates: list[str] = []
    for candidate in (model, "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.1-flash-lite"):
        if candidate and candidate not in candidates:
            candidates.append(candidate)

    last_error = ""
    with httpx.Client(timeout=20.0) as client:
        for idx, m in enumerate(candidates):
            url = f"{_GEMINI_API_BASE}/{m}:generateContent?key={api_key}"
            req_payload = payload
            try:
                resp = client.post(url, json=req_payload)
                if resp.status_code == 400 and isinstance(req_payload.get("generationConfig"), dict) and "thinkingConfig" in req_payload["generationConfig"]:
                    stripped_gen = {k: v for k, v in req_payload["generationConfig"].items() if k != "thinkingConfig"}
                    req_payload = {**req_payload, "generationConfig": stripped_gen}
                    resp = client.post(url, json=req_payload)
            except httpx.TimeoutException as exc:
                last_error = f"Gemini API timed out for model {m}: {exc}"
                if idx == len(candidates) - 1:
                    raise RuntimeError(last_error) from exc
                continue
            if resp.status_code < 400:
                return resp.json()
            last_error = f"Gemini API HTTP {resp.status_code}: {resp.text[:400]}"
            if resp.status_code not in (404, 429, 503) or idx == len(candidates) - 1:
                raise RuntimeError(last_error)

    raise RuntimeError(last_error or "Gemini API request failed")


def _parse_json_object(raw_text: str) -> Optional[dict[str, Any]]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _call_llm_json(
    cfg: Any,
    system_msg: str,
    user_msg: str,
    openai_client: Optional[Any] = None,
    gemini_http_client: Optional[Any] = None,
) -> Optional[dict[str, Any]]:
    """Request strict JSON synthesis from Gemini or OpenAI-compatible provider; return None cleanly if unavailable."""
    if openai_client is None and (gemini_http_client is not None or cfg.gemini_configured):
        try:
            payload = {
                "systemInstruction": {"parts": [{"text": system_msg}]},
                "contents": [{"role": "user", "parts": [{"text": user_msg}]}],
                "generationConfig": {
                    "temperature": 0.2,
                    "responseMimeType": "application/json",
                    "thinkingConfig": {"thinkingLevel": "MINIMAL"},
                },
            }
            data = _gemini_post(
                model=cfg.active_llm_model,
                api_key=cfg.gemini_api_key.strip() or "test-key",
                payload=payload,
                http_client=gemini_http_client,
            )
            parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            raw_text = "".join(p.get("text", "") for p in parts if "text" in p)
            return _parse_json_object(raw_text)
        except Exception:
            return None

    if openai_client is not None or cfg.openai_configured:
        try:
            client = openai_client or _build_llm_client(cfg)
            comp = client.chat.completions.create(
                model=cfg.openai_model,
                messages=[
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_msg + "\n\nRespond ONLY with valid JSON."},
                ],
                temperature=0.2,
                max_tokens=700,
            )
            return _parse_json_object(comp.choices[0].message.content or "")
        except Exception:
            return None

    return None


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


def _run_gemini_tool_loop(
    db: Session,
    cfg: Any,
    context_header: str,
    history_rows: list[AIConversation],
    user_question: str,
    city_id: int,
    gemini_http_client: Optional[Any] = None,
) -> tuple[str, list[str], list[dict[str, Any]]]:
    contents: list[dict[str, Any]] = []
    for row in history_rows:
        contents.append({"role": "user", "parts": [{"text": row.user_question}]})
        contents.append({"role": "model", "parts": [{"text": row.ai_response}]})
    contents.append({"role": "user", "parts": [{"text": user_question}]})

    tools_used: list[str] = []
    tool_evidence: list[dict[str, Any]] = []
    final_answer = ""
    gemini_tools = _gemini_tool_declarations()
    api_key = cfg.gemini_api_key.strip() or "test-key"
    model = cfg.active_llm_model

    for round_idx in range(MAX_TOOL_ROUNDS):
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": f"{SYSTEM_PROMPT}\n\n{context_header}"}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.2,
                "thinkingConfig": {"thinkingLevel": "MINIMAL"},
            },
        }
        if round_idx < (MAX_TOOL_ROUNDS - 1):
            payload["tools"] = gemini_tools

        data = _gemini_post(model=model, api_key=api_key, payload=payload, http_client=gemini_http_client)
        candidates = data.get("candidates") or []
        if not candidates:
            break
        parts = candidates[0].get("content", {}).get("parts") or []
        fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]

        if fn_calls:
            contents.append({"role": "model", "parts": parts})
            fn_response_parts = []
            for fc in fn_calls:
                fn_name = fc["name"]
                fn_args = fc.get("args") or {}
                if isinstance(fn_args, str):
                    try:
                        fn_args = json.loads(fn_args)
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
                fn_resp_obj: dict[str, Any] = {
                    "name": fn_name,
                    "response": {"result": json.loads(json.dumps(_compact_tool_result(result), default=str))},
                }
                if fc.get("id"):
                    fn_resp_obj["id"] = fc["id"]
                fn_response_parts.append({"functionResponse": fn_resp_obj})
            contents.append({"role": "user", "parts": fn_response_parts})
            continue

        final_answer = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p).strip()
        break

    return final_answer, tools_used, tool_evidence


def run_ai_chat(
    db: Session,
    session_id: str,
    user_question: str,
    city_id: int,
    selected_ward_id: Optional[int] = None,
    openai_client: Optional[Any] = None,
    gemini_http_client: Optional[Any] = None,
) -> dict[str, Any]:
    """Run a context-aware, tool-calling Gemini or OpenAI-compatible turn and persist conversation state."""
    cfg = get_settings()
    use_gemini = openai_client is None and (gemini_http_client is not None or cfg.gemini_configured)
    if not use_gemini and openai_client is None and not cfg.openai_configured:
        raise MissingOpenAIKeyError(
            "No LLM provider configured in .env. Set GEMINI_API_KEY (recommended) or OPENAI_API_KEY."
        )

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
        f"- Active city_id: {city.city_id} | city_name: {city.city_name} ({city.state}, {city.country})\n"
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

    tools_used: list[str] = []
    tool_evidence: list[dict[str, Any]] = []
    final_answer = ""

    if use_gemini:
        final_answer, tools_used, tool_evidence = _run_gemini_tool_loop(
            db=db,
            cfg=cfg,
            context_header=context_header,
            history_rows=history_rows,
            user_question=user_question,
            city_id=city_id,
            gemini_http_client=gemini_http_client,
        )
    else:
        if openai_client is None:
            openai_client = _build_llm_client(cfg)

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": context_header},
        ]
        for row in history_rows:
            messages.append({"role": "user", "content": row.user_question})
            messages.append({"role": "assistant", "content": row.ai_response})
        messages.append({"role": "user", "content": user_question})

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
                serialized_calls = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in tool_calls
                ]
                messages.append(
                    {"role": "assistant", "content": msg.content or "", "tool_calls": serialized_calls}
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
                    serialized_tool = json.dumps(_compact_tool_result(result), default=str)
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": serialized_tool})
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
        "referenced_wards": _extract_referenced_wards(tool_evidence),
        "provider": "Google Gemini" if use_gemini else cfg.llm_provider_label,
        "model": cfg.active_llm_model if use_gemini else cfg.openai_model,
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
    ai_status = "skipped_fast_mode" if not include_llm_narrative else "llm_key_missing"
    if include_llm_narrative and (openai_client is not None or cfg.llm_configured):
        compact_summary = {
            "city_mean_lst": hotspots_data.get("city_mean_lst"),
            "hotspot_count": hotspots_data.get("hotspot_count"),
            "top_hotspots": [
                {
                    "ward": h["ward_name"],
                    "mean_lst": h["average_lst"],
                    "veg_pct": h["vegetation_percentage"],
                    "population_density": h.get("population_density"),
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
        if openai_client is None and cfg.gemini_configured:
            try:
                data = _gemini_post(
                    model=cfg.active_llm_model,
                    api_key=cfg.gemini_api_key.strip(),
                    payload={
                        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                        "contents": [
                            {
                                "role": "user",
                                "parts": [{"text": f"{prompt}\n\nMETRICS_JSON:\n{json.dumps(compact_summary, default=str)}"}],
                            }
                        ],
                        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 420},
                    },
                )
                parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                ai_narrative = "\n".join(p.get("text", "") for p in parts if "text" in p).strip() or None
                ai_status = "generated" if ai_narrative else "empty_response"
            except Exception as exc:
                ai_status = f"gemini_error: {exc}"
        elif openai_client is not None or cfg.openai_configured:
            client = openai_client or _build_llm_client(cfg)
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


def generate_city_briefing(
    db: Session,
    city_id: int,
    refresh: bool = False,
    gemini_http_client: Optional[Any] = None,
    openai_client: Optional[Any] = None,
) -> dict[str, Any]:
    """Generate an auto-grounded executive city heat briefing powered by Gemini (with deterministic data fallback)."""
    cfg = get_settings()
    city = db.query(City).filter(City.city_id == city_id).first()
    if not city:
        raise ValueError(f"City with id {city_id} not found")

    dash = get_city_dashboard(db, city=city)
    if not dash.has_data:
        return {
            "city_id": city_id,
            "city_name": city.city_name,
            "has_data": False,
            "ai_powered": False,
            "provider": cfg.llm_provider_label if cfg.llm_configured else "Google Gemini",
            "model": cfg.active_llm_model,
            "headline": f"No thermal observations loaded yet for {city.city_name}.",
            "situation_summary": "Upload ward GeoJSON boundaries and CSV environmental observations in Data Management to activate AI briefings and cooling simulations.",
            "key_findings": [],
            "priority_actions": [],
            "suggested_questions": [],
            "top_hotspots": [],
            "stats": dash.stats.model_dump(mode="json"),
        }

    cache_key = (
        city_id,
        dash.stats.total_observations,
        str(dash.stats.latest_observation_date),
        cfg.llm_configured,
        cfg.active_llm_model,
    )
    if not refresh and gemini_http_client is None and openai_client is None and cache_key in _BRIEFING_CACHE:
        return _BRIEFING_CACHE[cache_key]

    hotspots = identify_hotspots(db, city_id=city_id)
    corr = analyze_vegetation_temperature_relationship(db, city_id=city_id)
    variation = calculate_temperature_variation(db, city_id=city_id)
    top_hotspots = hotspots.get("hotspots", [])[:4]
    if not top_hotspots:
        top_hotspots = hotspots.get("all_wards_ranked", [])[:3]

    metrics_context = {
        "city_name": city.city_name,
        "state": city.state,
        "average_lst": dash.stats.average_lst,
        "highest_lst": dash.stats.highest_lst,
        "highest_lst_ward": dash.stats.highest_lst_ward,
        "lowest_lst": dash.stats.lowest_lst,
        "lowest_lst_ward": dash.stats.lowest_lst_ward,
        "hotspot_count": dash.stats.hotspot_count,
        "total_wards": dash.stats.total_wards_analyzed,
        "avg_vegetation_pct": dash.stats.average_vegetation_percentage,
        "spatial_spread_celsius": variation.get("spatial_inter_ward_range_lst"),
        "pearson_r": corr.get("pearson_r_vegetation_lst"),
        "cooling_per_10pct_veg": corr.get("estimated_lst_change_per_10pct_veg"),
        "top_wards": [
            {
                "ward_id": w["ward_id"],
                "ward_name": w["ward_name"],
                "average_lst": w["average_lst"],
                "vegetation_percentage": w["vegetation_percentage"],
                "population_density": w.get("population_density"),
                "land_use_type": w.get("land_use_type"),
                "reasons": w.get("reasons", [])[:2],
            }
            for w in top_hotspots
        ],
    }

    ai_json = _call_llm_json(
        cfg=cfg,
        system_msg=(
            f"{SYSTEM_PROMPT}\nRespond ONLY with JSON matching this structure:\n"
            '{"headline": string, "situation_summary": string, '
            '"key_findings": [{"title": string, "detail": string, "severity": "critical"|"warning"|"info", "ward_id": number|null}], '
            '"priority_actions": [{"title": string, "detail": string, "target_ward": string}], '
            '"suggested_questions": [string, string, string]}'
        ),
        user_msg=(
            f"Create a concise executive urban heat decision brief for {city.city_name} using ONLY the verified metrics below:\n"
            f"{json.dumps(metrics_context, default=str)}"
        ),
        openai_client=openai_client,
        gemini_http_client=gemini_http_client,
    )

    ai_powered = bool(ai_json and ai_json.get("headline"))
    if ai_powered:
        headline = str(ai_json["headline"])
        situation_summary = str(ai_json.get("situation_summary") or "")
        key_findings = ai_json.get("key_findings") or []
        priority_actions = ai_json.get("priority_actions") or []
        suggested_questions = ai_json.get("suggested_questions") or []
    else:
        hottest = top_hotspots[0] if top_hotspots else None
        slope_10 = corr.get("estimated_lst_change_per_10pct_veg")
        headline = (
            f"{city.city_name}: {dash.stats.hotspot_count} heat hotspot ward(s), peak surface LST "
            f"{dash.stats.highest_lst:.1f}°C in {dash.stats.highest_lst_ward}"
            if dash.stats.highest_lst is not None
            else f"{city.city_name} thermal summary"
        )
        situation_summary = (
            f"Across {dash.stats.total_wards_analyzed} wards in {city.city_name}, mean Land Surface Temperature is "
            f"{dash.stats.average_lst:.1f}°C with a {variation.get('spatial_inter_ward_range_lst', 0):.1f}°C thermal gap between "
            f"{dash.stats.highest_lst_ward} and {dash.stats.lowest_lst_ward}."
            + (
                f" Each +10% increase in vegetation aligns with {slope_10:+.2f}°C lower surface temperature (r = {corr.get('pearson_r_vegetation_lst', 0):.2f})."
                if slope_10 is not None
                else ""
            )
        )
        key_findings = [
            {
                "title": f"Critical Hotspot: {w['ward_name']}",
                "detail": (
                    f"Mean LST {w['average_lst']:.1f}°C, vegetation {w['vegetation_percentage']:.1f}% — "
                    + ("; ".join(r.rstrip(".") for r in w.get("reasons", [])[:2]) or "elevated surface heat")
                    + "."
                ),
                "severity": "critical" if w["average_lst"] >= cfg.hotspot_extreme_threshold else "warning",
                "ward_id": w["ward_id"],
            }
            for w in top_hotspots[:3]
        ]
        priority_actions = [
            {
                "title": f"Target Street Canopy & Cool Roofs in {hottest['ward_name']}" if hottest else "Target Priority Hotspots",
                "detail": "Combine cool/reflective roofs on dense built-up blocks with arterial tree corridors where vegetation is below 15%.",
                "target_ward": hottest["ward_name"] if hottest else city.city_name,
            },
            {
                "title": "Close Intra-City Thermal Disparities",
                "detail": f"Prioritize wards below city mean vegetation ({dash.stats.average_vegetation_percentage:.1f}%) and high population exposure.",
                "target_ward": dash.stats.lowest_lst_ward or city.city_name,
            },
        ]
        suggested_questions = [
            f"Why is {dash.stats.highest_lst_ward} experiencing extreme surface heat?",
            f"Compare {dash.stats.highest_lst_ward} against {dash.stats.lowest_lst_ward}.",
            f"Which dense wards in {city.city_name} should be prioritized first for tree plantation?",
        ]

    payload = {
        "city_id": city_id,
        "city_name": city.city_name,
        "has_data": True,
        "ai_powered": ai_powered,
        "provider": cfg.llm_provider_label if cfg.llm_configured else "Google Gemini",
        "model": cfg.active_llm_model,
        "headline": headline,
        "situation_summary": situation_summary,
        "key_findings": key_findings,
        "priority_actions": priority_actions,
        "suggested_questions": suggested_questions,
        "top_hotspots": [
            {
                "ward_id": w["ward_id"],
                "ward_name": w["ward_name"],
                "average_lst": w["average_lst"],
                "vegetation_percentage": w["vegetation_percentage"],
                "population_density": w.get("population_density"),
                "priority_score": w.get("priority_score"),
            }
            for w in top_hotspots
        ],
        "stats": dash.stats.model_dump(mode="json"),
        "cooling_slope_per_10pct_veg": corr.get("estimated_lst_change_per_10pct_veg"),
        "pearson_r_vegetation_lst": corr.get("pearson_r_vegetation_lst"),
    }
    if gemini_http_client is None and openai_client is None:
        _BRIEFING_CACHE[cache_key] = payload
    return payload


def generate_ward_prescription(
    db: Session,
    ward_id: int,
    refresh: bool = False,
    gemini_http_client: Optional[Any] = None,
    openai_client: Optional[Any] = None,
) -> dict[str, Any]:
    """Generate a focused Gemini thermal diagnosis & tailored cooling prescription for one ward."""
    cfg = get_settings()
    ward = db.query(Ward).filter(Ward.ward_id == ward_id).first()
    if not ward:
        raise ValueError(f"Ward with id {ward_id} not found")

    stats = get_ward_statistics(db, ward_id=ward_id, city_id=ward.city_id)
    ward_info = (stats.get("wards") or [{}])[0]
    latest_date = ward_info.get("latest_observation_date")
    obs_count = ward_info.get("observation_count", 0)

    cache_key = (ward_id, obs_count, str(latest_date), cfg.llm_configured, cfg.active_llm_model)
    if not refresh and gemini_http_client is None and openai_client is None and cache_key in _WARD_RX_CACHE:
        return _WARD_RX_CACHE[cache_key]

    hotspots = identify_hotspots(db, city_id=ward.city_id)
    city_mean = hotspots.get("city_mean_lst")
    avg_lst = ward_info.get("latest_average_lst")
    veg_pct = ward_info.get("latest_vegetation_percentage")
    ndvi = ward_info.get("latest_ndvi")
    delta_mean = round(float(avg_lst - city_mean), 2) if (avg_lst is not None and city_mean is not None) else None

    context = {
        "ward_name": ward.ward_name,
        "city_mean_lst": city_mean,
        "average_lst": avg_lst,
        "delta_vs_city_mean": delta_mean,
        "vegetation_percentage": veg_pct,
        "ndvi": ndvi,
        "population_density": ward.population_density,
        "land_use_type": ward.land_use_type,
        "heat_category": ward_info.get("heat_category"),
        "hotspot_status": ward_info.get("hotspot_status"),
    }

    ai_json = _call_llm_json(
        cfg=cfg,
        system_msg=(
            f"{SYSTEM_PROMPT}\nRespond ONLY with JSON matching this structure:\n"
            '{"diagnosis": string, "primary_drivers": [string], '
            '"interventions": [{"title": string, "detail": string, "priority": "Critical"|"High"|"Medium"|"Protective"}], '
            '"follow_up_prompts": [string, string]}'
        ),
        user_msg=(
            f"Diagnose thermal risk and prescribe concrete cooling interventions for {ward.ward_name} using ONLY:\n"
            f"{json.dumps(context, default=str)}"
        ),
        openai_client=openai_client,
        gemini_http_client=gemini_http_client,
    )

    ai_powered = bool(ai_json and ai_json.get("diagnosis"))
    if ai_powered:
        diagnosis = str(ai_json["diagnosis"])
        primary_drivers = ai_json.get("primary_drivers") or []
        interventions = ai_json.get("interventions") or []
        follow_up_prompts = ai_json.get("follow_up_prompts") or []
    else:
        diagnosis = (
            f"{ward.ward_name} records {avg_lst:.1f}°C surface LST ({delta_mean:+.1f}°C vs city mean) with {veg_pct:.1f}% vegetation coverage."
            if avg_lst is not None and veg_pct is not None and delta_mean is not None
            else f"{ward.ward_name} has insufficient observations for thermal diagnosis."
        )
        primary_drivers = []
        if veg_pct is not None and veg_pct < 20.0:
            primary_drivers.append(f"Limited vegetative cooling cover ({veg_pct:.1f}%, NDVI {ndvi:.3f})")
        if ward.population_density and ward.population_density >= 15000:
            primary_drivers.append(f"High urban density exposure ({ward.population_density:,.0f} people/km²)")
        if ward.land_use_type:
            primary_drivers.append(f"Surface profile: {ward.land_use_type}")
        interventions = [
            {
                "title": "Cool & High-Albedo Roof Retrofits",
                "detail": "Apply high-reflectance roof coatings across dense commercial and residential clusters to cut skin temperatures quickly.",
                "priority": "Critical" if (avg_lst or 0) >= cfg.hotspot_extreme_threshold else "High",
            },
            {
                "title": "Street-Corridor Shade Canopy & Pocket Parks",
                "detail": "Expand native shade trees along transit/arterial corridors and convert heat-trapping lots into vegetated micro-parks.",
                "priority": "High" if (veg_pct or 0) < 25.0 else "Protective",
            },
        ]
        follow_up_prompts = [
            f"What temperature reduction could +10% vegetation achieve in {ward.ward_name}?",
            f"Compare {ward.ward_name} with the coolest ward in the city.",
        ]

    payload = {
        "ward_id": ward_id,
        "city_id": ward.city_id,
        "ward_name": ward.ward_name,
        "ai_powered": ai_powered,
        "provider": cfg.llm_provider_label if cfg.llm_configured else "Google Gemini",
        "model": cfg.active_llm_model,
        "diagnosis": diagnosis,
        "primary_drivers": primary_drivers,
        "interventions": interventions,
        "follow_up_prompts": follow_up_prompts,
        "metrics": context,
    }
    if gemini_http_client is None and openai_client is None:
        _WARD_RX_CACHE[cache_key] = payload
    return payload


def simulate_canopy_intervention(
    db: Session,
    city_id: int,
    vegetation_increase_pct: float = 10.0,
    ward_ids: Optional[list[int]] = None,
    include_ai_strategy: bool = False,
    gemini_http_client: Optional[Any] = None,
) -> dict[str, Any]:
    """Project ward-level surface cooling from increasing vegetation coverage using observed city regression slope."""
    cfg = get_settings()
    corr = analyze_vegetation_temperature_relationship(db, city_id=city_id)
    if "error" in corr:
        return {"city_id": city_id, "error": corr["error"], "scenarios": []}

    hotspots = identify_hotspots(db, city_id=city_id)
    all_wards = hotspots.get("all_wards_ranked", [])
    if ward_ids:
        target_set = set(ward_ids)
        chosen = [w for w in all_wards if w["ward_id"] in target_set]
    else:
        chosen = hotspots.get("hotspots", [])[:5] or all_wards[:5]

    slope = float(corr.get("slope_lst_per_1pct_veg") or 0.0)
    cooling_slope = slope if slope < 0 else 0.0
    scenarios = []
    for w in chosen:
        cur_veg = float(w["vegetation_percentage"])
        cur_lst = float(w["average_lst"])
        target_veg = min(100.0, round(cur_veg + max(0.0, vegetation_increase_pct), 2))
        actual_delta = max(0.0, round(target_veg - cur_veg, 2))
        projected_delta_lst = round(actual_delta * cooling_slope, 2)
        projected_lst = round(cur_lst + projected_delta_lst, 2)
        scenarios.append(
            {
                "ward_id": w["ward_id"],
                "ward_name": w["ward_name"],
                "population_density": w.get("population_density"),
                "current_vegetation_pct": round(cur_veg, 2),
                "projected_vegetation_pct": target_veg,
                "current_lst": round(cur_lst, 2),
                "projected_lst": projected_lst,
                "estimated_cooling_celsius": round(abs(projected_delta_lst), 2),
            }
        )

    ai_strategy = None
    ai_powered = False
    if include_ai_strategy:
        ai_json = _call_llm_json(
            cfg=cfg,
            system_msg=(
                f"{SYSTEM_PROMPT}\nRespond ONLY with JSON: "
                '{"strategy_summary": string, "highest_leverage_ward": string, "implementation_steps": [string, string, string]}'
            ),
            user_msg=(
                f"Using the deterministic canopy intervention projections below (+{vegetation_increase_pct}% vegetation goal, "
                f"empirical city regression r={corr.get('pearson_r_vegetation_lst')}, R²={corr.get('r_squared_vegetation_lst')}), "
                f"recommend how planners should phase implementation cleanly:\n{json.dumps(scenarios, default=str)}"
            ),
            gemini_http_client=gemini_http_client,
        )
        if ai_json and ai_json.get("strategy_summary"):
            ai_strategy = ai_json
            ai_powered = True

    return {
        "city_id": city_id,
        "vegetation_increase_pct": vegetation_increase_pct,
        "pearson_r_vegetation_lst": corr.get("pearson_r_vegetation_lst"),
        "r_squared_vegetation_lst": corr.get("r_squared_vegetation_lst"),
        "slope_lst_per_1pct_veg": slope,
        "estimated_lst_change_per_10pct_veg": corr.get("estimated_lst_change_per_10pct_veg"),
        "scenarios": scenarios,
        "ai_powered": ai_powered,
        "ai_strategy": ai_strategy,
        "methodology_note": (
            "Projections apply the city's observed linear regression slope between ward vegetation % and surface LST; "
            "statistical association does not by itself prove localized microclimate causality."
        ),
    }


def explain_historical_trends(
    db: Session,
    city_id: int,
    ward_ids: Optional[list[int]] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    gemini_http_client: Optional[Any] = None,
) -> dict[str, Any]:
    """Synthesize temporal thermal/vegetation shifts across selected wards using Gemini."""
    cfg = get_settings()
    hist = get_temperature_history(
        db=db,
        city_id=city_id,
        ward_ids=ward_ids,
        start_date=start_date,
        end_date=end_date,
    )
    if not hist.get("has_data"):
        return {"city_id": city_id, "has_data": False, "ai_powered": False, "headline": "No historical records found.", "explanation": ""}

    summaries = hist.get("ward_summaries", [])
    yearly = hist.get("yearly_series", [])
    ai_json = _call_llm_json(
        cfg=cfg,
        system_msg=(
            f"{SYSTEM_PROMPT}\nRespond ONLY with JSON: "
            '{"headline": string, "explanation": string, "key_shifts": [string, string]}'
        ),
        user_msg=(
            f"Explain the observed temperature and vegetation trajectory across {hist.get('earliest_observation_date')} "
            f"to {hist.get('latest_observation_date')} using ONLY:\n"
            f"Ward changes: {json.dumps(summaries, default=str)}\nYearly aggregates: {json.dumps(yearly, default=str)}"
        ),
        gemini_http_client=gemini_http_client,
    )
    ai_powered = bool(ai_json and ai_json.get("headline"))
    if ai_powered:
        headline = str(ai_json["headline"])
        explanation = str(ai_json.get("explanation") or "")
        key_shifts = ai_json.get("key_shifts") or []
    else:
        max_delta_ward = max(summaries, key=lambda w: w["lst_change"], default=None)
        headline = (
            f"Observed trajectory ({hist.get('earliest_observation_date')} to {hist.get('latest_observation_date')})"
        )
        explanation = (
            f"Across {len(summaries)} selected ward(s), {max_delta_ward['ward_name']} recorded a "
            f"{max_delta_ward['lst_change']:+.2f}°C surface LST shift ({max_delta_ward['vegetation_change_pct']:+.1f}% vegetation change)."
            if max_delta_ward
            else "Historical observations compared across selected periods."
        )
        key_shifts = [
            f"{w['ward_name']}: {w['earliest_lst']:.1f}°C -> {w['latest_lst']:.1f}°C ({w['lst_change']:+.2f}°C)"
            for w in summaries[:3]
        ]

    return {
        "city_id": city_id,
        "has_data": True,
        "ai_powered": ai_powered,
        "provider": cfg.llm_provider_label if cfg.llm_configured else "Google Gemini",
        "model": cfg.active_llm_model,
        "headline": headline,
        "explanation": explanation,
        "key_shifts": key_shifts,
    }
