import requests
import base64
import json
from datetime import datetime

# ── Configuration ──────────────────────────────────────────────────────────────
ADO_PAT         = "YOUR_AZURE_DEVOPS_PAT_HERE"  # <-- Replace with your actual PAT
ADO_ORG         = "o9git"
ADO_PROJECT     = "CoreDev"
ADO_BASE_URL    = "https://o9git.visualstudio.com"
GCHAT_WEBHOOK   = (
    "https://chat.googleapis.com/v1/spaces/AAAAjeGaEIM/messages"
    "?key=AIzaSyDdI0hCZtE6vySjMm-WEfRq3CPzqKqqsHI"
    "&token=Qwwl__nwMz7Qoh6iIjHR9BEiDl4Jv4DL1oBitzR4PfQ"
)

WIQL_QUERY = """
SELECT
    [System.Id],
    [System.WorkItemType],
    [System.Title],
    [System.AssignedTo],
    [System.State],
    [System.Tags]
FROM workitems
WHERE
    [System.TeamProject] = 'CoreDev'
    AND [System.WorkItemType] = 'Bug'
    AND [System.AreaPath] = 'CoreDev\\WebAPI'
    AND [Custom.Regressed] = 'Yes'
    AND NOT [System.State] IN ('Closed', 'Cancelled', 'Resolved')
"""

# ── ADO Helpers ────────────────────────────────────────────────────────────────
def auth_header():
    token = base64.b64encode(f":{ADO_PAT}".encode()).decode()
    return {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/json"
    }

def run_wiql():
    url = f"{ADO_BASE_URL}/{ADO_PROJECT}/_apis/wit/wiql?api-version=7.1"
    resp = requests.post(url, headers=auth_header(), json={"query": WIQL_QUERY})
    resp.raise_for_status()
    return resp.json().get("workItems", [])

def get_work_items(ids):
    all_items = []
    fields = "System.Id,System.Title,System.AssignedTo,System.State"
    for i in range(0, len(ids), 200):          # API max = 200 per request
        batch = ",".join(str(x) for x in ids[i:i+200])
        url = f"{ADO_BASE_URL}/_apis/wit/workitems?ids={batch}&fields={fields}&api-version=7.1"
        resp = requests.get(url, headers=auth_header())
        resp.raise_for_status()
        all_items.extend(resp.json().get("value", []))
    return all_items

def extract_name(assigned_to):
    if not assigned_to:
        return "Unassigned"
    if isinstance(assigned_to, dict):
        return assigned_to.get("displayName", "Unassigned")
    return str(assigned_to)

# ── Google Chat ────────────────────────────────────────────────────────────────
def send_gchat(text: str):
    resp = requests.post(GCHAT_WEBHOOK, json={"text": text})
    resp.raise_for_status()
    return resp.json()

# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    print("Querying Azure DevOps for regressed bugs...")
    refs = run_wiql()

    if not refs:
        print("No open regressed bugs found.")
        send_gchat("✅ *No open regressed bugs* in CoreDev\\WebAPI right now!")
        return

    ids = [r["id"] for r in refs]
    print(f"Found {len(ids)} bugs. Fetching details...")
    items = get_work_items(ids)

    # Build message
    today = datetime.now().strftime("%b %d, %I:%M %p")
    lines = [
        f"🐛 *Regressed Bugs Created By QA — {len(items)} items to be Resolved*",
        f"_(as of {today})_\n"
    ]

    for item in items:
        f       = item["fields"]
        ado_id  = f.get("System.Id", item["id"])
        title   = f.get("System.Title", "N/A")
        state   = f.get("System.State", "N/A")
        assignee = extract_name(f.get("System.AssignedTo"))
        url     = f"https://o9git.visualstudio.com/CoreDev/_workitems/edit/{ado_id}"

        lines.append(
            f"ADO: <{url}|{ado_id}> | {title} ({state}) | Assigned to: *{assignee}*"
        )

    message = "\n".join(lines)
    print("Sending to Google Chat...")
    send_gchat(message)
    print("✅ Message sent successfully!")
    print("\n── Preview ──────────────────────────────────────────────")
    print(message)

if __name__ == "__main__":
    main()
