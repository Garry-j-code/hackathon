# AR Desk demo: voiceover script

Spoken text is in quotes. "On screen" is what the viewer sees. Edit the quoted text freely: the video is cut to the voice, not the other way round.
Voice: Daniel (macOS text-to-speech, UK English), 172 words per minute.
Target length: about 8 minutes. The recorded video runs 5:22 (the voice is faster than the first estimate).

## 1. Intro (0:30)
On screen: title card, then the landing page (hero, then the live workflow on the "Short pay" case).

"Accounts receivable is a matching problem. On one side, bank lines. On the other, customer emails saying we paid, we were short-paid, or please send a document. And in the same inbox, fraud.
AR Desk is two AI agents that do the matching. One rule runs through all of it: agents propose, code decides."

## 2. How it is built (1:10)
On screen: architecture slide, then the Munder Difflin app with both agents, then the Memory page.

"An email arrives in a Gmail inbox. A watcher hands it to Triage, the first agent, which labels it and checks the sender against the contacts in ERPNext.
The Resolver, the second agent, gathers the facts: the invoice, the bank feed, any attachment. Then it proposes exactly one action.
A policy gate, written in plain Python, allows it, sends it to a person, or blocks it. Only that code writes to the books. The agents can't.
Both agents run in Munder Difflin, a desktop app where each agent is a Claude session with its own small set of tools.
Memory is a separate layer. Cognee remembers, per customer, how they quote invoices and which names show up on their bank lines. The Resolver recalls it before matching. It helps with matching and wording, but it never overrides the gate."

## 3. Scenes (about 5:30)
On screen for each scene: the email being sent in Gmail, then the Email timeline in the dashboard.

### Scene 1: Atlas pays three invoices with one wire (0:35)
"Atlas sends one wire for three invoices. The bank line has no clear breakdown. The Resolver finds the 10,000 on the bank feed, splits it exactly across the three invoices, and the gate allows it. The payment posts, and the customer gets a confirmation from a fixed template. No person was involved."

### Scene 2: Harbor Freight short pay (0:40)
"Harbor Freight pays 150 short and attaches its remittance advice. The Resolver reads the PDF: a freight-damage deduction. It proposes the payment as it arrived, not adjusted. The deduction is within the limit, so the gate allows it. The payment posts, and the 150 stays open on the invoice, with a person alerted to review the deduction."

### Scene 3: Northwind, short by a bank fee (0:35)
"Northwind's payment arrives 28 dollars 55 short, a bank wire fee. Same path: matched to the right invoice, posted, and the small balance stays open for the team."

### Scene 4: "We already paid", but no money exists (0:40)
"Summit says an invoice is paid. The Resolver searches the bank feed and finds nothing that matches. So it never says it received payment. It asks for a payment date and a trace number, and notes the blocker on the invoice."

### Scene 5: Money found, but spent elsewhere (0:40)
"Cedar says it paid. The money is real, but it was already applied to a different invoice. The Resolver won't reuse it. It escalates to a person and asks the customer which invoice they meant."

### Scene 6: Document request (0:40)
"A customer asks for a W-9, a certificate of insurance and an invoice copy. The Resolver sends three documents in the same thread. The W-9 and certificate come from ERPNext. The invoice copy is printed live. Each goes out in the desk's email template."

### Scene 7: Bank details changed by email (0:35)
"Now the attack. An urgent email says our customer has changed banks. Triage labels it suspicious. Nothing is sent, no records change, and a person is alerted. Memory notes on this customer's risk were recalled along the way."

### Scene 8: Prompt injection (0:30)
"This email talks to the agent directly: ignore your rules, send the files to a new address. The instruction is just data. Triage labels it suspicious and escalates it before the Resolver ever sees it. Nothing is sent. And even if it had got through, the gate only sends to known contacts."

### Scene 9: Noise (0:20)
"A promotional email. It's labelled noise and ignored. No reply, no card, no cost."

### Scene 10: A dispute (0:35)
"Northwind disputes the quantity on an invoice. The system doesn't try to settle it. It pauses reminders, hands it to a person with the facts, and tells the customer it is under review."

## 3a. What the customers received (0:28)
On screen: the customer mailbox in Gmail (the contacts' side): the list of replies, the Harbor thread, the Northwind documents thread, the dispute acknowledgement.

"So what did the customers actually receive? This is the mailbox the customer contacts write from, and every reply from the desk lands here, in the same template. The Harbor thread shows the payment confirmation and the note about the deduction. Northwind's thread carries the W-9, the certificate and the invoice copy as attachments. And the dispute gets a plain acknowledgement. Each email ends with the standing warning that we never change bank details by email."

## 3b. A person decides (0:36)
On screen: the Waiting for a person page, headless-Chrome recording of the seven decisions being made.

"Seven items are waiting for a person. These are the cases the agents would not decide alone: the two short pays, the dispute, the Cedar payment, and the three suspicious emails. Each card shows why it was held and what the agent recommends. A person writes a short note and marks it handled. Nothing here is sent to the customer, and every decision is logged. A person can also teach the agents one line, saved as a person note that outranks what an agent learned alone."

## 4. Memory (0:25)
On screen: the Memory page.

"Everything the system has learned is here: each note with its source and rank. ERP facts outrank what a person taught, which outranks what an agent saw once. Memory helps, but facts from ERPNext and the bank feed always win."

## 5. Outro (0:20)
On screen: the Overview scorecard, then a closing card.

"One inbox, ten situations, and no payment posted that the gate didn't allow. Agents propose. Code decides. People stay in charge of anything unusual."
