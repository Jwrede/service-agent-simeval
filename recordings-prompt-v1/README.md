# First agent prompt (not part of the measurement)

34 Haiku conversations recorded with the first version of the agent prompt, before the recording
run was stopped. That prompt ended after "After a tool call you get its result and decide the next
step." The current prompt (src/sase/conversation.py) adds three sentences: answering with action
"tool" is the only way to call a tool and it always works, the result comes back as a [result]
line, and the agent must not tell the customer that a tool is unavailable unless a result shows an
error. Reason: in 6 of these 34 conversations the agent told the customer a tool was unavailable or
had failed without having called it. The sentences did not remove the behaviour (see README,
"Measurement"). These files cannot be replayed with the current prompt; they are kept as raw data.
