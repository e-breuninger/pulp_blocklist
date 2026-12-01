# pulp_blocklist

A [Pulp](https://pulpproject.org/) plugin that refuses downloads of listed packages
across Python, npm, Maven and container distributions. The list is a plain text file,
re-read on change, so a mounted Kubernetes ConfigMap applies without restarts.

```text
pypi   requests                              <2.32.0              # CVE-2024-35195
maven  org.apache.logging.log4j:log4j-core   [2.0-beta9,2.17.1)   # Log4Shell
```

- [Documentation](docs/index.md): file format, deployment, limitations
- [Example blocklist](docs/example-blocklist.txt)
- [Contributing](CONTRIBUTING.md), including security reports
