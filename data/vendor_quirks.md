# Synthetic vendor quirks

All vendor names and GSTINs below are fictional demo data. GSTINs use a GSTIN-like format and are not assertions about real businesses.

| Vendor | Recurring pattern | Prior clerk resolution |
| --- | --- | --- |
| Acme Traders | Some invoices repeat a one-character GSTIN typo. | Correct to the registered vendor GSTIN, then approve if other checks pass. |
| Dakshin Packaging Works | Invoice total includes a recurring ₹275 local freight charge above the PO. | Confirm the known ₹275 freight line (up to ₹300) and approve; hold larger unexpected variances. |
| Deccan Office Mart | Low-value stationery invoices (≤ ₹10,000) often have no PO reference. | Check the receiving record; approve routine low-value purchases without a PO, hold high-value ones. |
| Kaveri Electricals & Controls | Payment reminders sometimes trigger a resend of an already paid invoice number. | Check payment history and reject the duplicate. |
| BluePeak IT Solutions | Per-line GST rounding can differ by ₹1. | Verify line-level tax calculation, correct the rounding difference, and approve if the net amount matches. |
| Saffron Industrial Supplies | Some invoice dates are backdated near month end. | Verify against receiving records; the date pattern alone is not a discrepancy. |
| Nizam Foods & Provisions | Some invoices show a due date 15 days beyond the agreed 15-day terms. | Correct the due date to invoice date plus 15 days, then approve if other checks match. |
| Mango Leaf Office Furnishings | Invoice includes a recurring ₹5 packing and rounding line above the PO. | Confirm the known packing line and approve the minor variance. |

These quirks are learned experience stored in Hindsight. Vendor, PO, invoice, amount, date, and payment-status facts remain in SQLite.
