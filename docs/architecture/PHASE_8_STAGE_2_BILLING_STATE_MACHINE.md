# Phase 8 Stage 2 — Billing Financial State Machine & Invariant Design

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Financial Systems Architect & Database Engineer  

---

## 1. Executive Summary & Finding F-04 Resolution

During the Phase 8 Stage 1 Independent Audit (Finding F-04), code inspection of `services/billing-service/app/services/refund_service.py#L137-L139` revealed:
```python
net_paid = total_captured - total_refunded_all
if net_paid <= Decimal("0.00"):
    invoice.status = "issued"
elif net_paid < invoice.total_amount:
    invoice.status = "partially_paid"
else:
    invoice.status = "paid"
```
When a payment is 100% refunded, the invoice status currently reverts from `"paid"` to `"issued"`. 

This document analyzes whether this transition is consistent with hospital billing domain logic, formalizes the complete Invoice and Payment lifecycle state machines, defines allowed and rejected transitions, and establishes immutable financial ledger invariants.

---

## 2. Business Domain Analysis: The Dual Nature of Refunds

In healthcare financial accounting, a refund occurs under two fundamentally distinct business contexts:

### Context A: Patient Dispute, Billing Error, or Gateway Chargeback (Service Rendered)
- **Scenario:** The doctor conducted the consultation, but the patient was erroneously double-charged, overbilled, or disputed a credit card fee.
- **Accounting Reality:** The patient still received the medical consultation and legally owes the hospital for the service rendered.
- **State Transition:** Because the captured funds were returned, the patient's net balance is again positive ($100 owed). The invoice **must revert to `"issued"`** (open / unpaid), allowing accounting staff to issue a corrected invoice or request an alternate payment method.
- **Verdict on Current Implementation:** Setting `invoice.status = "issued"` is **financially correct and intentional** for this scenario.

### Context B: Clinical Cancellation / Service Not Rendered
- **Scenario:** An appointment is cancelled by the hospital or doctor prior to the visit, or the patient cancels within the permitted cancellation window.
- **Accounting Reality:** No medical service was rendered. The hospital has no legal claim to payment.
- **State Transition:** The payment is refunded in full, and the invoice **must transition to `"void"`**. Leaving the invoice in `"issued"` status would erroneously demand repayment from the patient for a cancelled service.
- **Target Design:** A dedicated cancellation / void workflow must be triggered when an appointment cancellation event is processed.

---

## 3. Comprehensive State Machine Architecture

### 3.1 Invoice State Machine
```mermaid
stateDiagram-v2
    [*] --> draft: Doctor/Admin creates draft
    draft --> issued: Issued to patient (due date set)
    draft --> void: Discarded before issuance
    issued --> partially_paid: Partial payment captured (net_paid < total)
    issued --> paid: Full payment captured (net_paid >= total)
    issued --> overdue: Due date passed without full payment
    issued --> void: Clinical service cancelled / voided
    overdue --> partially_paid: Partial payment received
    overdue --> paid: Full payment received
    overdue --> void: Written off / cancelled
    partially_paid --> paid: Balance settled in full
    partially_paid --> issued: All partial payments refunded
    paid --> partially_paid: Partial refund disbursed (0 < net_paid < total)
    paid --> issued: 100% refunded (dispute/re-bill context)
    paid --> void: 100% refunded AND appointment cancelled
    void --> [*]
```

### 3.2 Payment State Machine
```mermaid
stateDiagram-v2
    [*] --> pending: Intent registered in DB
    pending --> processing: Dispatched to gateway provider
    processing --> succeeded: Gateway authorization & capture confirmed
    processing --> failed: Gateway declined / insufficient funds
    processing --> requires_reconciliation: Network timeout / gateway state uncertain
    requires_reconciliation --> succeeded: Webhook or reconciliation confirms charge
    requires_reconciliation --> failed: Gateway confirms charge did not occur
    succeeded --> partially_refunded: Partial refund disbursed (refunded < amount)
    partially_refunded --> partially_refunded: Subsequent partial refund
    partially_refunded --> refunded: Cumulative refunds equal payment amount
    succeeded --> refunded: 100% refund disbursed
    failed --> [*]
    refunded --> [*]
```

---

## 4. State Transition Rules Matrix

