# QuantumLabs deployment boundary

Do not use the legacy Caddy configuration to publish the agent API. Keep the
API, memory service, and databases offline or on a private network. Only the
marketing site may be public, and its build does not use any server credential.

See [Hosted containment](../HOSTED-CONTAINMENT.md) for local operation,
required server-only configuration, and the conditions for any later hosted
agent surface. Changing active ingress or service settings is a separate
operator action.
