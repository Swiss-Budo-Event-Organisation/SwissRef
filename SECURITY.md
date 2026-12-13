# Security policy

## Supported versions

SwissRef is a work in progress and has only pre-releases. Security fixes are made for the latest release, which is the only supported version. Update to it before reporting a problem, if you can.

| Version | Supported |
|---|---|
| Latest release (see the [releases](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/releases)) | Yes |
| Older releases and `main` between releases | No |

## Reporting a vulnerability

**Please don't open a public issue, pull request or discussion for a security problem.**

Report it privately with [GitHub's private vulnerability reporting](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/security/advisories/new): open the repository's **Security** tab and choose **Report a vulnerability**.

Please include:

- what is affected (backend, frontend, deployment setup) and the version or commit
- the steps to reproduce the problem, or a proof of concept
- what an attacker can do with it, and what access they need
- a suggested fix, if you have one

Don't include real personal data of referees or other users. Use test data.

## What to expect

SwissRef is maintained by volunteers, so these are goals, not guarantees:

- We acknowledge your report within 7 days.
- We assess it and tell you whether we accept it within 14 days.
- We work on a fix and keep you informed. We aim to publish a fix within 90 days of the report, sooner for serious problems.
- We publish a [security advisory](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/security/advisories) and mention the fix in the [changelog](CHANGELOG.md) when the fix is released. We credit you, unless you prefer not to be named.

Please give us time to fix the problem before you tell anyone else about it.

## Scope

In scope: the code in this repository, the published container images, and the setup described in the [deployment guide](docs/DEPLOYMENT.md), for example authentication and registration, permissions and access to other users' data, the REST API, and injection or cross-site scripting.

Out of scope:

- problems in a specific installation's own configuration, server or e-mail setup
- findings that need a compromised server or a compromised administrator account
- denial of service by sending a very large number of requests
- missing security headers or best practices without a demonstrated impact
- vulnerabilities in third-party dependencies that don't affect SwissRef. Report those to the dependency. If SwissRef is affected, tell us.

## For operators

Run the latest release, keep the host and Docker images up to date, and read the [changelog](CHANGELOG.md) before updating. Security fixes are listed there.
