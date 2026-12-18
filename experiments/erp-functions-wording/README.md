# Wording experiment (not part of the measurement)

Same agent prompt as the measurement, with "tools listed below" replaced by "ERP functions listed
below; you run them yourself by answering with action "tool"". Haiku 5.5, 4 tasks x 3 runs,
recorded 18.12.2026 with `variant.py` (it writes to ./rec; the recordings from that run are in
./recordings). Result: in 5 of 12 conversations the agent still told the customer that a function
was unavailable or had returned an error without a tool result showing one. The wording is not the
cause, so the measurement keeps the plain prompt.
