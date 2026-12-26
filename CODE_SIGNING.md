# Code signing policy

FolioShift PDF is an offline Windows PDF editor distributed under the [GNU AGPL v3](LICENSE). The [v1.1.4 downloads](https://github.com/mroolunn/folioshift-pdf/releases/tag/v1.1.4) are **unsigned**. The release page lists the SHA-256 hashes. A matching hash checks file integrity but does not establish publisher identity.

## Scope

We plan to use the SignPath Foundation program for future Windows releases. Approval and production signing are pending. The following credit applies only to builds actually signed through the program.

> Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org/).

| Windows file | Signing scope |
| --- | --- |
| `FolioShift-PDF-Portable-x64.exe` | Standalone application |
| `FolioShift-PDF-Setup-x64.msi` | Installer and its embedded `FolioShift PDF.exe` |

Only these project binaries are eligible. Third-party libraries keep their original signatures. Code signing authenticates the Windows software. Adding a handwritten signature image to a PDF is a separate feature.

## Responsibilities

| Role | Member | Responsibility |
| --- | --- | --- |
| Author with commit access | [@mroolunn](https://github.com/mroolunn) | Maintain the source, build scripts and release tags. |
| Reviewer | [@mroolunn](https://github.com/mroolunn) | Review all changes from contributors without commit access before merging, including changes to workflows and dependencies. |
| Signing approver | [@mroolunn](https://github.com/mroolunn) | Inspect the source commit, release tag, build origin, test results and file list. Approve each release manually in SignPath. |

All team members must use multi-factor authentication on GitHub and SignPath. The automation account may submit requests only. It cannot approve them. Suspected signing incidents must be investigated with the Foundation, and signing must stop while the origin or integrity of a build is in doubt.

## Release checks

1. Build both editions from the same public commit on a GitHub-hosted Windows runner using the [Windows workflow](.github/workflows/windows.yml). Run the editor tests and exercise both the portable executable and the application extracted from the MSI.
2. For a signed release, start a separate manual run on `main` with a matching version tag. Submit only that run's tested files for approval. Pull requests and ordinary pushes cannot request signing.
3. Require a valid, timestamped SignPath Foundation signature on both executables and the MSI. Check the product name and version, then calculate SHA-256 on the final downloads.
4. The maintainer checks the signed applications before publishing the two files separately on [GitHub Releases](https://github.com/mroolunn/folioshift-pdf/releases), with checksums, signing status and a link to this policy. CI artifacts are temporary test builds.

For a release marked as signed, open **Properties → Digital Signatures** on each downloaded file and check that Windows reports a valid signature from SignPath Foundation. If the signature or checksum is wrong, do not run the file. [Report the version, filename and hash](https://github.com/mroolunn/folioshift-pdf/issues) without attaching personal documents.

## Privacy policy

FolioShift PDF processes PDFs, form data and signature images on your computer. It does not send telemetry or upload documents. Network access occurs only when you or the person installing or operating the software explicitly requests it. Opening a project link in your browser takes you to GitHub, where the [GitHub privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement) applies.

[Maintainer setup and signing procedure](docs/windows-signing.md)
