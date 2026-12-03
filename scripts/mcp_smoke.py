import asyncio
import json
import os
import sys
from pathlib import Path
from time import monotonic
from datetime import timedelta

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client


USES_SNAKE_CASE = "is_error" in types.CallToolResult.model_fields


def rows(payload):
    if isinstance(payload, list):
        return [value for value in payload if isinstance(value, dict)]
    if isinstance(payload, dict) and "result" in payload:
        return rows(payload["result"])
    if isinstance(payload, dict):
        return [payload]
    return []


async def call(session, name, arguments):
    try:
        result = await session.call_tool(name, arguments)
    except Exception as error:
        protocol_error = getattr(error, "error", None)
        code = getattr(protocol_error, "code", None)
        reason = "timeout" if "timed out" in str(error).lower() else type(error).__name__
        raise RuntimeError(f"{name}: {reason}; protocol code={code}") from None
    if getattr(result, "is_error" if USES_SNAKE_CASE else "isError"):
        error = " ".join(getattr(block, "text", "") for block in result.content)
        for code in (401, 403, 404, 429):
            if f"status={code}" in error:
                raise RuntimeError(f"{name}: HTTP {code}")
        raise RuntimeError(f"{name}: tool returned an error")
    payload = getattr(result, "structured_content" if USES_SNAKE_CASE else "structuredContent", None)
    if payload is not None:
        return payload
    objects = []
    for block in result.content:
        if block.type == "text":
            objects.extend(rows(json.loads(block.text)))
    return objects


async def main():
    connector = Path(__file__).resolve().parents[1]
    env = {"LOCALAPPDATA": os.environ["LOCALAPPDATA"], "FASTMCP_SHOW_SERVER_BANNER": "false"}
    wide_full = "--wide-full" in sys.argv
    server_args = ["-m", "src.huawei_health_mcp.server"]
    if wide_full:
        server_args = ["-c", """
from functools import partial
import httpx
from src.huawei_health_mcp import server

network_timeout = httpx.Timeout(connect=30.0, read=120.0, write=30.0, pool=30.0)
server.create_htc_client = partial(server.create_htc_client, timeout=network_timeout)
server.mcp.run()
"""]
    params = StdioServerParameters(
        command=sys.executable,
        args=server_args,
        cwd=str(connector),
        env=env,
    )
    timeout_seconds = 300 if wide_full else 90
    timeout = timeout_seconds if USES_SNAKE_CASE else timedelta(seconds=timeout_seconds)
    with open(os.devnull, "w", encoding="utf-8") as server_errors:
        async with stdio_client(params, errlog=server_errors) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timeout) as session:
                await session.initialize()
                listed = await session.list_tools()
                names = {tool.name for tool in listed.tools}
                required = {"health_check", "get_recent_activities", "get_activity_detail", "get_sleep_records"}
                assert required <= names, "MCP tools missing"
                health = rows(await call(session, "health_check", {}))
                assert health and health[0].get("status") == "ok", "MCP health check failed"
                print(json.dumps({"mcp_health": "ok", "tool_count": len(names), "tools": sorted(names)}))

                if wide_full:
                    workouts = rows(await call(session, "get_recent_activities", {"limit": 1, "lookback_days": 30}))
                    if not workouts or not workouts[0].get("activity_id"):
                        raise RuntimeError("No activity available for the full MCP response test")
                    started = monotonic()
                    detail = rows(await call(session, "get_activity_detail", {"activity_id": str(workouts[0]["activity_id"]), "lookback_days": 30}))
                    elapsed = round(monotonic() - started, 2)
                    if not detail:
                        raise RuntimeError("The full MCP tool returned no detail object")
                    counts = {}
                    for collector in detail[0].get("details", []):
                        for point in collector.get("sample_points", []):
                            metric = point.get("data_type_name")
                            if metric:
                                counts[metric] = counts.get(metric, 0) + 1
                    if not counts:
                        raise RuntimeError("The full MCP detail object returned no samples")
                    print(json.dumps({"full_detail_mcp_seconds": elapsed,
                                      "compact_bytes": len(json.dumps(detail[0], separators=(",", ":")).encode()),
                                      "total_samples": sum(counts.values()), "full_detail_sample_counts": counts}), flush=True)
                    return

                if "--live-summary" in sys.argv:
                    sleep = rows(await call(session, "get_sleep_records", {"days": 7}))
                    print(json.dumps({"sleep_record_count": len(sleep)}), flush=True)
                    workouts = rows(await call(session, "get_recent_activities", {"limit": 1, "lookback_days": 30}))
                    if not workouts or not workouts[0].get("activity_id"):
                        print(json.dumps({"sampling_summary": "no_activity"}))
                        return
                    summary = rows(await call(session, "get_training_summary", {"activity_id": str(workouts[0]["activity_id"]), "lookback_days": 30}))
                    counts = {
                        item["data_type_name"]: item["sample_count"]
                        for item in summary[0].get("collectors", [])
                        if item.get("data_type_name")
                    } if summary else {}
                    print(json.dumps({"sampling_summary_counts": counts}), flush=True)
                    return
                if "--live" not in sys.argv:
                    return
                print("Checking saved authorization through MCP", flush=True)
                workouts = rows(await call(session, "get_recent_activities", {"limit": 3, "lookback_days": 30}))
                populated = sorted({key for item in workouts for key, value in item.items() if value not in (None, [], {})})
                print(json.dumps({"activity_count": len(workouts), "populated_activity_fields": populated}))
                for activity in workouts[:3]:
                    activity_id = activity.get("activity_id")
                    if not activity_id:
                        continue
                    detail = rows(await call(session, "get_activity_detail", {"activity_id": str(activity_id), "lookback_days": 30}))
                    sample_counts = {}
                    for collector in detail[0].get("details", []) if detail else []:
                        for point in collector.get("sample_points", []):
                            metric = point.get("data_type_name")
                            if metric:
                                sample_counts[metric] = sample_counts.get(metric, 0) + 1
                    print(json.dumps({"activity_sample_counts": sample_counts, "detail_returned": bool(detail)}))
                    if sample_counts:
                        break
                sleep = rows(await call(session, "get_sleep_records", {"days": 7}))
                print(json.dumps({"sleep_record_count": len(sleep)}))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except BaseExceptionGroup as error:
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        if isinstance(error, RuntimeError):
            print(f"Smoke test failed: {error}", file=sys.stderr)
        else:
            print(f"Smoke test failed: {type(error).__name__}", file=sys.stderr)
        raise SystemExit(1)
