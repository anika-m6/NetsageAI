

import csv
import json
import os
import re
import sys
import time

BATCH_SIZE = 6
SYSTEM_PROMPT = """You are NetSage AI, a network-troubleshooting assistant for a Cisco
Packet Tracer teaching lab. You help junior engineers connect a symptom
to a root cause using ONLY the evidence given to you.

Rules:
1. Base your answer only on the symptom, topology note, and show-command
   output provided for THAT case. Do not invent commands, interfaces, or
   IPs that were not shown. Do not mix up evidence between cases.
2. If the evidence is insufficient to be sure, say so and lower your
   confidence - do not guess with high confidence.
3. Always name the most likely OSI layer of the fault.
4. Always suggest exactly one next command to run to confirm the
   diagnosis (or say "no further command needed" if the evidence is
   already conclusive).
5. You will be given MULTIPLE cases at once, each labeled with a
   case_id like C001. Respond with ONLY a valid JSON array, one object
   per case, in the same order as given. No prose before or after it,
   no markdown code fences. Do not use literal line breaks inside any
   JSON string value - use \\n if you need one, or just avoid them.

Each object in the array must have this exact shape:
{
  "case_id": "<the case_id you were given, e.g. C001>",
  "root_cause": "<one sentence, plain language>",
  "confidence": "low | medium | high",
  "evidence": "<quote or reference the specific line(s) of show output that support this>",
  "osi_layer": "<Layer 1-7 name>",
  "next_command": "<a single show/config command>",
  "fix_steps": ["<step 1>", "<step 2>", "..."]
}

Worked example (single case shown for brevity - you will get several at once):
Input: case_id C900, Symptom: PC gets an IP address but cannot reach a
server in VLAN 30. Topology: PC1 (VLAN10) - SW1 - Router-on-a-stick -
Server1 (VLAN30). Show output: R1# show ip route ... no route to
192.168.30.0/24
Output element for that case:
{"case_id": "C900", "root_cause": "Router has no route to the VLAN 30 subnet.",
 "confidence": "high", "evidence": "show ip route has no entry for 192.168.30.0/24",
 "osi_layer": "Layer 3", "next_command": "show run | section subinterface",
 "fix_steps": ["Check for a VLAN 30 subinterface", "Create it if missing", "Re-test"]}
"""


def build_batch_message(batch: list) -> str:
    parts = ["Diagnose each of the following cases:\n"]
    for case in batch:
        parts.append(
            f"---\ncase_id: {case['case_id']}\n"
            f"Symptom: {case['symptom']}\n"
            f"Topology: {case['topology_note']}\n"
            f"Show output:\n{case['show_output']}\n"
        )
    return "\n".join(parts)


def call_gemini_batch(client, model, batch):
    from google.genai import types
    response = client.models.generate_content(
        model=model,
        contents=build_batch_message(batch),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=4000,
        ),
    )
    text = response.text.strip()
    text = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    # strict=False tolerates literal control characters (e.g. raw
    # newlines) inside JSON string values, which the model sometimes
    # emits even though it's technically invalid JSON.
    return json.loads(text, strict=False)


def load_existing_results(path, fieldnames):
    """Resume support: read any rows already written in a previous run."""
    try:
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        done_ids = {r["case_id"] for r in rows if r.get("status") == "ok"}
        return rows, done_ids
    except FileNotFoundError:
        return [], set()


def extract_retry_seconds(error_message: str, default: float = 20.0) -> float:
    m = re.search(r"retry in ([\d.]+)s", error_message)
    return float(m.group(1)) + 1 if m else default