### 4.1 Invoice Status Transitions
| From Status | To Status | Trigger Event | Allowed? | Authorization Role | Accounting Invariant |
|---|---|---|:---:|---|---|
| `draft` | `issued` | Invoice finalized & dispatched | **YES** | Doctor, Receptionist, Admin | Total amount locked; due date assigned |
| `draft` | `void` | Draft discarded | **YES** | Doctor, Admin | Zero ledger impact |
| `issued` | `partially_paid` | Partial payment captured | **YES** | System, Admin | $0 < \text{net\_paid} < \text{total\_amount}$ |
| `issued` | `paid` | Full payment captured | **YES** | System, Admin | $\text{net\_paid} \ge \text{total\_amount}$ |
| `issued` | `overdue` | Scheduled clock passes `due_at` | **YES** | Background Scheduler | Unpaid balance remains |
| `issued` | `void` | Appointment cancelled / waived | **YES** | Admin, Receptionist | $\text{net\_paid} = 0$; balance extinguished |
| `paid` | `partially_refunded` | Partial refund processed | **YES** | Admin ONLY | $0 < \text{net\_paid} < \text{total\_amount}$ |
| `paid` | `issued` | Full refund (re-bill context) | **YES** | Admin ONLY | $\text{net\_paid} = 0$; re-billing active |
| `paid` | `void` | Full refund + service cancelled | **YES** | Admin ONLY | $\text{net\_paid} = 0$; invoice voided |
| `void` | *Any* | Attempt to modify void invoice | **NO** | None | **FORBIDDEN: Void state is terminal** |

### 4.2 Payment Status Transitions
| From Status | To Status | Allowed? | Required Invariant |
|---|---|:---:|---|
| `pending` | `processing` | **YES** | Provider call dispatched |
| `processing` | `succeeded` | **YES** | Provider confirms capture; generates immutable `Transaction(charge)` |
| `processing` | `failed` | **YES** | Provider declines; generates `OutboxEvent(billing.payment.failed)` |
| `processing` | `requires_reconciliation` | **YES** | Network exception; manual or polling reconciliation required |
| `succeeded` | `partially_refunded` | **YES** | $\sum \text{Refunds} < \text{Payment.amount}$ |
| `succeeded` | `refunded` | **YES** | $\sum \text{Refunds} = \text{Payment.amount}$ |
| `partially_refunded` | `refunded` | **YES** | Final refund exhausts remaining refundable balance |
| *Any* | Deleted | **NO** | **FORBIDDEN: Physical deletion of payments is prohibited** |

---

## 5. Financial Ledger Immutability & Audit Invariants

MediConnect Billing enforces single-entry financial accounting invariants:
1. **Immutable Ledger Entries:** The `transactions` table is append-only. No `UPDATE` or `DELETE` statements are ever executed against `transactions`.
2. **Double-Disbursement Prevention:** All refund operations acquire exclusive index row locks on the parent payment:
   ```sql
   SELECT * FROM payments WHERE id = ? FOR UPDATE;
   ```
3. **Mathematical Balance Invariant:**
   $$\sum_{r \in \text{Refunds}} \text{amount}_r \le \text{Payment.amount}$$
4. **Zero-Sum Ledger Balance Invariant:**
   For any invoice $I$:
   $$\text{Net Paid} = \sum_{p \in \text{Payments}_{succ}} \text{amount}_p - \sum_{r \in \text{Refunds}_{succ}} \text{amount}_r$$
   - If $\text{Net Paid} = 0$ and service rendered $\implies \text{status} = \text{"issued"}$
   - If $\text{Net Paid} = 0$ and service cancelled $\implies \text{status} = \text{"void"}$
   - If $0 < \text{Net Paid} < \text{Total} \implies \text{status} = \text{"partially\_paid"}$
   - If $\text{Net Paid} \ge \text{Total} \implies \text{status} = \text{"paid"}$

---

## 6. Implementation Guidance for Stage 2 Migration

To support both Context A (dispute re-billing) and Context B (clinical cancellation) without altering existing working endpoints:
1. Introduce a dedicated API endpoint: `POST /api/v1/invoices/{id}/void`.
2. When an `appointment.cancelled` event is consumed by Billing Service, check if payments exist:
   - If no payments: immediately transition invoice to `"void"`.
   - If payments exist: dispatch automatic refund of captured amount via `RefundService`, then transition invoice to `"void"`.
3. Preserve the existing `net_paid <= 0 -> "issued"` logic in `RefundService.process_refund()` for manual admin dispute refunds where no appointment cancellation occurred.

