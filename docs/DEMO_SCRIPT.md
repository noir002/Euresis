# Demo script

An 8-step walkthrough of the full report → match → claim → verify → approve → handover → receipt
flow, using only the accounts and data `python manage.py seed_demo` already creates — no new report
needs to be filed first. Run `python manage.py seed_demo --reset` right before you start if you've
already walked through this once (completing the handover in step 6 uses up the seeded claim).

All demo accounts use the password `Demo@1234`. Log out between steps with the **Logout** button in
the top-right.

## 1. Browse the public board (no login)

Open `/board/`. This is what anyone — a stranger who hasn't registered — can see: found items with
their category, location, a short description, and a photo, but no finder identity, no hidden
verification questions, and nothing about items that have already been handed back or disposed of.
Open any item's detail page and confirm there's no way to see who reported it.

## 2. Log in as a student and check notifications

Log in as **student1@lpu.in**. The navbar bell already shows unread notifications — seed data
includes four "possible match" alerts. Open `/dashboard/`: the "My lost reports" panel shows each
lost report's live match count, e.g. **White iPhone (EUR-0003) — Matches 1**.

## 3. Review the match and the standing claim

Click **Matches** on the White iPhone. You'll see the suggested found item ("White phone found near
Block 32") with its match score. Click through to claim it (**This could be mine → Claim**) — seed
data already has a claim from this account sitting at **PASSED** (it passed hidden-detail
verification when it was seeded), so instead of a verification form you'll land on the claim-status
page: *"awaiting Security's review."* This is the same page a real claimant sees after answering the
hidden questions correctly.

## 4. Switch to Security and review the queue

Log out, log back in as **security@lpu.in**, and open `/security/` — the Security dashboard. It
shows pending claims, locked claims, items in custody, handovers completed today, and items nearing
their disposal deadline, each linking to the page that explains it. Open **Claims review**: you'll
see two claims awaiting a decision, including Student One's claim on the phone from step 3.

## 5. Approve the claim

Click **Approve** on Student One's claim (confirm the dialog). This atomically rejects any other
claim on the same item, notifies the claimant by email and in-app, and logs the decision to the
activity log. The item moves to `CLAIM_PENDING`.

## 6. Complete the OTP handover

Open **Handover** in the Security nav — the claim you just approved is now waiting there. Open it
and click **Send OTP to claimant**. In development the email is printed to the console (the terminal
running `runserver`) instead of actually being sent — copy the 6-digit code from there. Enter the
code, tick **Student/staff ID verified**, upload any photo as the proof photo, and click **Complete
handover** (confirm the dialog). The item is now `HANDED_OVER`, the claim is `COMPLETED`, and Student
One's original lost report is `RESOLVED`.

## 7. View the receipt

You're redirected to a printable handover receipt — item code, claimant, officer, timestamp, and the
proof photo. This is also reachable later from the handover list. Try **Print receipt** to see the
print-only layout (no navbar/footer).

## 8. Check the numbers moved

Open `/reports/` (as Security, you see the reduced view; log in as **admin@lpu.in** for the full
one). The "Handed over / total found" ratio and the category/location charts now reflect the
handover you just completed. Back on `/security/`, the pending-claims count has dropped by one.
Log back in as **student1@lpu.in** and check `/notifications/` — there's a new "item returned"
notification waiting.

---

**Other seeded scenarios worth poking at**, without needing a reset:
- **staff1@lpu.in**'s and **student2@lpu.in**'s own claims, reports, and notifications.
- The second pending claim in Security's claims-review queue (on the keys, EUR-0015) — try
  **Reject** instead, and see the claimant get a rejection notice.
- `/security/inventory/` — one item (the bottle, EUR-0012) already shows an amber "days left" badge
  from being seeded close to its retention deadline; `/security/disposal/` is empty until
  `python manage.py age_items` (or the Administrator's "Run ageing now" button on `/reports/`) moves
  something there.
