
import argparse
import json

from pathlib import Path


parser = argparse.ArgumentParser(
    description="Replay recorded TicketPilot evaluation results."
)

parser.add_argument(
    "ticket_id",
    choices=["T012", "T013", "T014", "T015"]
)

args = parser.parse_args()

report_path = (
    Path(__file__).resolve().parent
    / "evaluations"
    / "rag_v1.json"
)

report = json.loads(
    report_path.read_text(encoding="utf-8")
)

ticket = next(
    item
    for item in report["evaluations"]
    if item["ticket_id"] == args.ticket_id
)

print("=" * 65)
print("TICKETPILOT | AGENTIC RAG")
print("Recorded evaluation:", report["version"])
print("=" * 65)

print(f"\nTicket: {ticket['ticket_id']}")
print(f"Subject: {ticket['subject']}")
print(f"Status: {ticket['status']}")

print("\nTOOLS EXECUTED")

for entry in ticket["tool_history"]:
    print(f"  {entry['tool']} [{entry['status']}]")

print("\nRETRIEVED POLICY SOURCES")

for source in ticket["retrieved_sources"]:
    print(f"  - {source}")

print("\nDRAFTED REPLY")
print(ticket["reply"])

print("\nPOLICY GROUNDING")
print(f"Status: {ticket['actual_policy_status']}")

for citation in ticket["policy_sources"]:
    print(f"\nSource: {citation['source']}")
    print(f"Chunk: {citation['chunk_id']}")
    print(f"Evidence: {citation['evidence']}")

if not ticket["policy_sources"]:
    print("No supporting policy citations.")

print("\n" + "=" * 65)

print(
    "AUTOMATED RESULT:",
    "PASS" if ticket["rag_pass"] else "FAIL"
)

print("=" * 65)
