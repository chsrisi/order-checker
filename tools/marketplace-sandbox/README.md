# Marketplace sandbox probe (TikTok Shop / Tokopedia)

A throwaway harness for testing the TikTok Shop Partner API (which serves Tokopedia since
2025) against the calls our Shopee sync makes, and for checking whether its orders fit today's
schema. Plan, checklist and findings: [`docs/archive/MARKETPLACE_SANDBOX_SPEC.md`](../../docs/archive/MARKETPLACE_SANDBOX_SPEC.md).

Standard library only (Python 3.12+). It is not backend code: nothing here is imported by the
backend, and it adds no dependency.

| File | What it is |
|---|---|
| `tts_client.py` | Signing (HMAC-SHA256), token calls, one signed `call()`; redacts secrets. |
| `sandbox.py` | The CLI: one command per Shopee call we mirror, plus `raw` and `compat`. |
| `compat.py` | Maps a TikTok order onto the `shopee.*` columns and lists what doesn't fit. |
| `fixtures/order_synthetic.json` | A **synthetic** order for the tests, not a real response. |
| `real_shop.py` | Reads a **real** shop's orders, read-only and masked (below). |
| `test_sandbox.py`, `test_real_shop.py` | Offline tests (signature, redaction, mapping). |

Anything marked `VERIFY` in the code is assumed, not confirmed (spec §4).

## Setup

```bash
cd tools/marketplace-sandbox
cp .env.example .env         # this tool's own file; fill in TTS_APP_KEY, TTS_APP_SECRET
```

`.env` and `out/` are git-ignored. `out/` holds raw responses with buyer names and addresses:
delete it when the session is over, and never paste it into an issue or doc (KNOWN_LIMITATIONS #6
applies to agents: they don't read this `.env` either).

## Use

```bash
python sandbox.py auth-link                                # real shops only (needs TTS_SERVICE_ID)
# Development Shop: use the authorization link from the Development Shop console instead
python sandbox.py token-get --auth-code CODE --write-env   # `code` from the redirect, within 30 min
python sandbox.py shops                                    # copy the cipher into TTS_SHOP_CIPHER
python sandbox.py orders-search --status AWAITING_SHIPMENT --days 7
python sandbox.py orders-search --by update --days 1            # incremental: changed orders
python sandbox.py order-detail --from-file out/<stamp>-orders-search-p0.json
python sandbox.py compat out/<stamp>-order-detail-0.json
python sandbox.py ship PACKAGE_ID --handover DROP_OFF     # ready to ship → processed (Development Shop only)
python sandbox.py label PACKAGE_ID --size A6 --download    # the label PDF into out/ (Development Shop only)
python sandbox.py token-refresh --write-env
python sandbox.py raw GET /some/202309/path --query k=v    # anything else
```

Each call saves its response under `out/` and appends one line (status, time, request id, no
secrets) to `out/calls.jsonl`.
Error responses are saved too, as `<stamp>-<cmd>-error.json`. To record the error codes for a
broken request, put `--bad-sign` (wrong signature) or `--ts-offset SECONDS` (e.g. `-600`) before
the command: `python sandbox.py --bad-sign shops`. Token responses in `out/` hold the tokens
themselves: delete `out/` after the session.

**`!!! UNKNOWN` lines** (stderr; `orders-search`, `order-detail`, `compat`) mark a case no call has
confirmed yet: an unfamiliar platform or status, a bundle, or an id-less stub. (An ordinary
Tokopedia order no longer counts: findings F29.) Don't ignore them: record what they show in the findings (F28).

## A real shop (read-only)

```bash
python3 real_shop.py            # the last 30 days; --days 1-90
```

For MARKETPLACE_DELTA MQ7; the maintainer runs it. Don't point `sandbox.py` at a real shop: it
saves raw orders and can send any request. `real_shop.py` can only list shops and search orders,
writes nothing to disk, and prints only counts, field names, fixed-choice values and formats.

1. In Partner Center the app must be out of development (findings F3; it is published). The
   script needs `seller.order.info` and `seller.authorization.info`. It accepts, but never uses,
   `seller.fulfillment.basic` and `seller.logistics`, and stops at any other permission.
2. Run it, open the link it prints as the shop owner, approve, and paste the whole address you
   land on. Keep that address to yourself; it works for 30 minutes.
3. Read the result before sharing it.
4. Cancel the app in Seller Center when done.

## Shipping and labels: Development Shop only

`ship` (Batch Ship Packages) **books the courier** on a real shop, and a label carries the buyer's
name and address. TikTok has no sandbox host (findings F16), so the only guard is the shop:
`ship`, `label` and every non-GET `raw` refuse to run unless `TTS_SHOP_CIPHER` equals
`TTS_DEV_SHOP_CIPHER`. Set `TTS_DEV_SHOP_CIPHER` **by hand**, to the cipher `shops` prints while
`.env` holds the Development Shop's token; no command writes it. `real_shop.py` never ships or
fetches labels (`ALLOWED_CALLS`). Plan and checklist: `docs/SHIPPING_LABELS_SPEC.md` §4.

Labels and the documents `--download` saves are buyer data: keep them in `out/`, delete `out/`
after the session, and quote only masked shapes in the findings.

## Tests

```bash
uv run --with pytest python -m pytest -q
```
