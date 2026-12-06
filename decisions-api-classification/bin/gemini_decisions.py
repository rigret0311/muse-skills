#!/usr/bin/env python3
"""Gemini Decisions API helper.

Usage:
  python3 gemini_decisions.py ping
      Send a tiny harmless request (1 noul + 1 choice question) and print
      the raw JSON response. Use this as the connectivity check.
  python3 gemini_decisions.py decide <payload.json>
      POST the payload file to the Decisions API and print the JSON
      response. Payload shape:
        {"model": "gemini-decision-1", "input": "<shared text>",
         "questions": {"<key>": {"type": "choice"|"noul"|"score",
                                 "instructions": "...",
                                 "criteria": {...} or [...]}}}

Auth: set your Gemini API key in the GEMINI_API_KEY environment variable
(see SETUP.md). The key is read from the environment at runtime and sent
only in the x-goog-api-key header to generativelanguage.googleapis.com.
It is never written to a file, argument, or output by this script.
Redirects are refused.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/decisions"
MODEL = "gemini-decision-1"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def decide(payload: dict) -> tuple[dict, float]:
    """POST one Decisions API request. Returns (response_json, seconds)."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. See SETUP.md for how to obtain and "
            "configure an API key."
        )
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        ENDPOINT, data=body, method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )
    start = time.time()
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:2000]
        raise RuntimeError(f"HTTP {e.code} from Decisions API: {detail}") from e
    return result, time.time() - start


def ping() -> int:
    payload = {
        "model": MODEL,
        "input": "The library announced longer opening hours on weekends.",
        "questions": {
            "is_schedule_change": {
                "type": "noul",
                "instructions": "Does the text describe a change to a schedule?",
            },
            "topic": {
                "type": "choice",
                "instructions": "Which topic does the text belong to?",
                "criteria": {
                    "announcement": "A public notice about a service or facility.",
                    "z_other": "Anything else.",
                },
            },
        },
    }
    result, elapsed = decide(payload)
    print(json.dumps({"elapsed_seconds": round(elapsed, 3), "response": result},
                     ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "ping":
        return ping()
    if len(argv) >= 3 and argv[1] == "decide":
        with open(argv[2], encoding="utf-8") as f:
            payload = json.load(f)
        payload.setdefault("model", MODEL)
        result, elapsed = decide(payload)
        print(json.dumps({"elapsed_seconds": round(elapsed, 3), "response": result},
                         ensure_ascii=False, indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
