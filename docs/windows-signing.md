# Signing a Windows release

The [policy](../CODE_SIGNING.md) defines the scope and responsible maintainer. The [workflow](../.github/workflows/windows.yml) runs tests and packages both editions without signing by default. It never publishes a release.

## One-time configuration after Foundation approval

1. Enable MFA on the maintainer's GitHub and SignPath accounts. Connect only `mroolunn/folioshift-pdf` using the [GitHub trusted build system](https://docs.signpath.io/trusted-build-systems/github) and the SignPath GitHub App. Restrict the origin to this repository's Windows workflow on `refs/heads/main` and GitHub-hosted runners.
2. Configure the SignPath project with [signpath.xml](../.github/signpath.xml). Validate it against a Windows CI artifact in SignPath. The ZIP is GitHub's transport format. The two public downloads stay separate. Require exactly one matching app in the MSI and verify the metadata constraints on both executables. Keep third-party files outside the signing rules.
3. Require manual approval for every production signing request. Assign the maintainer as approver and a dedicated automation user as submitter only. Keep the certificate and private key with SignPath.
4. In GitHub **Settings → Environments**, create `signpath`, limit deployments to the `main` branch and store the submitter token as the environment secret `SIGNPATH_API_TOKEN`. Set the following environment variables to the actual values from the approved SignPath project.

   | Variable | Value |
   | --- | --- |
   | `SIGNPATH_ORGANIZATION_ID` | Organization ID |
   | `SIGNPATH_PROJECT_SLUG` | FolioShift PDF project slug |
   | `SIGNPATH_SIGNING_POLICY_SLUG` | Policy requiring a human approver |
   | `SIGNPATH_ARTIFACT_CONFIGURATION_SLUG` | Validated configuration slug |

5. Protect changes to `main`, version tags and workflows. After validating the integration, set the **repository variable** `SIGNPATH_ENABLED` to `true`. Leave it unset to disable signing.

## Per release

1. Review source, dependencies and workflow changes. Update [app_version.py](../app_version.py) and tag the reviewed commit at the tip of `main` as `vX.Y.Z`. Never move a published tag.
2. Open [Windows build and signing](https://github.com/mroolunn/folioshift-pdf/actions/workflows/windows.yml), select **Run workflow**, keep **main** and check **Request SignPath approval**. The workflow checks that the version tag points to the exact commit being built. No local files or third-party builds can be supplied through the form.
3. In SignPath, check the repository, commit, matched tag, version, CI run and artifact contents before approving. Reject any mismatch. The job waits up to 50 minutes for the result.
4. Use only `windows-x64-signed` for a signed release. Check the signed files again on a clean Windows machine, including installation and removal. Run `release_checks.py` on the portable and installed executables as described in the [README](../README.md). If verification fails, stop and investigate.
5. Publish the EXE and MSI separately with the final SHA-256 values in the signed job summary. Link the [Code signing policy](../CODE_SIGNING.md) in the release notes. Update the download page with the correct signing status and attribution.

To suspend signing, unset `SIGNPATH_ENABLED`, cancel pending requests in SignPath and revoke any affected submitter token.
