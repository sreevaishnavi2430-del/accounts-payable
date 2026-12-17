"""Manual integration check for vendor memory (requires a configured Cloud bank)."""

from backend.memory import recall, remember


if __name__ == "__main__":
    vendor_id = "acme-traders"
    remember(
        vendor_id,
        "Vendor Acme Traders invoices often have a GST number mismatch; clerk corrected and approved",
        metadata={"kind": "vendor_quirk", "source": "memory-layer-smoke-test"},
    )
    # This is a separate recall request so it checks persistence across calls.
    memories = recall(vendor_id, "How are GST mismatches on Acme invoices usually resolved?", limit=5)
    for memory in memories:
        print(memory.text)
