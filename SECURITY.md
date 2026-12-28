# Security policy

LoanLoop is a demonstration project with synthetic data, but its security model is the point of it, so reports are welcome.

## Supported versions

Only the latest commit on `main` is maintained.

## Reporting a vulnerability

Please do not put exploit details in a public issue.

1. If the repository's [Security tab](https://github.com/VeerbhadraMahant/loanloop/security) shows **Report a vulnerability**, use it.
2. Otherwise, open an issue titled "Security contact request" with no details, and a maintainer will arrange a private channel.

Include what you did, what happened, the commit you tested, and the impact you think it has. Test against your own local copy, not the hosted demo, and never use real customer data.

## In scope

- Reaching an action or data above the caller's verification tier
- One customer reading or changing another customer's data
- Full account numbers, loan numbers, customer IDs or contact details in an API response, log or dashboard
- A detected password, PIN, OTP, CVV or card number being stored, logged or passed to the LLM
- Getting around the staff role checks, the read-back step or the verification limits
- Prompt injection that leads to any of the above

## Known and accepted

- With `DEMO_OPEN_PANELS=true` (the default), anyone can open any demo panel without signing in. This is deliberate for the synthetic demo. Set it to `false` for anything else.
- Speech is transcribed by a hosted provider before LoanLoop can scan it, so a spoken secret reaches that provider.
- The other limits listed in the [README](README.md#limitations).
