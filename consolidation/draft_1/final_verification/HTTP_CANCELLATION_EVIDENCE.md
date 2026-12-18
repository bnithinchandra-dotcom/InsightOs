# HTTP cancellation evidence

## Live synchronous request disconnect

A newly registered verification account submitted an authenticated Everyday Chat request over a raw HTTP socket. The client sent the complete request and forcibly closed the socket one second later. Deterministic workflow ID `9d21f409af1151f2cb4c90a6dbb1a8bb` was polled in the isolated PostgreSQL database. About ten seconds after disconnect, it was `completed` with `error_code` null and one assistant message. No successful response could have been delivered to the closed socket. The backend's synchronous graph/provider work continued and persisted its result. This directly demonstrates that HTTP disconnect does not currently propagate cancellation through the durable synchronous request path.

PostgreSQL timestamps (UTC): started `2026-12-18 09:25:20.857213`, completed `2026-12-18 09:25:31.310255`.

The workflow remains durably owned and completed; replay can use its existing identity rather than repeating model work. The existing PostgreSQL replay integration tests passed, but a live replay of this disconnected request was not run because the short-lived verification client did not retain its generated credentials. Deterministic engine, preprocessing, and final-persistence disconnects were not exercised. No claim is made that a running synchronous operation can be preempted safely.

## Source and test distinction

The separate streaming API has cancellation and provider-close tests in `test_agent_streaming_integration.py`; those passed in the previous focused regression. They are not proof that the durable synchronous HTTP route cancels on disconnect. The shared deadline still bounds that route and its final persistence, while immediate disconnect cancellation remains an acceptance defect/limitation. A safe production correction would require explicit request cancellation ownership and reconciliation for operations that may have produced side effects; simply cancelling a Python thread would be unsafe.
