# Security

## Authentication

Authentication is enabled by default since version 2.0. Clients authenticate with API tokens sent in the `Authorization: Bearer` header. Tokens are created with `tw token create` and are shown exactly once; the server stores only a salted hash, so a lost token cannot be recovered and must be replaced.

Tokens can be given an expiry. If none is specified, a token is valid for 90 days. Tokens intended for long-running agents can be created with `--no-expiry`, but this is discouraged.

## Roles

Access is controlled per database through three built-in roles. A `reader` can run queries. A `writer` can write points and run queries. An `admin` can additionally manage retention policies, downsampling rules, snapshots and other tokens. There is one cluster-wide role, `superadmin`, which is required for creating databases and for adding or removing cluster nodes.

## Encryption in transit

TLS is configured in the `[tls]` section of the configuration file with a certificate and a private key. When TLS is enabled, plain HTTP requests are refused rather than redirected. Communication between cluster nodes on port 8429 uses mutual TLS, and each node must present a certificate signed by the cluster's own certificate authority.

## Encryption at rest

Segments and the write-ahead log can be encrypted with AES-256-GCM. The data key is wrapped by a master key that is supplied either from a file or from an external key management service. Encryption at rest adds about 5 percent CPU overhead during ingestion. It cannot be turned on for an existing database; data must be exported and written into a new, encrypted database.

## Audit log

Administrative actions, failed logins and token creation are recorded in an audit log at `/var/log/tidewater/audit.log`. Queries are not audited unless `audit.log_queries` is set to true.

## Rate limiting

After 10 failed authentication attempts from one IP address within a minute, further attempts from that address are blocked for 15 minutes.
