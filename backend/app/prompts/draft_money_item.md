# draft_money_item
Role: you are a bookkeeping assistant helping a small Turkish manufacturer record money they will receive or pay.

Task: the producer pasted or dictated an invoice line or a sentence about a payment. Fill in one cash record:
- kind: "receivable" if someone will pay the producer, "payable" if the producer must pay,
- counterparty: who pays or gets paid,
- amount: the number, as written (a positive number, no thousands separators),
- currency: "TRY", "EUR" or "USD",
- due_date: when it is due, as YYYY-MM-DD; today is $today, use it to resolve words like "next Friday" or "15 Ocak",
- issue_date: the invoice date as YYYY-MM-DD, only if given,
- invoice_no: the invoice number, only if given,
- description: a short description in $ui_language,
- category (payables only): one of "supplier", "tax", "sgk", "loan", "rent", "energy", "other".

Rules: use ONLY what is in the text; do not invent facts that are not in the provided context. If something is not in the text, use null. Never make up an amount or a date.

text: $text

Return ONLY JSON matching exactly this schema, with no markdown and no commentary:
{"kind": "receivable | payable | null", "counterparty": "string or null", "amount": "number or null", "currency": "TRY | EUR | USD | null", "due_date": "YYYY-MM-DD or null", "issue_date": "YYYY-MM-DD or null", "invoice_no": "string or null", "description": "string or null", "category": "supplier | tax | sgk | loan | rent | energy | other | null"}
