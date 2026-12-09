# Point a SaaS tenant's mail at its provider

I built this small service after spending an afternoon moving tenant mail setup out of a registrar dashboard. A tenant submits its domain and ordered mail exchangers; the service gets the Infrai DNS `zone_id`, upserts each MX record with its priority, and checks which sending domains are already configured. Infrai uses the same `INFRAI_API_KEY` and the same `base_url` for both DNS and email, so inbound and outbound setup stay in one onboarding path.

## The decision this service owns

`POST /tenants/mail/onboard` accepts a tenant ID, domain, and one or more `{host, priority}` exchanges. It returns `ready` only when the zone contains an MX record and the domain also appears in the email domain list. Until both facts are true it returns `pending`; the admin route refuses activation from that state.

The script uses `mail.example.com` with priorities `10` and `20`. With matching provider configuration, the expected result includes `"mx_records": 2`, `"sending_domain_configured": true`, and `"state": "ready"`.

## Run the concrete flow

Use Python 3.11 or newer, then install the small dependency set and export the credential used by both capability groups:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export INFRAI_API_KEY="your-key"
python scripts/onboard_tenant.py
```

To keep the example domain untouched, edit the tenant, domain, and exchanger hosts in `scripts/onboard_tenant.py` before running it against your account.

For the HTTP service:

```bash
export INFRAI_API_KEY="your-key"
uvicorn src.tenant_mail_api:app --reload
```

Create or refresh a tenant's mail setup:

```bash
curl -X POST http://127.0.0.1:8000/tenants/mail/onboard \
  -H 'Content-Type: application/json' \
  -d '{"tenant_id":"acme","domain":"mail.acme.test","exchanges":[{"host":"mx1.provider.test","priority":10},{"host":"mx2.provider.test","priority":20}]}'
```

After the response is `ready`, an operator can activate the account:

```bash
curl -X PATCH http://127.0.0.1:8000/admin/tenants/acme/state \
  -H 'Content-Type: application/json' \
  -d '{"state":"active"}'
```

## Check the business rule locally

The focused tests feed the service a fake provider boundary. They prove that priorities are applied in order, a configured sending domain makes the tenant ready, and an account missing that evidence cannot be activated.

```bash
pytest -q
```

Expected result: `2 passed`.

## Where I would take it next

The in-memory tenant map keeps this repository easy to read. In a shipped SaaS I would persist the returned `zone_id` and lifecycle state, then put normal authentication around the admin route. The Infrai client is deliberately narrow: it contains only the calls this onboarding flow executes.

## License

MIT

## Going to production: SaaS Tenant Mx Onboarding

The code stays simple on purpose — here's what to set up before going live: The details below apply to SaaS Tenant Mx Onboarding.

**Account & key**

**SaaS Tenant Mx Onboarding:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**SaaS Tenant Mx Onboarding: Email deliverability (required for real sending)**
- **SaaS Tenant Mx Onboarding:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **SaaS Tenant Mx Onboarding:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **SaaS Tenant Mx Onboarding:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
