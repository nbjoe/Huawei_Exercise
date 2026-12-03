import argparse
import hashlib
import json
import os
import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from time import monotonic

import httpx

from src.huawei_health_mcp.auth.credential_store import CredentialStore
from src.huawei_health_mcp.client import HTCClient, HTCClientError, HTCHTTPError


LOCAL_TIME = timezone(timedelta(hours=8))


def month_offset(month, offset):
    year, index = divmod(month.year * 12 + month.month - 1 + offset, 12)
    return date(year, index + 1, 1)


def epoch_ms(day):
    return int(datetime.combine(day, time(), LOCAL_TIME).timestamp() * 1000)


def emit(**event):
    print(json.dumps(event, ensure_ascii=False), flush=True)


def query_window(client, month, limit):
    start_ms = epoch_ms(month)
    end_ms = epoch_ms(month_offset(month, 1))
    started = monotonic()
    try:
        response = client.query_activity_records(str(start_ms), str(end_ms), limit=limit)
    except HTCHTTPError as error:
        return {"status": f"http_{error.status_code}", "seconds": round(monotonic() - started, 2)}
    except HTCClientError as error:
        cause = error.__cause__
        return {"status": type(cause or error).__name__, "seconds": round(monotonic() - started, 2)}

    elapsed = round(monotonic() - started, 2)
    if not isinstance(response, list):
        api_code = response.get("errorCode", response.get("code")) if isinstance(response, dict) else None
        if not isinstance(api_code, int) and not (isinstance(api_code, str) and api_code.isascii() and api_code.isdecimal()):
            api_code = None
        return {"status": "unexpected_response", "kind": type(response).__name__, "api_code": api_code, "seconds": elapsed}

    identifiers = []
    outside_window = 0
    missing_id = 0
    for record in response:
        if not isinstance(record, dict):
            missing_id += 1
            continue
        stamp = record.get("startTime")
        if not isinstance(stamp, int) or not start_ms <= stamp < end_ms:
            outside_window += 1
            continue
        identifier = record.get("activityId") or record.get("id")
        if not identifier:
            missing_id += 1
            continue
        identifiers.append(hashlib.sha256(str(identifier).encode()).hexdigest())

    status = "saturated" if len(response) >= limit else "ok"
    return {
        "status": status,
        "returned": len(response),
        "in_window_ids": identifiers,
        "outside_window": outside_window,
        "missing_id": missing_id,
        "seconds": elapsed,
    }


def main():
    parser = argparse.ArgumentParser(description="Probe monthly Training Camp activity lists and reuse completed windows.")
    parser.add_argument("--last-month", required=True)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--windows", type=int, default=12)
    parser.add_argument("--max-windows", type=int)
    args = parser.parse_args()
    if not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    if args.windows < 1 or (args.max_windows is not None and args.max_windows < 1):
        parser.error("window counts must be positive")
    try:
        last = date.fromisoformat(args.last_month + "-01")
    except ValueError:
        parser.error("--last-month must use YYYY-MM")
    months = [month_offset(last, -offset) for offset in range(args.windows)]
    credentials = CredentialStore().load()
    if credentials is None:
        emit(status="not_connected")
        return 2

    state_dir = Path(os.environ["LOCALAPPDATA"]) / "HuaweiTrainingCampMCP" / "monthly-probe"
    state_dir.mkdir(exist_ok=True)
    db = sqlite3.connect(state_dir / "probe.sqlite3")
    db.execute("""CREATE TABLE IF NOT EXISTS month_results (
        month TEXT NOT NULL, request_limit INTEGER NOT NULL, result TEXT NOT NULL,
        PRIMARY KEY (month, request_limit))""")

    timeout = httpx.Timeout(connect=30.0, read=120.0, write=30.0, pool=30.0)
    with httpx.Client(headers=credentials.headers, timeout=timeout) as http:
        client = HTCClient(client=http)
        results = []
        processed = 0
        resumed = 0
        for month in months:
            key = (month.strftime("%Y-%m"), args.limit)
            saved = db.execute("SELECT result FROM month_results WHERE month=? AND request_limit=?", key).fetchone()
            if saved:
                result = json.loads(saved[0])
                resumed += 1
                reused = True
            else:
                if args.max_windows is not None and processed >= args.max_windows:
                    break
                result = query_window(client, month, args.limit)
                processed += 1
                reused = False
                if result["status"] in ("ok", "saturated"):
                    with db:
                        db.execute("INSERT INTO month_results VALUES (?, ?, ?)", (*key, json.dumps(result)))

            ids = result.get("in_window_ids", [])
            emit(month=key[0], request_limit=args.limit, reused=reused, unique_in_window=len(set(ids)),
                 **{name: value for name, value in result.items() if name != "in_window_ids"})
            results.append(result)
            if result["status"] in ("http_401", "http_403", "http_429"):
                break

        identifiers = [key for result in results for key in result.get("in_window_ids", [])]
        emit(event="total", request_limit=args.limit, resumed_windows=resumed, attempted_windows=processed,
             observed_windows=len(results), expected_windows=len(months),
             returned_total=sum(row.get("returned", 0) for row in results),
             unique_in_window=len(set(identifiers)), duplicate_in_window=len(identifiers) - len(set(identifiers)),
             outside_window=sum(row.get("outside_window", 0) for row in results),
             invalid_windows=sum(row["status"] not in ("ok", "saturated") for row in results),
             saturated_windows=sum(row["status"] == "saturated" for row in results))
    db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
