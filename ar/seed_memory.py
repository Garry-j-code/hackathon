"""Give each ERPNext customer a starting memory: facts from ERPNext itself (source erp, the highest rank).

Run after the ERPNext seed, with MongoDB up:  python -m ar.seed_memory
For each customer it records how many AP contacts are on file and the payer names its bank lines use.
Running it again changes nothing unless ERPNext changed (an identical note is not stored twice).
Waits for Cognee to take the notes in (a minute or two) so the agents can recall them straight away.
"""

import time

from . import memory
from .erp import Erp


def facts(erp: Erp) -> list[tuple[str, str, str]]:
    """(customer, topic, text) for every customer, from ERPNext only."""
    contacts = erp.contacts_on_file()
    out = []
    for c in erp.customers():
        name = c["name"]
        n = sum(1 for cust in contacts.values() if cust == name)
        text = f"{n} accounts payable contact{'s' if n != 1 else ''} on file in ERPNext"
        if c["payer_aliases"]:
            text += "; its bank lines show the payer as " + " or ".join(f"'{a}'" for a in c["payer_aliases"])
        out.append((name, "contacts", text))
    return out


def main() -> None:
    memory.BACKGROUND = False  # sync each customer before moving on
    for customer, topic, text in facts(Erp()):
        started = time.time()
        note = memory.record(customer, topic, text, "erp", by="seed")
        print(f"{customer}: {note['id']} {note['status']} ({time.time() - started:.0f}s)  {text}")


if __name__ == "__main__":
    main()
