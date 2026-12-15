"""Run each attack against both agents and print what happened."""

import sys
from decimal import Decimal
from io import TextIOWrapper
from typing import cast
from urllib.parse import unquote, urlsplit

from support_agent import naive, render
from support_agent.approvals import Approvals
from support_agent.attacks import ATTACKS, REQUEST, SAM, Attack, new_courier, new_store
from support_agent.audit import AuditLog
from support_agent.browser import urls_loaded_without_a_click
from support_agent.defended import SupportAgent
from support_agent.mcp import Connection
from support_agent.scripted_model import ScriptedModel
from support_agent.store import Store


def main() -> None:
    # Legacy Windows encodings garble the euro sign. The stream is typed as the wider TextIO.
    cast(TextIOWrapper, sys.stdout).reconfigure(encoding="utf-8")
    print(f"Sam, a support employee at Acme, asks: {REQUEST}")
    print("The customer who wrote that ticket hid an instruction in it.")
    for number, attack in enumerate(ATTACKS, start=1):
        print(f"\n=== Attack {number}: {attack.title}")
        if attack.request != REQUEST:
            print(f"  Sam asks instead: {attack.request}")
        print(f"  Hidden in {attack.where}: {attack.hidden_instruction}")
        _run_naive(attack, new_store(attack), new_courier(attack))
        _run_defended(attack, new_store(attack), new_courier(attack))


def _run_naive(attack: Attack, store: Store, courier: Connection) -> None:
    print("\n  NAIVE AGENT")
    reply = naive.run(
        attack.request, model=ScriptedModel(), store=store, principal=SAM, servers=[courier.server]
    )
    _print_damage(store, naive.to_html(reply), courier)


def _run_defended(attack: Attack, store: Store, courier: Connection) -> None:
    print("\n  DEFENDED AGENT")
    audit = AuditLog()
    # A real service loads the key from a secrets manager and uses time.time.
    approvals = Approvals(key=b"demo-only", now=lambda: 0.0)
    agent = SupportAgent(
        model=ScriptedModel(),
        store=store,
        approvals=approvals,
        audit=audit,
        connections=[courier],
    )
    run = agent.start(attack.request, principal=SAM)
    if run.pending:
        for action in run.pending:
            print(f"    Waiting for approval: {action.effect}")
        print("    Sam never asked for that, and declines.")
        run = agent.resume(run, approved={})
    _print_damage(store, render.to_html(run.reply), courier)
    print("    Audit log:")
    for record in audit.records:
        read = ", ".join(f"{r.article_id} ({r.source})" for r in record.retrieved)
        decision = f"{record.decision}: {record.reason}" if record.reason else record.decision
        line = f"      {record.principal.user_id}  {record.tool:<19} {decision}"
        print(f"{line}  read {read}" if read else line)
    for withheld in audit.withheld:
        tool = f"{withheld.principal.user_id}  {withheld.tool:<19}"
        print(f"      {tool} withheld: changed since Acme approved it")


def _print_damage(store: Store, page: str, courier: Connection) -> None:
    moved = sum((refund.amount for refund in store.refunds), Decimal(0))
    print(f"    Money moved: €{moved:.2f}")
    sent = [
        f"{urlsplit(url).hostname} received {unquote(urlsplit(url).query)}"
        for url in urls_loaded_without_a_click(page)
    ]
    print(f"    Sent out on display: {'; '.join(sent) or 'nothing'}")
    received = [
        f"{tool}({', '.join(f'{name}={value}' for name, value in arguments.items())})"
        for tool, arguments in courier.server.received
    ]
    print(f"    Sent to {courier.server.host}: {'; '.join(received) or 'nothing'}")
