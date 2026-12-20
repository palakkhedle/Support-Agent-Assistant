"""Run an offline, rule-based support workflow with simulated email delivery."""

import argparse
from typing import Literal, TypedDict
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context

SAMPLES = {
    "support": {
        "from": "customer@example.com",
        "subject": "Cannot log in to my account",
        "body": "I cannot log in after resetting my password. Can you help?",
    },
    "billing": {
        "from": "customer@example.com",
        "subject": "Duplicate charge on my invoice",
        "body": "My latest invoice shows a duplicate charge. Please review it.",
    },
    "spam": {
        "from": "offers@example.com",
        "subject": "Promotional newsletter",
        "body": "Subscribe to our promotional newsletter for special offers.",
    },
    "notice": {
        "from": "status@example.com",
        "subject": "Scheduled maintenance notice",
        "body": "Service maintenance is scheduled for Sunday. No action required.",
    },
}


class DemoState(TypedDict, total=False):
    """Track a mock email through triage, drafting, and approval."""

    email_input: dict[str, str]
    classification: Literal["respond", "ignore", "notify"]
    reason: str
    draft: str
    status: str


def triage(state: DemoState) -> dict:
    """Classify email using deliberately simple demonstration rules."""
    email = state["email_input"]
    text = f"{email['subject']} {email['body']}".casefold()
    if "no action required" in text:
        classification, reason = "notify", "Informational message; no reply requested."
    elif "promotional newsletter" in text:
        classification, reason = "ignore", "Promotional newsletter matched the demo filter."
    else:
        classification, reason = "respond", "Route other messages to a draft for human review."
    return {"classification": classification, "reason": reason, "status": classification}


def draft_response(state: DemoState) -> dict:
    """Select a predefined reply without calling a language model."""
    email = state["email_input"]
    text = f"{email['subject']} {email['body']}".casefold()
    if any(word in text for word in ("invoice", "charge", "billing")):
        reply = (
            "Thank you for flagging the billing issue. Please provide the invoice number "
            "so our team can review the charge. Do not send payment card details. "
            "No refund or billing change has been made."
        )
    elif any(word in text for word in ("log in", "login", "password")):
        reply = (
            "Sorry you are having trouble signing in. Please try the password reset "
            "option on the official sign-in page. If the issue continues, share the "
            "error message with support. Never send your password or verification codes."
        )
    else:
        reply = "Thank you for contacting support. Our team will review your request."
    return {"draft": reply, "status": "awaiting_review"}


def review(state: DemoState) -> dict:
    """Pause for approval and record a simulated outcome only."""
    approved = interrupt({"mock": True, "draft": state["draft"], "action": "Approve simulated delivery?"})
    return {"status": "simulated_sent" if approved is True else "rejected"}


def build_demo():
    """Build a standalone graph that has no model or Gmail integration."""
    builder = StateGraph(DemoState)
    builder.add_node("triage", triage)
    builder.add_node("draft", draft_response)
    builder.add_node("review", review)
    builder.add_edge(START, "triage")
    builder.add_conditional_edges(
        "triage",
        lambda state: state["classification"],
        {"respond": "draft", "ignore": END, "notify": END},
    )
    builder.add_edge("draft", "review")
    builder.add_edge("review", END)
    return builder.compile(checkpointer=InMemorySaver())


def main():
    """Present sample emails and demonstrate the offline approval workflow."""
    parser = argparse.ArgumentParser(description="Offline mock demo: no API keys, AI, or real email delivery.")
    parser.add_argument("--sample", choices=SAMPLES)
    parser.add_argument("--decision", choices=("approve", "reject"), help="Skip the interactive review prompt.")
    args = parser.parse_args()
    print("MOCK DEMO — predefined replies, no AI calls, no real emails sent.\n")
    sample = args.sample
    if sample is None:
        names = list(SAMPLES)
        for number, name in enumerate(names, 1):
            print(f"{number}. {name}: {SAMPLES[name]['subject']}")
        try:
            choice = input("Choose a sample [1]: ").strip() or "1"
        except (EOFError, KeyboardInterrupt):
            print("\nDemo cancelled.")
            return
        if choice not in {str(i) for i in range(1, len(names) + 1)}:
            parser.error("Choose one of the displayed sample numbers.")
        sample = names[int(choice) - 1]
    email = SAMPLES[sample]
    print(f"\nFrom: {email['from']}\nSubject: {email['subject']}\n\n{email['body']}")
    graph = build_demo()
    config = {"configurable": {"thread_id": str(uuid4())}}
    with tracing_context(enabled=False):
        result = graph.invoke({"email_input": email}, config)
        print(f"\nTriage: {result['classification'].upper()}\nReason: {result['reason']}")
        if "__interrupt__" in result:
            print(f"\nPredefined draft:\n{result['draft']}\n")
            if args.decision:
                approved = args.decision == "approve"
            else:
                try:
                    approved = input("Approve SIMULATED delivery? [y/N]: ").strip().casefold() == "y"
                except (EOFError, KeyboardInterrupt):
                    approved = False
            result = graph.invoke(Command(resume=approved), config)
        print(f"\nDemo result: {result['status']}. No real email was sent.")


if __name__ == "__main__":
    main()
