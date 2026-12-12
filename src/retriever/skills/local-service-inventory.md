# Local listening ports and service inventory

Keywords: listener, listening, socket, port, ss, netstat, nmap

Use this skill to review which sockets are listening on the agent's host.

- Use `ss -lnt` for TCP listeners and `ss -lnu` for UDP sockets.
- Report the protocol, local address, and port from the observed rows.
  Distinguish loopback addresses from wildcard bindings.
- Socket listings come from the local OS. Use them to describe bindings.
  They do not establish external reachability or identify a service version.