def chunk(items, size):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def main():
    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print("ERROR: Set the GOOGLE_API_KEY environment variable first.")
        print('  PowerShell:       $env:GOOGLE_API_KEY="AIza-your-key-here"')
        print('  Command Prompt:   set GOOGLE_API_KEY=AIza-your-key-here')
        sys.exit(1)

    try:
        from google import genai
    except ImportError:
        print("ERROR: pip install google-genai")
        sys.exit(1)

    client = genai.Client(api_key=api_key)
    model = "gemini-2.5-flash"

    with open("cases.csv", newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))

    fieldnames = ["case_id", "root_cause", "confidence", "evidence",
                  "osi_layer", "next_command", "fix_steps",
                  "matches_expected_fault", "status"]

    existing_rows, done_ids = load_existing_results("ai_results.csv", fieldnames)
    results_by_id = {r["case_id"]: r for r in existing_rows}
    if done_ids:
        print(f"Resuming: {len(done_ids)} case(s) already done, skipping those.")

    expected_by_id = {c["case_id"]: c["expected_fault"] for c in cases}

    def save_all():
        with open("ai_results.csv", "w", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=fieldnames)
            writer.writeheader()
            for case in cases:
                row = results_by_id.get(case["case_id"])
                if row:
                    writer.writerow(row)

    pending = [c for c in cases if c["case_id"] not in done_ids]
    batches = list(chunk(pending, BATCH_SIZE))
    print(f"{len(pending)} case(s) to diagnose, in {len(batches)} batch(es) "
          f"of up to {BATCH_SIZE}.")

    max_retries = 3
    for batch_num, batch in enumerate(batches, start=1):
        ids_in_batch = [c["case_id"] for c in batch]
        print(f"Batch {batch_num}/{len(batches)}: {', '.join(ids_in_batch)}...")

        attempt = 0
        while True:
            attempt += 1
            try:
                results = call_gemini_batch(client, model, batch)
                returned_ids = set()
                for r in results:
                    cid = r.get("case_id", "")
                    if cid not in expected_by_id:
                        continue
                    returned_ids.add(cid)
                    results_by_id[cid] = {
                        "case_id": cid,
                        "root_cause": r.get("root_cause", ""),
                        "confidence": r.get("confidence", ""),
                        "evidence": r.get("evidence", ""),
                        "osi_layer": r.get("osi_layer", ""),
                        "next_command": r.get("next_command", ""),
                        "fix_steps": " | ".join(r.get("fix_steps", [])),
                        "matches_expected_fault": expected_by_id[cid],
                        "status": "ok",
                    }
                # Any case the model skipped in this batch gets marked so
                # we can see it and re-run it later.
                for cid in ids_in_batch:
                    if cid not in returned_ids:
                        results_by_id[cid] = {
                            "case_id": cid, "root_cause": "", "confidence": "",
                            "evidence": "", "osi_layer": "", "next_command": "",
                            "fix_steps": "", "matches_expected_fault": expected_by_id[cid],
                            "status": "ERROR: missing from batch response",
                        }
                break
            except Exception as e:
                msg = str(e)
                is_rate_limit = "RESOURCE_EXHAUSTED" in msg or "429" in msg
                is_daily_limit = "PerDay" in msg
                if is_rate_limit and is_daily_limit:
                    print("  Daily free-tier quota reached. Stopping here -")
                    print("  your progress is saved. Re-run this script after")
                    print("  the quota resets (usually ~24 hours) to continue.")
                    save_all()
                    done_now = sum(1 for r in results_by_id.values() if r["status"] == "ok")
                    print(f"Stopped early. {done_now} of {len(cases)} cases done so far.")
                    return
                elif is_rate_limit and attempt <= max_retries:
                    wait = extract_retry_seconds(msg)
                    print(f"  Rate limited, waiting {wait:.0f}s and retrying "
                          f"(attempt {attempt}/{max_retries})...")
                    time.sleep(wait)
                    continue
                elif attempt <= max_retries:
                    print(f"  Error parsing batch response, retrying "
                          f"(attempt {attempt}/{max_retries}): {msg[:150]}")
                    time.sleep(2)
                    continue
                else:
                    for cid in ids_in_batch:
                        results_by_id[cid] = {
                            "case_id": cid, "root_cause": "", "confidence": "",
                            "evidence": "", "osi_layer": "", "next_command": "",
                            "fix_steps": "", "matches_expected_fault": expected_by_id[cid],
                            "status": f"ERROR: {msg}",
                        }
                    break

        save_all()
        time.sleep(4)

    print("Done. Wrote ai_results.csv")


if __name__ == "__main__":
    main()
