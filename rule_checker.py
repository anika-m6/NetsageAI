import csv
import re

def check_duplicate_ip(text: str):
    ips = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)
    seen = {}
    for ip in ips:
        seen[ip] = seen.get(ip, 0) + 1
    dupes = [ip for ip, count in seen.items() if count > 1 and not ip.endswith(".255")]
    if dupes and ("arp" in text.lower() or "ipconfig" in text.lower()):
        return f"Duplicate IP address detected: {', '.join(set(dupes))}"
    return None


def check_interface_down(text: str):
    if re.search(r"administratively down", text, re.IGNORECASE):
        return "Interface is administratively down (needs 'no shutdown')"
    if re.search(r"is down, line protocol is down", text, re.IGNORECASE):
        return "Interface is physically down (check cable/SFP)"
    return None


def check_gateway_mismatch(text: str):
    gw_match = re.search(r"Default Gateway:\s*(\d+\.\d+\.\d+\.\d+)", text)
    router_ips = re.findall(r"GigabitEthernet\S*\s+(\d+\.\d+\.\d+\.\d+)\s+up\s+up", text)
    if gw_match and router_ips:
        pc_gw = gw_match.group(1)
        if pc_gw not in router_ips:
            return f"PC gateway {pc_gw} does not match any active router interface IP {router_ips}"
    return None


def check_vlan_missing_from_trunk(text: str):
    m = re.search(r"allowed vlans:\s*([\d,\s]+)", text, re.IGNORECASE)
    vlan_ref = re.search(r"VLAN\s*(\d+)", text)
    if m and vlan_ref:
        allowed = {v.strip() for v in m.group(1).split(",")}
        vlan_id = vlan_ref.group(1)
        if vlan_id not in allowed:
            return f"VLAN {vlan_id} referenced in the case but missing from trunk allowed list {sorted(allowed)}"
    return None


def check_missing_route(text: str):
    if re.search(r"no route to \S+", text, re.IGNORECASE):
        target = re.search(r"no route to (\S+)", text, re.IGNORECASE).group(1)
        return f"Routing table has no entry for {target}"
    if re.search(r"Gateway of last resort is not set", text):
        return "No default route configured (gateway of last resort not set)"
    return None


def check_dhcp_pool_empty(text: str):
    if re.search(r"no network statement configured", text, re.IGNORECASE):
        return "DHCP pool has no 'network' statement — no addresses to lease"
    if re.search(r"Leased addresses\s*:\s*(\d+)", text):
        leased = int(re.search(r"Leased addresses\s*:\s*(\d+)", text).group(1))
        total = re.search(r"Total addresses\s*:\s*(\d+)", text)
        if total and leased >= int(total.group(1)) and leased > 0:
            return "DHCP pool exhausted (leased addresses == total addresses)"
    return None


def check_acl_implicit_deny(text: str):
    if re.search(r"implicit deny", text, re.IGNORECASE) and not re.search(r"permit", text, re.IGNORECASE):
        return "ACL has no permit statements — implicit deny-all blocks everything"
    if re.search(r"no ip access-group", text, re.IGNORECASE) or re.search(r"not applied", text, re.IGNORECASE):
        return "ACL exists but is not applied to an interface"
    return None


def check_nat_not_marked(text: str):
    if re.search(r"missing 'ip nat inside'", text, re.IGNORECASE):
        return "NAT inside/outside interfaces not tagged — translation never triggers"
    return None


CHECKS = [
    ("duplicate_ip", check_duplicate_ip),
    ("interface_down", check_interface_down),
    ("gateway_mismatch", check_gateway_mismatch),
    ("vlan_missing_from_trunk", check_vlan_missing_from_trunk),
    ("missing_route", check_missing_route),
    ("dhcp_pool_issue", check_dhcp_pool_empty),
    ("acl_issue", check_acl_implicit_deny),
    ("nat_issue", check_nat_not_marked),
]


def run_checks_on_case(case: dict) -> list:
    """Return a list of (check_name, message) tuples for one case."""
    text = case["show_output"] + "\n" + case.get("symptom", "")
    findings = []
    for name, fn in CHECKS:
        result = fn(text)
        if result:
            findings.append((name, result))
    return findings


def main():
    with open("cases.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        cases = list(reader)

    rows = []
    flagged = 0
    for case in cases:
        findings = run_checks_on_case(case)
        if findings:
            flagged += 1
        for name, message in findings:
            rows.append({
                "case_id": case["case_id"],
                "check_name": name,
                "finding": message,
                "matches_expected_fault": case["expected_fault"],
            })
        if not findings:
            rows.append({
                "case_id": case["case_id"],
                "check_name": "none",
                "finding": "No deterministic rule matched (needs AI/human diagnosis)",
                "matches_expected_fault": case["expected_fault"],
            })

    with open("rule_check_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["case_id", "check_name", "finding", "matches_expected_fault"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Checked {len(cases)} cases. {flagged} had at least one rule-based finding.")
    print("Wrote rule_check_results.csv")


if __name__ == "__main__":
    main()
