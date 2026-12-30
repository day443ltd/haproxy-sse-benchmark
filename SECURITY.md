# Reporting security issues

For an issue in this benchmark, use **Security → Report a vulnerability** on GitHub if available. Otherwise, open an issue asking for a private contact channel. Keep sensitive details, credentials and raw machine logs out of public issues.

For an issue in HAProxy itself, follow the [upstream reporting instructions](https://github.com/haproxy/haproxy/blob/master/doc/security.txt).

## Running the experiment

Use a disposable Linux environment as an ordinary user. The historical HAProxy versions are for this experiment only. Keep the listeners on loopback, use synthetic data and review local logs before sharing. Use a clean checkout on a trusted filesystem. Source checksums verify the downloads, not an existing build directory.
